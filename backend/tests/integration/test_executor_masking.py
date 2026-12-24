"""ATC-29 [FR7.3, FR17.5]: evidence, log, pool snapshot and dataset contain no plain secrets."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.masking import mask_value
from app.models.dataset import DatasetRecord
from app.models.test_session import ExecutionResult, TestCase, TestSession
from app.services.executor.service import run_session_cases
from tests.conftest import demo_token

API_KEY = "qk-7f3e9a1c55d24b8e9f01"  # test value only
LOGIN_PASSWORD = "alice-pass-1"  # demo test credential used by the login step


def _stored_text(db: Session, session_id: int) -> str:
    session = db.get(TestSession, session_id)
    results = db.query(ExecutionResult).filter(ExecutionResult.session_id == session_id).all()
    records = db.query(DatasetRecord).filter(DatasetRecord.session_id == session_id).all()
    return json.dumps({
        "results": [
            {"request": r.request, "response": r.response, "assertions": r.assertions,
             "reason": r.verdict_reason}
            for r in results
        ],
        "log": session.execution_log,
        "pool": session.resource_pool,
        "dataset": [{"key": d.operation_key, "features": d.features} for d in records],
    })


@pytest.mark.fr("FR7.3", "FR17.5")
def test_ATC_29_evidence_and_dataset_are_masked(
    client: TestClient, db: Session, make_demo_session, demo_api_clean: dict[str, Any],
) -> None:
    """Bearer token, API key in the query and login password never appear in plain text."""
    base_url = demo_api_clean["base_url"]
    token = demo_token(base_url)
    runs = {
        "bearer": make_demo_session(
            base_url, {"auth_type": "bearer", "token": token},
            categories=["positive", "multi_step"], email="alice@example.com",
        ),
        "api_key": make_demo_session(
            base_url,
            {"auth_type": "api_key", "location": "query", "param_name": "api_key",
             "value": API_KEY},
            categories=["positive", "multi_step"], email="carol@example.com",
        ),
    }
    for session_id, _ in runs.values():
        run_session_cases(db, session_id)
        text = _stored_text(db, session_id)
        assert token not in text
        assert API_KEY not in text
        assert LOGIN_PASSWORD not in text
        assert "****" in text
        pool = db.get(TestSession, session_id).resource_pool["entries"]
        assert {"key": "auth.access_token", "value": f"****{token[-4:]}"}.items() <= next(
            e for e in pool if e["key"] == "auth.access_token").items()

    # FR7.3: the detail endpoint shows masked credentials.
    session_id, headers = runs["bearer"]
    login_case = db.query(TestCase).filter(
        TestCase.session_id == session_id, TestCase.name == "POST /books [positive] positive",
    ).one()
    result = db.query(ExecutionResult).filter(ExecutionResult.test_case_id == login_case.id).one()
    detail = client.get(f"/api/sessions/{session_id}/results/{result.id}", headers=headers).json()
    assert detail["request"]["headers"]["Authorization"] == f"****{token[-4:]}"
    assert detail["assertions"][0]["assertion"] == "status"

    login = db.query(TestCase).filter(
        TestCase.session_id == session_id, TestCase.name == "POST /auth/login [positive] positive",
    ).one()
    login_result = db.query(ExecutionResult).filter(
        ExecutionResult.test_case_id == login.id).one()
    login_detail = client.get(f"/api/sessions/{session_id}/results/{login_result.id}",
                              headers=headers).json()
    assert login_detail["request"]["body"]["password"] == mask_value(LOGIN_PASSWORD)
    assert login_detail["response"]["body"]["access_token"] == f"****{token[-4:]}"

    session_id, headers = runs["api_key"]
    rows = client.get(f"/api/sessions/{session_id}/results", headers=headers).json()
    books = next(r for r in rows if r["test_name"] == "POST /books [positive] positive")
    detail = client.get(f"/api/sessions/{session_id}/results/{books['result_id']}",
                        headers=headers).json()
    assert f"api_key=%2A%2A%2A%2A{API_KEY[-4:]}" in detail["request"]["url"]
