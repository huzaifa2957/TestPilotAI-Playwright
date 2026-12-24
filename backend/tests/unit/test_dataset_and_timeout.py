"""ATC-30 [FR17.5]: one dataset record per executed request; timeout retried once (REL-6)."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy.orm import Session

from app.models.dataset import DatasetRecord
from app.models.enums import Verdict
from app.models.test_session import ExecutionResult, TestCase
from app.services.auth_material import AuthMaterial
from app.services.executor.dataset import export_dataset
from app.services.executor.features import FEATURE_KEYS
from app.services.executor.runner import Executor
from app.services.executor.service import run_session_cases
from app.services.generator.service import generate
from app.services.odg.graph import build_odg
from app.services.odg.inference import infer_dependencies
from app.services.odg.sequences import break_cycles
from app.services.parser.pipeline import parse_specification
from tests.conftest import DEMO_API_DIR, demo_token

RESPONSE_DERIVED = {"status", "status_code", "latency", "latency_ms", "response", "verdict",
                    "verdict_reason", "label", "actual_status"}


def _timeout_client(plan: list[str], calls: list[str]) -> httpx.Client:
    """Mock transport: each request pops the next action ('timeout' or 'ok')."""

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        action = plan.pop(0) if plan else "timeout"
        if action == "timeout":
            raise httpx.ReadTimeout("mocked timeout", request=request)
        return httpx.Response(200, json=[{"id": 1, "title": "T", "author": "A", "price": 1.0,
                                          "genre": "fiction", "stock": 1}])

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.mark.fr("FR17.5")
def test_ATC_30_dataset_record_per_executed_test_and_timeout_rule(
    db: Session, make_demo_session, demo_api_clean: dict[str, Any], tmp_path: Path,
) -> None:
    """Records match results with a status; NO_RESPONSE gets none; export writes JSONL."""
    base_url = demo_api_clean["base_url"]
    session_id, _ = make_demo_session(
        base_url, {"auth_type": "bearer", "token": demo_token(base_url)},
        categories=["positive", "negative", "multi_step"],
    )
    run_session_cases(db, session_id)
    results = db.query(ExecutionResult).filter(ExecutionResult.session_id == session_id).all()
    records = db.query(DatasetRecord).filter(DatasetRecord.session_id == session_id).all()
    by_result: dict[int, list[DatasetRecord]] = {}
    for rec in records:
        by_result.setdefault(rec.execution_result_id, []).append(rec)
    assert results and all(r.status_code is not None for r in results)
    for r in results:
        assert len(by_result.get(r.id, [])) == 1, r.id
        rec = by_result[r.id][0]
        assert rec.label == f"{r.status_code // 100}xx"
        assert rec.status_code == r.status_code
        assert set(rec.features) == set(FEATURE_KEYS)
        assert not set(rec.features) & RESPONSE_DERIVED
    assert len(records) == len(results)
    # Pre-execution features reflect the planned request only.
    missing = db.query(TestCase).filter(
        TestCase.session_id == session_id,
        TestCase.name == "POST /books [negative] missing_required:title").one()
    feats = by_result[next(r.id for r in results if r.test_case_id == missing.id)][0].features
    assert feats["missing_required_count"] == 1 and feats["rule_type"] == "missing_required"
    assert feats["has_auth"] is True and feats["auth_omitted"] is False

    # Timeout twice -> one retry, NO_RESPONSE, no dataset record (REL-6).
    timeout_session, _ = make_demo_session(
        base_url, {"auth_type": "none"}, categories=["positive"], email="dave@example.com",
    )
    calls: list[str] = []
    run_session_cases(db, timeout_session, client=_timeout_client([], calls), timeout=0.01)
    t_cases = db.query(TestCase).filter(TestCase.session_id == timeout_session).all()
    t_results = db.query(ExecutionResult).filter(
        ExecutionResult.session_id == timeout_session).all()
    assert len(calls) == 2 * len(t_cases)
    assert all(c.verdict is Verdict.NO_RESPONSE for c in t_cases)
    assert t_results and all(
        r.verdict_reason == "no_response" and r.status_code is None and r.response is None
        for r in t_results
    )
    assert db.query(DatasetRecord).filter(
        DatasetRecord.session_id == timeout_session).count() == 0

    # Timeout once, then 200 -> retried and PASS.
    parsed = parse_specification("openapi.yaml", (DEMO_API_DIR / "openapi.yaml").read_bytes())
    ops = parsed.normalized.operations
    dag, _ = break_cycles(build_odg(ops, infer_dependencies(ops).dependencies))
    case = generate(parsed.normalized, operations_scope=["GET /books"],
                    categories=["positive"])[0]
    calls = []
    executor = Executor("http://target.test", AuthMaterial(), timeout=0.01,
                        client=_timeout_client(["timeout", "ok"], calls),
                        operations={o.key: o for o in ops}, graph=dag)
    outcome = executor.run_case(case)
    assert len(calls) == 2
    assert (outcome.verdict, outcome.reason) == (Verdict.PASS, "ok")
    assert outcome.steps[0].latency_ms > 0
    assert any("retrying once" in e["message"] for e in executor.log)

    # Export: valid JSONL, one object per record, masked.
    out = tmp_path / "dataset.jsonl"
    count = export_dataset(db, out)
    lines = out.read_text(encoding="utf-8").splitlines()
    assert count == len(lines) == db.query(DatasetRecord).count() > 0
    rows = [json.loads(line) for line in lines]
    assert {"operation_key", "features", "label", "status_code"} <= set(rows[0])
    assert {r["label"] for r in rows} <= {"2xx", "4xx", "5xx"}
