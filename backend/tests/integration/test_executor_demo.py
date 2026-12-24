"""ATC-28 [FR7.1, FR7.2, FR7.4]: execute generated cases against the demo target API."""

from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.enums import Verdict
from app.models.test_session import ExecutionResult, TestCase, TestSession
from app.services.executor.service import run_session_cases
from tests.conftest import demo_token
from tests.demo_bugs import BUG_CASES

SEQ_GET_ORDER = "GET /orders/{orderId} [multi_step] sequence:op:GET /orders/{orderId}"
SEQ_POST_ORDER = "POST /orders [multi_step] sequence:op:POST /orders"


def _ts(entry: dict[str, Any]) -> datetime:
    assert entry["ts"].endswith("Z") and len(entry["ts"]) == 24, entry["ts"]
    return datetime.fromisoformat(entry["ts"])


@pytest.mark.fr("FR7.1", "FR7.2", "FR7.4")
def test_ATC_28_execute_cases_against_demo_api(
    client: TestClient, db: Session, make_demo_session, auth_headers,
    demo_api_clean: dict[str, Any],
) -> None:
    """All categories run; the five functional planted bugs FAIL with the right reasons."""
    base_url = demo_api_clean["base_url"]
    session_id, headers = make_demo_session(
        base_url, {"auth_type": "bearer", "token": demo_token(base_url)},
    )
    run_session_cases(db, session_id)
    session = db.get(TestSession, session_id)
    assert session.status == "completed"
    assert session.started_at is not None and session.finished_at >= session.started_at

    cases = {c.name: c for c in db.query(TestCase).filter(TestCase.session_id == session_id)}
    results = db.query(ExecutionResult).filter(ExecutionResult.session_id == session_id).all()

    # FR7.1: summary totals are consistent.
    summary = client.get(f"/api/sessions/{session_id}/summary", headers=headers).json()
    assert summary["total"] == len(cases) > 0
    assert summary["total"] == summary["passed"] + summary["failed"] + summary["no_response"]
    if summary["no_response"]:  # show why (transport error type) instead of a bare count
        log = client.get(f"/api/sessions/{session_id}/log", headers=headers).json()
        pytest.fail("unexpected NO_RESPONSE: " + " | ".join(
            e["message"] for e in log if e["level"] == "WARNING" and (
                "no response" in e["message"] or "connection" in e["message"])))
    assert summary["failed"] >= 5
    assert summary["duration_ms"] > 0

    # FR7.2: planted bugs detected, verdict from the assertion (expected 4xx = PASS).
    for bug, (name, reason) in BUG_CASES.items():
        assert (cases[name].verdict, cases[name].verdict_reason) == (Verdict.FAIL, reason), bug
    assert cases["GET /books [positive] positive"].verdict is Verdict.PASS
    assert cases["POST /books [negative] missing_required:title"].verdict is Verdict.PASS  # 422
    assert cases["POST /books [negative] missing_auth"].verdict is Verdict.PASS  # 401
    # Multi-step: BUG-03 at POST /orders is the first failing step, the chain continues and
    # the final GET step still shows BUG-04 (user decision 2026-12-10).
    seq = cases[SEQ_GET_ORDER]
    assert (seq.verdict, seq.verdict_reason) == (Verdict.FAIL, "unexpected_status at POST /orders")
    steps = sorted((r for r in results if r.test_case_id == seq.id), key=lambda r: r.step_index)
    assert [r.step_index for r in steps] == list(range(len(seq.steps)))
    assert steps[-1].verdict_reason == "schema_violation"
    assert cases[SEQ_POST_ORDER].verdict_reason == "unexpected_status at POST /orders"
    assert all(r.latency_ms is not None and r.latency_ms > 0 for r in results)

    # FR7.2 endpoint: rows, filters.
    rows = client.get(f"/api/sessions/{session_id}/results", headers=headers).json()
    assert len(rows) == summary["total"]
    bug01 = next(r for r in rows if r["test_name"] == BUG_CASES["BUG-01"][0])
    assert bug01 | {"result_id": 0, "test_case_id": 0, "latency_ms": 0} == {
        "result_id": 0, "test_case_id": 0, "test_name": BUG_CASES["BUG-01"][0],
        "operation": "POST /books", "category": "boundary", "expected": "422",
        "actual_status": 500, "verdict": "FAIL", "verdict_reason": "server_error",
        "latency_ms": 0, "steps": [],
    }
    seq_row = next(r for r in rows if r["test_name"] == SEQ_GET_ORDER)
    assert len(seq_row["steps"]) == len(seq.steps)
    failed = client.get(f"/api/sessions/{session_id}/results?verdict=FAIL",
                        headers=headers).json()
    assert len(failed) == summary["failed"] and all(r["verdict"] == "FAIL" for r in failed)
    boundary = client.get(f"/api/sessions/{session_id}/results?category=boundary",
                          headers=headers).json()
    assert boundary and all(r["category"] == "boundary" for r in boundary)

    # FR7.4: timestamped log, non-decreasing, with prerequisites and captured values.
    log = client.get(f"/api/sessions/{session_id}/log", headers=headers).json()
    stamps = [_ts(e) for e in log]
    assert stamps == sorted(stamps)
    messages = [e["message"] for e in log]
    assert any(m.startswith("resolved prerequisite POST /books -> book.id=") for m in messages)
    assert any(m.startswith("captured auth.access_token=****") for m in messages)
    assert any("GET /books/999999 -> 200 FAIL accepted_invalid_input" in m for m in messages)

    # SEC-2: another user sees nothing; unknown result id is 404.
    other = auth_headers("bob@example.com")
    for path in ("summary", "results", f"results/{bug01['result_id']}", "log"):
        assert client.get(f"/api/sessions/{session_id}/{path}", headers=other).status_code == 404
    assert client.get(f"/api/sessions/{session_id}/results/999999",
                      headers=headers).status_code == 404
