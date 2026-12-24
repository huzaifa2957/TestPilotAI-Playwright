"""LLM providers and the fallback chain (FR6.4, FR17.4, SI-1.1, SI-2.1, CI-4).

SI-1.1: generation prompts go to the Gemini API over HTTPS, and candidate test inputs come
back as JSON. SI-2.1: Groq (an OpenAI-compatible chat endpoint) is the alternate provider.
CI-4: every request has a 30 s timeout (``LLM_TIMEOUT_SECONDS``), and failed requests are
retried with exponential back-off.

FR17.4: :class:`FallbackChain` tries each provider in order. A **retryable** failure
(timeout, HTTP 429, HTTP 5xx) is retried up to ``max_retries`` times with back-off; any other
failure, or exhausted retries, moves on to the next provider. If every provider fails, the
chain raises :class:`LLMError`, and the session continues with schema rules
(``session_service``): a test session never stops because of an LLM failure.

The API keys are read only from settings (``.env``). They are sent in headers, never in the
URL, and error messages never contain a key (CON-9, SEC-4).

The LLM providers are not *target* APIs. These are the only outbound HTTP calls outside
``services/executor`` (DECISIONS.md, Prompt 18).
"""

import time
from collections.abc import Callable, Sequence
from typing import Any, Protocol

import httpx

from app.core import masking
from app.core.config import get_settings

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


class LLMError(Exception):
    """An LLM request failed or returned an unusable answer. The message never holds a key.

    ``retryable`` is True for a timeout, HTTP 429 or HTTP 5xx (CI-4); those are retried with
    back-off. Every other failure moves straight to the next provider (FR17.4).
    """

    def __init__(self, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class LLMProvider(Protocol):
    """A text-in / text-out LLM (FR6.4)."""

    name: str

    def generate(self, prompt: str) -> str:
        """Return the model's text answer to ``prompt``. Raises :class:`LLMError`."""
        ...


def _retryable_status(status: int) -> bool:
    return status == 429 or status >= 500


class _HttpProvider:
    """Shared HTTPS/JSON plumbing for the concrete providers (key redaction, error mapping)."""

    name = "llm"
    label = "LLM"
    key_setting = "API key"

    def __init__(
        self, api_key: str, model: str, timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self.model = model
        self.timeout = timeout
        self._transport = transport  # tests inject httpx.MockTransport; None = real network

    @property
    def url(self) -> str:  # pragma: no cover - overridden
        """The HTTPS endpoint (no key in it)."""
        raise NotImplementedError

    def _error(self, message: str, retryable: bool = False) -> LLMError:
        if self._api_key:
            message = message.replace(self._api_key, masking.mask_value(self._api_key))
        return LLMError(message, retryable=retryable)

    def _headers(self) -> dict[str, str]:  # pragma: no cover - overridden
        raise NotImplementedError

    def _body(self, prompt: str) -> dict[str, Any]:  # pragma: no cover - overridden
        raise NotImplementedError

    def _text(self, data: Any) -> Any:  # pragma: no cover - overridden
        raise NotImplementedError

    def generate(self, prompt: str) -> str:
        """Send ``prompt`` and return the model's text. Raises :class:`LLMError`."""
        if not self._api_key or self._api_key.startswith("<"):  # empty or .env.example placeholder
            raise LLMError(f"{self.label} is not configured ({self.key_setting} is empty)")
        try:
            with httpx.Client(timeout=self.timeout, transport=self._transport) as client:
                response = client.post(self.url, json=self._body(prompt), headers=self._headers())
        except httpx.TimeoutException as exc:
            raise self._error(f"{self.label} request timed out: {type(exc).__name__}",
                              retryable=True) from None
        except httpx.HTTPError as exc:
            raise self._error(f"{self.label} request failed: {type(exc).__name__}: {exc}") from None
        if not response.is_success:
            raise self._error(f"{self.label} returned HTTP {response.status_code}",
                              retryable=_retryable_status(response.status_code))
        try:
            text = self._text(response.json())
        except (ValueError, KeyError, IndexError, TypeError):
            raise self._error(f"{self.label} returned an unexpected response shape") from None
        if not isinstance(text, str) or not text.strip():
            raise self._error(f"{self.label} returned an empty answer")
        return text


class GeminiProvider(_HttpProvider):
    """Google Gemini ``generateContent`` over HTTPS with JSON output (SI-1.1, CI-4)."""

    name = "gemini"
    label = "Gemini"
    key_setting = "GEMINI_API_KEY"

    @property
    def url(self) -> str:
        """The HTTPS endpoint of the configured model (no key in it)."""
        return f"{GEMINI_BASE_URL}/models/{self.model}:generateContent"

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}

    def _body(self, prompt: str) -> dict[str, Any]:
        return {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
        }

    def _text(self, data: Any) -> Any:
        return data["candidates"][0]["content"]["parts"][0]["text"]


class GroqProvider(_HttpProvider):
    """Groq OpenAI-compatible chat completions over HTTPS with JSON output (SI-2.1, CI-4)."""

    name = "groq"
    label = "Groq"
    key_setting = "GROQ_API_KEY"

    @property
    def url(self) -> str:
        """The HTTPS chat-completions endpoint (no key in it)."""
        return GROQ_CHAT_URL

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}

    def _body(self, prompt: str) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.4,
        }

    def _text(self, data: Any) -> Any:
        return data["choices"][0]["message"]["content"]


class FallbackChain:
    """Retry with back-off per provider, then switch to the next provider (FR17.4, CI-4).

    - Up to ``1 + max_retries`` attempts per provider. Only a retryable :class:`LLMError` is
      retried; the delay before retry *k* is ``backoff * 2 ** (k - 1)`` (``sleep`` is
      injectable so tests record the delays instead of waiting).
    - A provider that answered becomes the first one tried for the next prompt, so the
      retries of a failing primary are not paid again for every operation.
    - Once every provider has failed, the chain is **unavailable**: later calls raise at
      once, without network requests.

    ``attempts`` counts requests per provider, ``used`` is the provider of the last answer and
    ``events`` holds human-readable switch messages for the session log (FR7.4).
    """

    name = "fallback"

    def __init__(
        self, providers: Sequence[LLMProvider], max_retries: int = 2, backoff: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not providers:
            raise ValueError("FallbackChain needs at least one provider")
        self.providers = list(providers)
        self.max_retries = max(0, max_retries)
        self.backoff = backoff
        self._sleep = sleep
        self._start = 0
        self.attempts: dict[str, int] = {p.name: 0 for p in self.providers}
        self.used: str | None = None
        self.events: list[str] = []
        self.unavailable = False

    def _try(self, provider: LLMProvider, prompt: str) -> str:
        """Call one provider with retry and back-off; raise its last :class:`LLMError`."""
        retry = 0
        while True:
            self.attempts[provider.name] += 1
            try:
                return provider.generate(prompt)
            except LLMError as exc:
                if not exc.retryable or retry >= self.max_retries:
                    raise
                retry += 1
                self._sleep(self.backoff * 2 ** (retry - 1))

    def generate(self, prompt: str) -> str:
        """Return the first provider answer, in fallback order. Raises :class:`LLMError`."""
        if self.unavailable:
            raise LLMError("all LLM providers failed earlier in this session")
        order = self.providers[self._start:] + self.providers[:self._start]
        for position, provider in enumerate(order):
            before = self.attempts[provider.name]
            try:
                text = self._try(provider, prompt)
            except LLMError as exc:
                tries = self.attempts[provider.name] - before
                following = order[position + 1] if position + 1 < len(order) else None
                switch = f"; switched to {following.name}" if following else ""
                self.events.append(
                    f"LLM provider {provider.name} failed after {tries} attempt(s) ({exc}){switch}"
                )
                continue
            self.used = provider.name
            self._start = self.providers.index(provider)
            return text
        self.unavailable = True
        raise LLMError("all LLM providers failed")


def get_llm_provider() -> LLMProvider:
    """Build the FR17.4 chain Gemini -> Groq from settings (tests monkeypatch this)."""
    settings = get_settings()
    timeout = float(settings.LLM_TIMEOUT_SECONDS)
    return FallbackChain(
        [
            GeminiProvider(settings.GEMINI_API_KEY, settings.GEMINI_MODEL, timeout=timeout),
            GroqProvider(settings.GROQ_API_KEY, settings.GROQ_MODEL, timeout=timeout),
        ],
        max_retries=settings.LLM_MAX_RETRIES, backoff=settings.LLM_BACKOFF_SECONDS,
    )
