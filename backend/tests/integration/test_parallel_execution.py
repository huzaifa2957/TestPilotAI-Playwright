"""ATC-40 [FR7.5]: parallel batch execution with a maximum concurrency of 4.

A decision table: each row checks one rule of the ordered-batch executor
(``services/executor/batching.py`` + ``Executor.run_cases``).
"""

import json
import threading
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

import httpx
import pytest
from sqlalchemy.orm import Session

from app.models.enums import TestCategory
from app.models.test_session import ExecutionResult, TestCase
from app.services.auth_material import AuthMaterial
from app.services.executor.batching import plan_batches, validate_concurrency
from app.services.executor.runner import Executor
from app.services.executor.service import run_session_cases
from app.services.generator.models import ExpectedSpec, RequestSpec, TestCaseSpec, TestStep
from app.services.odg.graph import build_odg
from app.services.odg.inference import infer_dependencies
from app.services.odg.sequences import break_cycles
from app.services.parser.pipeline import parse_specification
from tests.conftest import DEMO_API_DIR, demo_token
from tests.integration.test_executor_masking import _stored_text

TOKEN = "tok-parallel-5d1e8a9b7c3f"  # test value only
DELAY_S = 0.05
CASE_HEADER = "X-Test-Case"


class Recorder:
    """Mock target API: records in-flight requests, their order and their time intervals."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.in_flight = 0
        self.peak = 0
        self.arrivals: list[tuple[str, str]] = []  # (case tag, "METHOD path")
        self.intervals: list[tuple[str, float, float]] = []  # (method, start, end)

    def handler(self, request: httpx.Request) -> httpx.Response:
        start = time.perf_counter()
        with self.lock:
            self.in_flight += 1
            self.peak = max(self.peak, self.in_flight)
            self.arrivals.append((request.headers.get(CASE_HEADER, ""),
                                  f"{request.method} {request.url.raw_path.decode()}"))
        try:
            time.sleep(DELAY_S)
            echo = request.headers.get("Authorization", "")  # a leaky API echoing the token
            if request.method == "POST":
                return httpx.Response(201, json={"id": 6, "title": "T", "author": "A",
                                                 "price": 1.0, "genre": "fiction",
                                                 "stock": 1, "echo": echo})
            if request.url.path == "/books":
                return httpx.Response(200, json=[{"id": 1, "title": "T", "author": "A",
                                                  "price": 1.0, "genre": "fiction",
                                                  "stock": 1}])
            return httpx.Response(404, json={"detail": f"not found {echo}"})
        finally:
            with self.lock:
                self.in_flight -= 1
                self.intervals.append((request.method, start, time.perf_counter()))


def _demo_setup() -> tuple[dict[str, Any], Any]:
    parsed = parse_specification("openapi.yaml", (DEMO_API_DIR / "openapi.yaml").read_bytes())
    ops = parsed.normalized.operations
    dag, _ = break_cycles(build_odg(ops, infer_dependencies(ops).dependencies))
    return {o.key: o for o in ops}, dag


def _get(tag: str, op: str = "GET /books", path_params: dict[str, Any] | None = None,
         expected: int = 200) -> TestCaseSpec:
    return TestCaseSpec(
        operation_key=op, category=TestCategory.POSITIVE, rule="positive", name=tag,
        request=RequestSpec(path_params=path_params or {}, headers={CASE_HEADER: tag}),
        expected=ExpectedSpec(status_codes=[expected]),
    )


def _post(tag: str) -> TestCaseSpec:
    return TestCaseSpec(
        operation_key="POST /books", category=TestCategory.POSITIVE, rule="positive",
        name=tag, expected=ExpectedSpec(status_codes=[201]),
        request=RequestSpec(headers={CASE_HEADER: tag}, body={
            "title": "T", "author": "A", "price": 1.0, "genre": "fiction"}),
    )


def _read_only_multi_step(tag: str) -> TestCaseSpec:
    steps = [
        TestStep(operation="GET /books", request=RequestSpec(headers={CASE_HEADER: tag}),
                 expected=ExpectedSpec(status_codes=[200])),
        TestStep(operation="GET /books", request=RequestSpec(query={"limit": 1},
                                                             headers={CASE_HEADER: tag}),
                 expected=ExpectedSpec(status_codes=[200])),
        TestStep(operation="GET /books", request=RequestSpec(query={"limit": 2},
                                                             headers={CASE_HEADER: tag}),
                 expected=ExpectedSpec(status_codes=[200])),
    ]
    return TestCaseSpec(
        operation_key="GET /books", category=TestCategory.MULTI_STEP, rule="sequence:test",
        name=tag, request=RequestSpec(), steps=steps, expected=ExpectedSpec(status_codes=[200]),
    )


def _executor(recorder: Recorder) -> Executor:
    operations, dag = _demo_setup()
    return Executor(
        "http://target.test", AuthMaterial(headers={"Authorization": f"Bearer {TOKEN}"}),
        client=httpx.Client(transport=httpx.MockTransport(recorder.handler)),
        operations=operations, graph=dag,
    )


def _mixed_read_cases() -> list[TestCaseSpec]:
    cases = [_get(f"get-{i}") for i in range(8)]
    # GET /orders/{orderId} is protected: the Bearer token is attached (masking check).
    cases += [_get(f"unknown-{i}", "GET /orders/{orderId}", {"orderId": 999999 + i}, 404)
              for i in range(4)]
    cases.insert(5, _read_only_multi_step("multi"))
    return cases


def _stamps(log: list[dict[str, str]]) -> list[datetime]:
    return [datetime.fromisoformat(e["ts"]) for e in log]


def _verdicts(outcomes: list[Any]) -> list[tuple[str, str]]:
    return [(str(o.verdict), o.reason) for o in outcomes]


# --- rows ---------------------------------------------------------------------------------


def _mock_max_in_flight_4(_: pytest.FixtureRequest) -> None:
    cases = _mixed_read_cases()
    sequential = Recorder()
    seq_outcomes = _executor(sequential).run_cases(cases, max_concurrency=1)
    recorder = Recorder()
    executor = _executor(recorder)
    started = time.perf_counter()
    outcomes = executor.run_cases(cases)  # default max_concurrency = 4
    elapsed = time.perf_counter() - started

    assert 1 < recorder.peak <= 4
    assert elapsed < len(recorder.arrivals) * DELAY_S  # faster than sequential
    assert _verdicts(outcomes) == _verdicts(seq_outcomes)  # same verdicts per case
    assert [o.steps[0].request["headers"][CASE_HEADER] for o in outcomes] == \
        [c.name for c in cases]  # outcomes in case order
    # Multi-step: the steps of a case arrive in their planned order.
    multi = [path for tag, path in recorder.arrivals if tag == "multi"]
    assert multi == ["GET /books", "GET /books?limit=1", "GET /books?limit=2"]
    assert [s.step_index for s in outcomes[5].steps] == [0, 1, 2]
    # FR7.4 log ordered by timestamp; CON-9 masking holds under concurrency.
    assert _stamps(executor.log) == sorted(_stamps(executor.log))
    text = json.dumps([[s.request, s.response, s.assertions] for o in outcomes for s in o.steps])
    assert TOKEN not in text and TOKEN not in json.dumps(executor.log)
    protected = [o.steps[0] for o in outcomes if o.steps[0].operation_key.startswith("GET /o")]
    assert len(protected) == 4
    assert all(s.request["headers"]["Authorization"].startswith("****") for s in protected)
    assert all(TOKEN[-4:] in s.request["headers"]["Authorization"] for s in protected)


def _concurrency_1_is_sequential(_: pytest.FixtureRequest) -> None:
    recorder = Recorder()
    _executor(recorder).run_cases(_mixed_read_cases(), max_concurrency=1)
    assert recorder.peak == 1


def _write_case_is_barrier(_: pytest.FixtureRequest) -> None:
    cases = [_get("a"), _get("b"), _get("c"), _post("w"), _get("d"), _get("e"), _get("f")]
    operations, _dag = _demo_setup()
    assert plan_batches(cases, operations) == [[0, 1, 2], [3], [4, 5, 6]]
    recorder = Recorder()
    outcomes = _executor(recorder).run_cases(cases, max_concurrency=4)
    (_, p_start, p_end), = [i for i in recorder.intervals if i[0] == "POST"]
    others = [i for i in recorder.intervals if i[0] != "POST"]
    assert all(end <= p_start or start >= p_end for _, start, end in others)
    assert recorder.peak > 1  # the GET batches still ran in parallel
    assert outcomes[3].steps[0].response is not None
    assert TOKEN not in json.dumps(outcomes[3].steps[0].response)  # echoed token masked


def _invalid_concurrency_rejected(_: pytest.FixtureRequest) -> None:
    for bad in (0, 5, -1, True, 2.5):
        with pytest.raises(ValueError):
            validate_concurrency(bad)  # type: ignore[arg-type]
    assert [validate_concurrency(n) for n in (1, 2, 3, 4)] == [1, 2, 3, 4]
    recorder = Recorder()
    with pytest.raises(ValueError):
        _executor(recorder).run_cases([_get("x")], max_concurrency=5)
    assert recorder.arrivals == []


def _demo_api_same_verdicts(request: pytest.FixtureRequest) -> None:
    db: Session = request.getfixturevalue("db")
    make_demo_session = request.getfixturevalue("make_demo_session")
    base_url = request.getfixturevalue("demo_api_clean")["base_url"]
    runs: dict[int, dict[str, tuple[Any, Any]]] = {}
    for workers, email in ((1, "alice@example.com"), (4, "carol@example.com")):
        assert httpx.post(f"{base_url}/__reset", timeout=5.0).status_code == 200
        token = demo_token(base_url)
        session_id, _ = make_demo_session(base_url, {"auth_type": "bearer", "token": token},
                                          email=email)
        run_session_cases(db, session_id, max_concurrency=workers)
        cases = db.query(TestCase).filter(TestCase.session_id == session_id).all()
        runs[workers] = {c.name: (c.verdict, c.verdict_reason) for c in cases}
        assert all(v is not None for v, _ in runs[workers].values())
        for case in cases:
            if case.steps:
                idx = [r.step_index for r in db.query(ExecutionResult)
                       .filter(ExecutionResult.test_case_id == case.id)
                       .order_by(ExecutionResult.id)]
                assert idx == list(range(len(idx))), case.name
        assert token not in _stored_text(db, session_id)
    assert runs[1] == runs[4]


ROWS: dict[str, Callable[[pytest.FixtureRequest], None]] = {
    "mock_max_in_flight_4": _mock_max_in_flight_4,
    "concurrency_1_is_sequential": _concurrency_1_is_sequential,
    "write_case_is_barrier": _write_case_is_barrier,
    "invalid_concurrency_rejected": _invalid_concurrency_rejected,
    "demo_api_same_verdicts": _demo_api_same_verdicts,
}


@pytest.mark.fr("FR7.5")
@pytest.mark.parametrize("row", list(ROWS))
def test_ATC_40_parallel_execution_respects_max_4(row: str, request: pytest.FixtureRequest) -> None:
    """In-flight requests never exceed 4; verdicts, step order, log order and masking hold."""
    ROWS[row](request)
