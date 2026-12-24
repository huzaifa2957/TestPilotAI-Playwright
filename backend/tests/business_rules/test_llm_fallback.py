"""ATC-39 [FR17.4]: LLM fallback decision table: Gemini -> Groq -> schema rules (Prompt 19).

Both providers are always ``httpx.MockTransport`` objects that play back a scripted sequence
of outcomes (CLAUDE.md: LLM services are always mocked; no real network). ``sleep`` is a
recording list, so the CI-4 back-off delays are asserted without waiting.

Rows:
- Gemini ok -> Gemini used, one attempt, no back-off.
- Gemini 429 then ok -> retried once (back-off 1 s), Gemini used.
- Gemini fails every retry (503) + Groq ok -> 3 Gemini attempts (1 s, 2 s), Groq used.
- Timeouts behave like failures: retried, then the next provider.
- A non-retryable failure (401) switches provider at once, without back-off.
- Both fail (API) -> schema-rule cases only, WARNING in the session log, summary warning,
  session completed, no key in any log; the chain is sticky (no new attempts per operation).
- Both fail in an llm-only session (API) -> schema-rule cases still run (FR17.4).
- Gemini fails + Groq answers (API) -> ``llm`` cases from Groq, switch event in the log.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.test_session import TestCase, TestSession
from app.services.generator.llm import provider as llm_provider
from app.services.generator.llm.provider import (
    FallbackChain,
    GeminiProvider,
    GroqProvider,
    LLMError,
)
from app.services.session_service import LLM_UNAVAILABLE
from tests.conftest import demo_token

GEMINI_KEY = "test-gemini-key-not-real-1234"  # test values only
GROQ_KEY = "test-groq-key-not-real-5678"
OK = "ok"
TIMEOUT = "timeout"

VALID_BOOK = {"title": "Deep Field", "author": "Ana Diaz", "price": 15.5, "genre": "fiction"}
ANSWER = json.dumps({"cases": [
    {"category": "positive", "name": "valid book", "body": VALID_BOOK, "expected_status": 201},
]})


@dataclass
class Scripted:
    """A mocked provider endpoint that answers with the next scripted outcome."""

    kind: str  # "gemini" | "groq"
    script: list[Any] = field(default_factory=list)  # OK | TIMEOUT | HTTP status (int)
    key: str = ""

    def __post_init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.key = self.key or (GEMINI_KEY if self.kind == "gemini" else GROQ_KEY)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.url.scheme == "https"  # SI-1.1 / SI-2.1
        assert request.extensions["timeout"]["read"] == 30  # CI-4
        assert self.key not in str(request.url)
        outcome = self.script.pop(0) if self.script else OK
        if outcome == TIMEOUT:
            raise httpx.ReadTimeout("timed out", request=request)
        if isinstance(outcome, int):
            return httpx.Response(outcome, json={"error": {"message": "boom"}})
        if self.kind == "gemini":
            return httpx.Response(200, json={
                "candidates": [{"content": {"parts": [{"text": ANSWER}]}}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": ANSWER}}]})

    def provider(self) -> GeminiProvider | GroqProvider:
        cls = GeminiProvider if self.kind == "gemini" else GroqProvider
        model = "gemini-2.5-flash" if self.kind == "gemini" else "llama-3.3-70b-versatile"
        return cls(self.key, model, timeout=30, transport=httpx.MockTransport(self.handler))


@dataclass
class Ctx:
    """Fixtures handed to every row."""

    client: TestClient
    db: Session
    monkeypatch: pytest.MonkeyPatch
    caplog: pytest.LogCaptureFixture
    make_demo_project: Callable[..., tuple[int, dict[str, str]]]
    base_url: str

    def __post_init__(self) -> None:
        self.sleeps: list[float] = []
        self.chain: FallbackChain | None = None

    def build(self, gemini: Scripted, groq: Scripted) -> FallbackChain:
        self.chain = FallbackChain([gemini.provider(), groq.provider()], max_retries=2,
                                   backoff=1.0, sleep=self.sleeps.append)
        return self.chain

    def use(self, gemini: Scripted, groq: Scripted) -> None:
        self.monkeypatch.setattr(llm_provider, "get_llm_provider",
                                 lambda: self.build(gemini, groq))

    def run(self, strategies: dict[str, bool], ops: list[str]) -> tuple[int, dict[str, str]]:
        token = demo_token(self.base_url)
        project_id, headers = self.make_demo_project(
            self.base_url, {"auth_type": "bearer", "token": token})
        created = self.client.post(f"/api/projects/{project_id}/sessions", headers=headers, json={
            "scope": {"operation_keys": ops}, "categories": ["positive", "negative"],
            "strategies": strategies, "authorization_confirmed": True,
        })
        assert created.status_code == 201, created.text
        sid = created.json()["session_id"]
        with self.caplog.at_level(logging.WARNING, logger="app.services.session_service"):
            run = self.client.post(f"/api/sessions/{sid}/run", headers=headers)
        assert run.status_code == 200, run.text
        assert run.json()["status"] == "completed"  # FR17.4: never stops on an LLM failure
        return sid, headers

    def cases(self, sid: int) -> list[TestCase]:
        return self.db.query(TestCase).filter(TestCase.session_id == sid).all()


# --- Unit rows: the chain itself --------------------------------------------------------


def _gemini_ok(ctx: Ctx) -> None:
    gemini, groq = Scripted("gemini", [OK]), Scripted("groq")
    chain = ctx.build(gemini, groq)
    assert chain.generate("prompt") == ANSWER
    assert chain.used == "gemini"
    assert chain.attempts == {"gemini": 1, "groq": 0}
    assert ctx.sleeps == [] and chain.events == []
    assert gemini.requests[0].headers["x-goog-api-key"] == GEMINI_KEY


def _gemini_429_then_ok(ctx: Ctx) -> None:
    chain = ctx.build(Scripted("gemini", [429, OK]), Scripted("groq"))
    assert chain.generate("prompt") == ANSWER
    assert chain.used == "gemini"
    assert chain.attempts == {"gemini": 2, "groq": 0}
    assert ctx.sleeps == [1.0]


def _gemini_exhausted_groq_ok(ctx: Ctx) -> None:
    groq = Scripted("groq", [OK])
    chain = ctx.build(Scripted("gemini", [503, 503, 503]), groq)
    assert chain.generate("prompt") == ANSWER
    assert chain.used == "groq"
    assert chain.attempts == {"gemini": 3, "groq": 1}
    assert ctx.sleeps == [1.0, 2.0]  # exponential back-off
    assert chain.events == [(
        "LLM provider gemini failed after 3 attempt(s) (Gemini returned HTTP 503); "
        "switched to groq")]
    # SI-2.1: OpenAI-compatible Groq chat endpoint, key in the Bearer header, JSON output.
    request = groq.requests[0]
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["Authorization"] == f"Bearer {GROQ_KEY}"
    sent = json.loads(request.content)
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["model"] == "llama-3.3-70b-versatile"
    assert sent["messages"] == [{"role": "user", "content": "prompt"}]
    # The provider that answered is tried first next time: no Gemini retries again.
    assert chain.generate("prompt 2") == ANSWER
    assert chain.attempts == {"gemini": 3, "groq": 2}


def _timeouts_like_failures(ctx: Ctx) -> None:
    chain = ctx.build(Scripted("gemini", [TIMEOUT] * 3), Scripted("groq", [TIMEOUT, OK]))
    assert chain.generate("prompt") == ANSWER
    assert chain.used == "groq"
    assert chain.attempts == {"gemini": 3, "groq": 2}
    assert ctx.sleeps == [1.0, 2.0, 1.0]


def _non_retryable_switches_now(ctx: Ctx) -> None:
    chain = ctx.build(Scripted("gemini", [401]), Scripted("groq", [OK]))
    assert chain.generate("prompt") == ANSWER
    assert chain.attempts == {"gemini": 1, "groq": 1}
    assert ctx.sleeps == []
    # A missing key is "not configured": skipped without a request and without back-off.
    missing = Scripted("gemini", key="<SET_ME_LOCALLY>")
    chain = FallbackChain([missing.provider()], sleep=ctx.sleeps.append)
    with pytest.raises(LLMError, match="all LLM providers failed"):
        chain.generate("prompt")
    assert missing.requests == [] and ctx.sleeps == []
    assert "not configured" in chain.events[0]


# --- API rows: the session never stops ---------------------------------------------------


def _both_fail_session_completes(ctx: Ctx) -> None:
    gemini, groq = Scripted("gemini", [500] * 3), Scripted("groq", [429] * 3)
    ctx.use(gemini, groq)
    sid, headers = ctx.run({"schema_rules": True, "llm": True}, ["POST /books", "GET /books"])
    cases = ctx.cases(sid)
    assert cases and {c.strategy for c in cases} == {"schema_rules"}
    assert ctx.chain is not None and ctx.chain.unavailable
    # Sticky: the second operation made no new attempts.
    assert ctx.chain.attempts == {"gemini": 3, "groq": 3}
    assert len(gemini.requests) == 3 and len(groq.requests) == 3
    assert ctx.sleeps == [1.0, 2.0, 1.0, 2.0]
    log = ctx.client.get(f"/api/sessions/{sid}/log", headers=headers).json()
    assert any(e["level"] == "WARNING" and e["message"] == LLM_UNAVAILABLE for e in log)
    assert any(e["message"].startswith("LLM provider gemini failed after 3 attempt(s)")
               for e in log)
    summary = ctx.client.get(f"/api/sessions/{sid}/summary", headers=headers).json()
    assert summary["warnings"] == [LLM_UNAVAILABLE]
    assert summary["total"] == len(cases)
    assert ctx.db.get(TestSession, sid).warnings == [LLM_UNAVAILABLE]
    assert any("LLM generation failed" in r.getMessage() for r in ctx.caplog.records)
    everything = ctx.caplog.text + json.dumps(log)
    assert GEMINI_KEY not in everything and GROQ_KEY not in everything  # CON-9


def _both_fail_llm_only_uses_schema_rules(ctx: Ctx) -> None:
    ctx.use(Scripted("gemini", [500] * 3), Scripted("groq", key="<SET_ME_LOCALLY>"))
    sid, headers = ctx.run({"schema_rules": False, "llm": True}, ["POST /books"])
    cases = ctx.cases(sid)
    assert cases and {c.strategy for c in cases} == {"schema_rules"}  # FR17.4 continuation
    assert ctx.db.get(TestSession, sid).strategies == ["llm"]  # stored config unchanged
    summary = ctx.client.get(f"/api/sessions/{sid}/summary", headers=headers).json()
    assert summary["warnings"] == [LLM_UNAVAILABLE] and summary["total"] == len(cases)


def _groq_success_session(ctx: Ctx) -> None:
    ctx.use(Scripted("gemini", [503] * 3), Scripted("groq", [OK]))
    sid, headers = ctx.run({"schema_rules": False, "llm": True}, ["POST /books"])
    cases = ctx.cases(sid)
    assert [c.strategy for c in cases] == ["llm"]
    assert cases[0].verdict is not None
    log = ctx.client.get(f"/api/sessions/{sid}/log", headers=headers).json()
    messages = [e["message"] for e in log]
    assert any("switched to groq" in m for m in messages)
    assert "LLM cases generated by groq" in messages
    assert LLM_UNAVAILABLE not in messages
    summary = ctx.client.get(f"/api/sessions/{sid}/summary", headers=headers).json()
    assert summary["warnings"] == []


ROWS: dict[str, Callable[[Ctx], None]] = {
    "gemini_ok": _gemini_ok,
    "gemini_429_then_ok": _gemini_429_then_ok,
    "gemini_exhausted_groq_ok": _gemini_exhausted_groq_ok,
    "timeouts_like_failures": _timeouts_like_failures,
    "non_retryable_switches_now": _non_retryable_switches_now,
    "both_fail_session_completes": _both_fail_session_completes,
    "both_fail_llm_only_uses_schema_rules": _both_fail_llm_only_uses_schema_rules,
    "groq_success_session": _groq_success_session,
}


@pytest.mark.fr("FR17.4")
@pytest.mark.parametrize("row", list(ROWS))
def test_ATC_39_llm_fallback_decision_table(
    row: str, client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture, make_demo_project, demo_api_clean: dict[str, Any],
) -> None:
    ROWS[row](Ctx(client, db, monkeypatch, caplog, make_demo_project,
                  demo_api_clean["base_url"]))
