"""ATC-32 [FR6.1, FR6.3]: session scope and categories limit the generated tests (demo API).

Also covers the masked resource-pool snapshot (FR5.4, SEC-5) and owner-only access (SEC-2).
"""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.test_session import TestCase
from tests.conftest import demo_token

SEQUENCE_ID = "op:GET /orders/{orderId}"


def _create(client: TestClient, headers: dict[str, str], project_id: int,
            scope: dict[str, Any], categories: list[str]) -> int:
    response = client.post(
        f"/api/projects/{project_id}/sessions",
        json={"scope": scope, "categories": categories,
              "strategies": {"schema_rules": True}, "authorization_confirmed": True},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["session_id"]


@pytest.mark.fr("FR6.1", "FR6.3")
def test_ATC_32_scope_and_categories_limit_generated_tests(
    client: TestClient, db: Session, make_demo_project, auth_headers,
    demo_api_clean: dict[str, Any],
) -> None:
    base_url = demo_api_clean["base_url"]
    token = demo_token(base_url)
    project_id, headers = make_demo_project(base_url, {"auth_type": "bearer", "token": token})

    # 1) Operation scope + boundary only: every case is a POST /orders boundary case.
    sid = _create(client, headers, project_id, {"operation_keys": ["POST /orders"]}, ["boundary"])
    run = client.post(f"/api/sessions/{sid}/run", headers=headers)
    assert run.status_code == 200, run.text
    summary = run.json()
    assert summary["session_id"] == sid and summary["status"] == "completed"

    cases = db.query(TestCase).filter(TestCase.session_id == sid).all()
    assert cases and summary["total"] == len(cases)
    assert summary["total"] == summary["passed"] + summary["failed"] + summary["no_response"]
    results = client.get(f"/api/sessions/{sid}/results", headers=headers).json()
    assert len(results) == len(cases)
    assert {(r["operation"], r["category"]) for r in results} == {("POST /orders", "boundary")}
    by_name = {r["test_name"]: r for r in results}
    bug05 = by_name["POST /orders [boundary] at_max:quantity"]  # BUG-05 found
    assert (bug05["verdict"], bug05["verdict_reason"]) == ("FAIL", "server_error")

    # Already completed: cannot run again.
    again = client.post(f"/api/sessions/{sid}/run", headers=headers)
    assert again.status_code == 409

    # 2) Workflow scope + multi_step only: exactly one multi-step case, which runs.
    seq_sid = _create(client, headers, project_id, {"sequence_id": SEQUENCE_ID}, ["multi_step"])
    run = client.post(f"/api/sessions/{seq_sid}/run", headers=headers)
    assert run.status_code == 200, run.text
    assert run.json()["total"] == 1
    seq_cases = db.query(TestCase).filter(TestCase.session_id == seq_sid).all()
    assert len(seq_cases) == 1
    assert seq_cases[0].category == "multi_step"
    assert seq_cases[0].rule == f"sequence:{SEQUENCE_ID}"
    assert [s["operation"] for s in seq_cases[0].steps][-1] == "GET /orders/{orderId}"

    # Detail shows scope, categories and the confirmation user and time (SEC-9).
    detail = client.get(f"/api/sessions/{seq_sid}", headers=headers).json()
    assert detail["scope"] == {"sequence_id": SEQUENCE_ID}
    assert detail["categories"] == ["multi_step"]
    assert detail["authorization_confirmed"] is True
    assert detail["authorization_confirmed_by"] is not None
    assert detail["authorization_confirmed_at"] is not None
    assert detail["totals"]["total"] == 1
    listed = client.get(f"/api/projects/{project_id}/sessions", headers=headers).json()
    assert {s["id"] for s in listed} == {sid, seq_sid}

    # FR5.4: masked token and captured ids in the pool snapshot.
    pool_response = client.get(f"/api/sessions/{seq_sid}/resource-pool", headers=headers)
    assert pool_response.status_code == 200
    pool = {e["key"]: e for e in pool_response.json()["entries"]}
    assert pool["auth.access_token"]["secret"] is True
    assert pool["auth.access_token"]["value"].startswith("****")
    assert token not in json.dumps(pool_response.json())
    assert "book.id" in pool and "order.id" in pool
    assert pool["order.id"]["secret"] is False

    # SEC-2: another user cannot read, run or list the session.
    bob = auth_headers("bob@example.com")
    for path in (f"/api/sessions/{seq_sid}", f"/api/sessions/{seq_sid}/resource-pool",
                 f"/api/projects/{project_id}/sessions"):
        assert client.get(path, headers=bob).status_code == 404, path
    fresh = _create(client, headers, project_id, {"operation_keys": ["GET /books"]}, ["positive"])
    assert client.post(f"/api/sessions/{fresh}/run", headers=bob).status_code == 404
    assert client.post(
        f"/api/projects/{project_id}/sessions",
        json={"scope": {"operation_keys": ["GET /books"]}, "categories": ["positive"],
              "strategies": {"schema_rules": True}, "authorization_confirmed": True},
        headers=bob,
    ).status_code == 404
    assert client.get(f"/api/sessions/{fresh}", headers=headers).json()["status"] == "ready"
