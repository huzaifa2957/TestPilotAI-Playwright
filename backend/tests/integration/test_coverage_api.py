"""ATC-34 [FR10.2, FR10.4]: status-code pair coverage and the per-operation view.

Hand-built part: documented pairs (exact codes and an NXX range) are counted, ``default`` is
excluded, an undocumented 500 is listed but not counted. API part (demo API): after a full
session, ``GET /coverage`` reports operation coverage 7/7 and the project list (FR3.1)
shows the same numbers.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.services.coverage.calculator import compute_coverage
from app.services.coverage.models import ExecutionRecord
from app.services.parser.normalizer import NormalizedOperation
from app.services.parser.pipeline import parse_specification
from tests.conftest import DEMO_API_DIR, demo_token

METRICS = ("operation", "path", "parameter", "value_partition", "status_code")


def _op(key: str, responses: list[str], params: list[dict[str, Any]] | None = None
        ) -> NormalizedOperation:
    method, path = key.split(" ", 1)
    return NormalizedOperation.model_validate({
        "key": key, "method": method.lower(), "path": path, "parameters": params or [],
        "responses": {code: {"description": code} for code in responses},
    })


def _hand_built_checks() -> None:
    ops = [
        _op("GET /a", ["200", "404", "default"],
            [{"name": "q", "location": "query", "schema": {"type": "boolean"}}]),
        _op("POST /b", ["201", "4XX"]),
        _op("GET /c", ["200"]),
    ]
    execs = [
        ExecutionRecord(operation_key="GET /a", sent_parameters=frozenset({"query.q"}),
                        partitions=["GET /a|query.q|true"], status_code=200),
        ExecutionRecord(operation_key="GET /a", status_code=500),  # undocumented
        ExecutionRecord(operation_key="POST /b", status_code=201),
        ExecutionRecord(operation_key="POST /b", status_code=422),  # matches 4XX
        ExecutionRecord(operation_key="POST /b", status_code=400),  # same 4XX pair
        ExecutionRecord(operation_key="GET /c", status_code=None),  # NO_RESPONSE
    ]
    report = compute_coverage(ops, execs)
    # Pairs: GET /a 200, 404 (default excluded); POST /b 201, 4XX; GET /c 200 -> 5.
    assert report.status_code.model_dump() == {"covered": 3, "total": 5, "percent": 60.0}
    assert [u.model_dump() for u in report.undocumented_observed] == [
        {"operation_key": "GET /a", "status_code": 500}]
    per_op = {p.operation_key: p.model_dump() for p in report.per_operation}
    assert per_op["GET /a"] == {
        "operation_key": "GET /a", "exercised": True,
        "partitions_covered": ["GET /a|query.q|true"], "partitions_total": 2,
        "observed_statuses": [200, 500], "documented_statuses": ["200", "404"],
    }
    assert per_op["POST /b"]["observed_statuses"] == [201, 400, 422]
    assert per_op["POST /b"]["documented_statuses"] == ["201", "4XX"]
    assert per_op["GET /c"]["exercised"] is False and per_op["GET /c"]["observed_statuses"] == []
    assert report.operation.model_dump() == {"covered": 2, "total": 3, "percent": 66.7}


def _demo_operation_keys() -> list[str]:
    path = DEMO_API_DIR / "openapi.yaml"
    result = parse_specification(path.name, path.read_bytes())
    assert result.normalized is not None
    return [op.key for op in result.normalized.operations]


@pytest.mark.fr("FR10.2", "FR10.4")
def test_ATC_34_status_code_pairs_and_per_operation_view(
    client: TestClient, make_demo_project, auth_headers, new_project,
    demo_api_clean: dict[str, Any],
) -> None:
    _hand_built_checks()

    base_url = demo_api_clean["base_url"]
    project_id, headers = make_demo_project(
        base_url, {"auth_type": "bearer", "token": demo_token(base_url)})

    # Before any run: 0/7 exercised, status spec_valid; coverage 0/7.
    listed = {p["id"]: p for p in client.get("/api/projects", headers=headers).json()}
    assert listed[project_id]["exercised_operations"] == {"covered": 0, "total": 7}
    assert listed[project_id]["status"] == "spec_valid"
    before = client.get(f"/api/projects/{project_id}/coverage", headers=headers)
    assert before.status_code == 200, before.text
    assert before.json()["operation"] == {"covered": 0, "total": 7, "percent": 0.0}
    assert before.json()["session_ids"] == []

    # Full session: every operation, every category.
    keys = _demo_operation_keys()
    assert len(keys) == 7
    created = client.post(
        f"/api/projects/{project_id}/sessions",
        json={"scope": {"operation_keys": keys},
              "categories": ["positive", "negative", "boundary", "multi_step"],
              "strategies": {"schema_rules": True}, "authorization_confirmed": True},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    sid = created.json()["session_id"]
    run = client.post(f"/api/sessions/{sid}/run", headers=headers)
    assert run.status_code == 200 and run.json()["status"] == "completed", run.text

    coverage = client.get(f"/api/projects/{project_id}/coverage", headers=headers)
    assert coverage.status_code == 200, coverage.text
    body = coverage.json()
    for name in METRICS:  # USE-5: every metric is covered/total/percent
        assert set(body[name]) == {"covered", "total", "percent"}
        m = body[name]
        assert 0 <= m["covered"] <= m["total"]
        assert m["percent"] == (round(100 * m["covered"] / m["total"], 1) if m["total"] else 0.0)
    assert body["operation"] == {"covered": 7, "total": 7, "percent": 100.0}
    assert body["path"] == {"covered": 5, "total": 5, "percent": 100.0}
    assert body["session_ids"] == [sid]
    assert body["status_code"]["covered"] > 0
    # BUG-03: POST /orders answers 200 (documents 201) -> listed, not counted.
    assert {"operation_key": "POST /orders", "status_code": 200} in body["undocumented_observed"]
    per_op = {p["operation_key"]: p for p in body["per_operation"]}
    assert set(per_op) == set(keys)
    assert all(p["exercised"] and p["observed_statuses"] for p in per_op.values())
    post_books = per_op["POST /books"]
    assert "POST /books|body.title|too_short" in post_books["partitions_covered"]
    assert 500 in post_books["observed_statuses"]  # BUG-01
    assert "Authorization" not in str(body)  # auth headers are not coverage parameters

    # session_id filter gives the same figures for the only session.
    one = client.get(f"/api/projects/{project_id}/coverage", params={"session_id": sid},
                     headers=headers).json()
    assert {n: one[n] for n in METRICS} == {n: body[n] for n in METRICS}

    # The project list shows the same operation numbers and status "tested" (FR3.1).
    listed = {p["id"]: p for p in client.get("/api/projects", headers=headers).json()}
    assert listed[project_id]["exercised_operations"] == {"covered": 7, "total": 7}
    assert listed[project_id]["status"] == "tested"
    detail = client.get(f"/api/projects/{project_id}", headers=headers).json()
    assert detail["exercised_operations"] == {"covered": 7, "total": 7}
    assert detail["status"] == "tested"

    # Unknown session -> 404; project without a spec -> 409; another user -> 404.
    assert client.get(f"/api/projects/{project_id}/coverage", params={"session_id": 99999},
                      headers=headers).status_code == 404
    empty_project = new_project(headers, name="No spec yet")
    no_spec = client.get(f"/api/projects/{empty_project}/coverage", headers=headers)
    assert no_spec.status_code == 409
    bob = auth_headers("bob@example.com")
    assert client.get(f"/api/projects/{project_id}/coverage", headers=bob).status_code == 404
