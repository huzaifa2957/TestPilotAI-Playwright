"""ATC-36 (IT-1): upload -> dependency graph -> generate -> execute -> coverage, via HTTP only.

Every step goes through the backend's HTTP API (TestClient) against the running demo target
API fixture; the only direct call is the target's own ``/auth/login`` to obtain the demo
Bearer token that the user then saves as the project's auth (FR4.4).
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import DEMO_API_DIR, VALID_PASSWORD, demo_token
from tests.demo_bugs import BUG_CASES

EMAIL = "it1-user@example.com"
CATEGORIES = ["positive", "negative", "boundary", "multi_step"]


@pytest.mark.fr("FR4.1", "FR4.2", "FR17.1", "FR17.2", "FR5.1", "FR5.3", "FR6.1", "FR6.3",
                "FR6.7", "FR7.1", "FR7.2", "FR10.1", "FR10.2")
def test_ATC_36_IT1_upload_graph_generate_execute_coverage(
    client: TestClient, demo_api_clean: dict[str, Any],
) -> None:
    base_url = demo_api_clean["base_url"]

    # Register + sign in.
    reg = client.post("/api/auth/register", json={
        "full_name": "IT One", "email": EMAIL,
        "password": VALID_PASSWORD, "password_confirm": VALID_PASSWORD})
    assert reg.status_code == 201, reg.text
    login = client.post("/api/auth/login", json={"email": EMAIL, "password": VALID_PASSWORD})
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Project, base URL, Bearer auth (target token is stored encrypted, returned masked).
    created = client.post("/api/projects", json={"name": "IT-1 demo"}, headers=headers)
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    env = client.put(f"/api/projects/{pid}/environment",
                     json={"environment_name": "demo", "base_url": base_url}, headers=headers)
    assert env.status_code == 200, env.text
    token = demo_token(base_url)
    auth = client.put(f"/api/projects/{pid}/auth",
                      json={"auth_type": "bearer", "token": token}, headers=headers)
    assert auth.status_code == 200, auth.text
    assert token not in auth.text  # masked (SEC-4)

    # Upload the demo spec (FR4.1, FR4.2, FR17.1).
    spec = (DEMO_API_DIR / "openapi.yaml").read_bytes()
    up = client.post(f"/api/projects/{pid}/specifications",
                     files={"file": ("openapi.yaml", spec, "application/octet-stream")},
                     headers=headers)
    assert up.status_code == 201, up.text
    assert up.json()["format"] == "openapi3"
    assert up.json()["operations_count"] == 7

    # Dependency graph (FR5.1, FR17.2) and call sequences (FR5.3).
    graph = client.get(f"/api/projects/{pid}/dependency-graph", headers=headers)
    assert graph.status_code == 200, graph.text
    nodes = [n["id"] for n in graph.json()["nodes"]]
    edges = graph.json()["edges"]
    assert len(nodes) == 7 and edges
    assert any(e["source"] == "POST /auth/login" for e in edges)
    seqs = client.get(f"/api/projects/{pid}/sequences", headers=headers)
    assert seqs.status_code == 200 and seqs.json()["sequences"], seqs.text

    # Session: all operations, all categories, authorization confirmed (FR6.1, FR6.3, FR6.7).
    sess = client.post(f"/api/projects/{pid}/sessions", json={
        "scope": {"operation_keys": nodes}, "categories": CATEGORIES,
        "strategies": {"schema_rules": True}, "authorization_confirmed": True,
    }, headers=headers)
    assert sess.status_code == 201, sess.text
    assert sess.json()["authorization_confirmed_at"]
    sid = sess.json()["session_id"]
    run = client.post(f"/api/sessions/{sid}/run", headers=headers)
    assert run.status_code == 200, run.text
    assert run.json()["status"] == "completed"

    # Summary (FR7.1).
    summary = client.get(f"/api/sessions/{sid}/summary", headers=headers).json()
    assert summary["total"] > 0
    assert summary["total"] == summary["passed"] + summary["failed"] + summary["no_response"]

    # Planted bugs BUG-01..05 detected with the expected reasons (FR7.1, FR7.2).
    results = client.get(f"/api/sessions/{sid}/results", headers=headers).json()
    by_name = {r["test_name"]: r for r in results}
    for bug, (name, reason) in BUG_CASES.items():
        assert name in by_name, bug
        assert (by_name[name]["verdict"], by_name[name]["verdict_reason"]) == ("FAIL", reason), bug

    # Coverage (FR10.1, FR10.2).
    cov = client.get(f"/api/projects/{pid}/coverage", headers=headers)
    assert cov.status_code == 200, cov.text
    assert cov.json()["operation"] == {"covered": 7, "total": 7, "percent": 100.0}
    assert cov.json()["status_code"]["covered"] > 0

    # Workspace list shows the project as tested.
    listed = {p["id"]: p for p in client.get("/api/projects", headers=headers).json()}
    assert listed[pid]["status"] == "tested"
