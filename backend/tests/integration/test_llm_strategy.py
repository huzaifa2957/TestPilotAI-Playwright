"""ATC-38 [FR6.4]: LLM-assisted generation with a mocked Gemini (decision table, Prompt 18).

Gemini is always an ``httpx.MockTransport`` (CLAUDE.md: LLM services are always mocked);
the autouse ``_no_real_llm`` fixture fails any test that reaches the provider unmocked.
Rows: valid JSON -> ``llm`` cases (cap 5); malformed JSON and invalid items -> dropped;
llm only -> allowed; both strategies off -> 422; LLM error -> schema-rule cases + warning;
no API key -> ``LLMError`` without a request.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.test_session import TestCase, TestSession
from app.services.generator.llm import provider as llm_provider
from app.services.generator.llm.llm_strategy import (
    MAX_LLM_CASES_PER_OPERATION,
    generate_llm_cases,
    parse_llm_cases,
)
from app.services.generator.llm.provider import (
    FallbackChain,
    GeminiProvider,
    GroqProvider,
    LLMError,
)
from app.services.generator.service import factory_for
from app.services.parser.normalizer import NormalizedOperation, NormalizedSpec
from app.services.parser.pipeline import parse_specification
from tests.conftest import DEMO_API_DIR, demo_token

FAKE_KEY = "test-gemini-key-not-real-1234"  # test value only
REAL_FACTORY = llm_provider.get_llm_provider  # captured before the autouse fixture patches it

VALID_BOOK = {"title": "Deep Field", "author": "Ana Diaz", "price": 15.5, "genre": "fiction"}


@cache
def _spec() -> NormalizedSpec:
    path = DEMO_API_DIR / "openapi.yaml"
    result = parse_specification(path.name, path.read_bytes())
    assert result.normalized is not None
    return result.normalized


def _op(key: str) -> NormalizedOperation:
    return next(op for op in _spec().operations if op.key == key)


def _positive(name: str = "valid book", **body: Any) -> dict[str, Any]:
    return {"category": "positive", "name": name, "body": {**VALID_BOOK, **body},
            "expected_status": 201}


def _negative(name: str = "missing title") -> dict[str, Any]:
    body = {k: v for k, v in VALID_BOOK.items() if k != "title"}
    return {"category": "negative", "name": name, "body": body, "expected_status": 422}


def _answer(items: Any) -> str:
    return json.dumps({"cases": items})


@dataclass
class Gemini:
    """A mocked Gemini endpoint recording the requests it received."""

    text: str | None = None
    status: int = 200
    raise_timeout: bool = False

    def __post_init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        # SI-1.1 / CI-4: HTTPS, JSON, 30 s timeout; the key only in a header.
        assert request.url.scheme == "https"
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.url.path.endswith(":generateContent")
        assert request.headers["x-goog-api-key"] == FAKE_KEY
        assert FAKE_KEY not in str(request.url)
        assert request.extensions["timeout"]["read"] == 30
        sent = json.loads(request.content)
        assert sent["generationConfig"]["responseMimeType"] == "application/json"
        if self.raise_timeout:
            raise httpx.ConnectTimeout("timed out", request=request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "boom"}})
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": self.text}]}}],
        })

    def provider(self) -> GeminiProvider:
        return GeminiProvider(FAKE_KEY, "gemini-2.5-flash", timeout=30,
                              transport=httpx.MockTransport(self.handler))


@dataclass
class Ctx:
    """Fixtures handed to every row."""

    client: TestClient
    db: Session
    monkeypatch: pytest.MonkeyPatch
    caplog: pytest.LogCaptureFixture
    make_demo_project: Callable[..., tuple[int, dict[str, str]]]
    base_url: str

    def use(self, gemini: Gemini) -> None:
        self.monkeypatch.setattr(llm_provider, "get_llm_provider", gemini.provider)

    def session(self, strategies: dict[str, bool], ops: list[str], categories: list[str],
                email: str = "alice@example.com") -> tuple[httpx.Response, dict[str, str]]:
        token = demo_token(self.base_url)
        project_id, headers = self.make_demo_project(
            self.base_url, {"auth_type": "bearer", "token": token}, email)
        response = self.client.post(f"/api/projects/{project_id}/sessions", headers=headers, json={
            "scope": {"operation_keys": ops}, "categories": categories,
            "strategies": strategies, "authorization_confirmed": True,
        })
        return response, headers

    def run(self, strategies: dict[str, bool], ops: list[str], categories: list[str],
            email: str = "alice@example.com") -> tuple[int, list[TestCase], dict[str, str]]:
        created, headers = self.session(strategies, ops, categories, email)
        assert created.status_code == 201, created.text
        sid = created.json()["session_id"]
        run = self.client.post(f"/api/sessions/{sid}/run", headers=headers)
        assert run.status_code == 200, run.text
        assert run.json()["status"] == "completed"
        cases = self.db.query(TestCase).filter(TestCase.session_id == sid).all()
        return sid, cases, headers


# --- Rows -----------------------------------------------------------------------------------


def _valid_json_creates_llm_cases(ctx: Ctx) -> None:
    # The real factory: the FR17.4 chain Gemini -> Groq over HTTPS, CI-4 timeout (no call made).
    real = REAL_FACTORY()
    assert isinstance(real, FallbackChain)
    gemini, groq = real.providers
    assert isinstance(gemini, GeminiProvider) and gemini.timeout == 30
    assert isinstance(groq, GroqProvider) and groq.timeout == 30
    assert gemini.url.startswith("https://generativelanguage.googleapis.com/")

    items = [_positive(f"p{i}") for i in range(4)] + [_negative(f"n{i}") for i in range(3)]
    cases = parse_llm_cases(_op("POST /books"), _answer(items), ["positive", "negative"],
                            factory_for(0)("POST /books"))
    assert len(cases) == MAX_LLM_CASES_PER_OPERATION == 5  # 7 proposed, capped at 5
    assert all(c.strategy == "llm" and c.operation_key == "POST /books" for c in cases)
    assert [c.category.value for c in cases] == ["positive"] * 4 + ["negative"]
    assert cases[0].expected.status_codes == [201] and cases[0].expected.check_schema
    assert cases[4].expected.status_codes == [422]  # expectation from the spec
    assert cases[0].name == "POST /books [positive] llm: p0"
    assert "POST /books|body.title|missing" in cases[4].partitions

    # Through the provider: one call per in-scope operation; a missing path param is filled.
    gemini = Gemini(text=_answer([{"category": "negative", "name": "unknown id",
                                   "path_params": {}, "expected_status": 404}]))
    got = generate_llm_cases(_spec(), ["GET /books/{bookId}", "POST /books"],
                             ["positive", "negative"], gemini.provider())
    assert len(gemini.requests) == 2
    prompts = [json.loads(r.content)["contents"][0]["parts"][0]["text"] for r in gemini.requests]
    assert any('"operation":"GET /books/{bookId}"' in p for p in prompts)
    assert all(FAKE_KEY not in p for p in prompts)
    by_op = {c.operation_key: c for c in got}
    assert "bookId" in by_op["GET /books/{bookId}"].request.path_params
    # Only boundary selected: the LLM is not called at all.
    none = Gemini(text=_answer([]))
    assert generate_llm_cases(_spec(), ["POST /books"], ["boundary"], none.provider()) == []
    assert none.requests == []


def _malformed_json_dropped(ctx: Ctx) -> None:
    op, factory = _op("POST /books"), factory_for(0)("POST /books")
    for text in ("not json at all", '{"cases": [', "[1, 2]", '{"cases": {"a": 1}}',
                 '{"other": []}', "null"):
        assert parse_llm_cases(op, text, ["positive", "negative"], factory) == [], text


def _invalid_items_dropped(ctx: Ctx) -> None:
    items: list[Any] = [
        _positive("unknown body field", isbn="123"),
        {**_positive("unknown query"), "query": {"debug": True}},
        {**_positive("unknown header"), "headers": {"X-Debug": "1"}},
        {**_positive("unknown category"), "category": "fuzzing"},
        {**_positive("unselected category"), "category": "boundary"},
        {**_positive("status contradicts label"), "expected_status": 422},
        {**_negative("status contradicts label"), "expected_status": 201},
        {**_positive("status not int"), "expected_status": "201"},
        _positive("schema violation", price=-5),
        {**_positive("unknown item key"), "extra": 1},
        "not an object",
        42,
        _negative("kept"),
    ]
    cases = parse_llm_cases(_op("POST /books"), _answer(items), ["positive", "negative"],
                            factory_for(0)("POST /books"))
    assert [c.name for c in cases] == ["POST /books [negative] llm: kept"]
    # A body for an operation without a request body is an unknown field too.
    get = parse_llm_cases(_op("GET /books"), _answer([{"category": "positive", "name": "x",
                                                       "body": {"a": 1}, "expected_status": 200}]),
                          ["positive"], factory_for(0)("GET /books"))
    assert get == []


def _llm_only_allowed(ctx: Ctx) -> None:
    ctx.use(Gemini(text=_answer([_positive(), _negative()])))
    sid, cases, headers = ctx.run({"schema_rules": False, "llm": True}, ["POST /books"],
                                  ["positive", "negative"])
    assert ctx.db.get(TestSession, sid).strategies == ["llm"]
    assert len(cases) == 2 and {c.strategy for c in cases} == {"llm"}
    results = ctx.client.get(f"/api/sessions/{sid}/results", headers=headers).json()
    verdicts = {r["test_name"]: r["verdict"] for r in results}
    assert verdicts == {"POST /books [positive] llm: valid book": "PASS",
                        "POST /books [negative] llm: missing title": "PASS"}


def _schema_and_llm_combined(ctx: Ctx) -> None:
    ctx.use(Gemini(text=_answer([_negative()])))
    sid, cases, _ = ctx.run({"schema_rules": True, "llm": True}, ["POST /books"],
                            ["positive", "negative"])
    assert ctx.db.get(TestSession, sid).strategies == ["schema_rules", "llm"]
    strategies = [c.strategy for c in cases]
    assert strategies.count("llm") == 1 and strategies.count("schema_rules") >= 2


def _both_disabled_422(ctx: Ctx) -> None:
    response, _ = ctx.session({"schema_rules": False, "llm": False}, ["POST /books"],
                              ["positive"])
    assert response.status_code == 422
    assert response.json()["detail"]["reasons"] == ["no_generation_strategy"]
    assert ctx.db.query(TestSession).count() == 0


def _llm_error_falls_back_with_warning(ctx: Ctx) -> None:
    for i, gemini in enumerate((Gemini(status=500), Gemini(raise_timeout=True))):
        ctx.use(gemini)
        ctx.caplog.clear()
        with ctx.caplog.at_level(logging.WARNING, logger="app.services.session_service"):
            _, cases, _ = ctx.run({"schema_rules": True, "llm": True}, ["POST /books"],
                                  ["positive", "negative"], f"user{i}@example.com")
        assert gemini.requests, "the LLM was asked"
        assert cases and {c.strategy for c in cases} == {"schema_rules"}
        warnings = [r for r in ctx.caplog.records if r.levelno == logging.WARNING]
        assert any("LLM generation failed" in r.getMessage() for r in warnings)
        assert FAKE_KEY not in ctx.caplog.text  # CON-9: never log the key


def _no_api_key_raises_llm_error(ctx: Ctx) -> None:
    sent: list[httpx.Request] = []
    for key in ("", "<SET_ME_LOCALLY>"):
        provider = GeminiProvider(key, "gemini-2.5-flash",
                                  transport=httpx.MockTransport(lambda r: sent.append(r)))
        with pytest.raises(LLMError, match="not configured"):
            provider.generate("prompt")
    assert sent == []
    # Errors never echo the key.
    bad = GeminiProvider(FAKE_KEY, "m", transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"candidates": []})))
    with pytest.raises(LLMError) as info:
        bad.generate("prompt")
    assert FAKE_KEY not in str(info.value)


ROWS: dict[str, Callable[[Ctx], None]] = {
    "valid_json_creates_llm_cases": _valid_json_creates_llm_cases,
    "malformed_json_dropped": _malformed_json_dropped,
    "invalid_items_dropped": _invalid_items_dropped,
    "llm_only_allowed": _llm_only_allowed,
    "schema_and_llm_combined": _schema_and_llm_combined,
    "both_disabled_422": _both_disabled_422,
    "llm_error_falls_back_with_warning": _llm_error_falls_back_with_warning,
    "no_api_key_raises_llm_error": _no_api_key_raises_llm_error,
}


@pytest.mark.fr("FR6.4")
@pytest.mark.parametrize("row", list(ROWS))
def test_ATC_38_llm_strategy_with_mocked_gemini(
    row: str, client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture, make_demo_project, demo_api_clean: dict[str, Any],
) -> None:
    ROWS[row](Ctx(client, db, monkeypatch, caplog, make_demo_project,
                  demo_api_clean["base_url"]))
