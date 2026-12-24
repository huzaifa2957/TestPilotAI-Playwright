"""ATC-20 [FR17.2, FR5.1, FR5.2]: ODG built after a valid upload and exposed via the API."""

import logging

import pytest
from fastapi.testclient import TestClient

from tests.conftest import DEMO_API_DIR

DEMO_SPEC = DEMO_API_DIR / "openapi.yaml"

EXPECTED_DATA_EDGES = {
    ("POST /books", "GET /books/{bookId}"),
    ("POST /books", "POST /orders"),
    ("POST /orders", "GET /orders/{orderId}"),
    ("POST /orders", "DELETE /orders/{orderId}"),
}
EXPECTED_AUTH_EDGES = {
    ("POST /auth/login", consumer)
    for consumer in ("POST /books", "POST /orders", "GET /orders/{orderId}",
                     "DELETE /orders/{orderId}")
}


@pytest.mark.fr("FR17.2", "FR5.1", "FR5.2")
def test_ATC_20_odg_built_after_upload_and_exposed(
    client: TestClient, auth_headers, new_project, upload_spec, caplog: pytest.LogCaptureFixture
) -> None:
    headers = auth_headers()
    pid = new_project(headers)
    graph_url = f"/api/projects/{pid}/dependency-graph"

    # No valid spec yet -> 409, like the explorer.
    assert client.get(graph_url, headers=headers).status_code == 409

    # FR17.2: a valid upload builds the ODG automatically.
    caplog.set_level(logging.INFO, logger="app.services.odg.service")
    response = upload_spec(headers, pid, "openapi.yaml", content=DEMO_SPEC.read_bytes())
    assert response.status_code == 201, response.text
    assert "ODG built for spec" in caplog.text

    graph_response = client.get(graph_url, headers=headers)
    assert graph_response.status_code == 200, graph_response.text
    graph = graph_response.json()
    assert {n["id"] for n in graph["nodes"]} == {
        "POST /auth/login", "GET /books", "POST /books", "GET /books/{bookId}",
        "POST /orders", "GET /orders/{orderId}", "DELETE /orders/{orderId}",
    }
    assert all(n["method"] and n["path"] for n in graph["nodes"])
    pairs = {(e["source"], e["target"], e["kind"]) for e in graph["edges"]}
    assert {(s, t, "data") for s, t in EXPECTED_DATA_EDGES} <= pairs
    assert {(s, t, "auth") for s, t in EXPECTED_AUTH_EDGES} <= pairs
    assert all(0.5 <= e["confidence"] <= 1.0 for e in graph["edges"])
    assert all(e["target"] != "POST /auth/login" for e in graph["edges"])
    assert graph["unresolved_parameters"] == []

    # FR5.2: selecting a dependency shows the binding.
    edge = next(
        e for e in graph["edges"]
        if (e["source"], e["target"]) == ("POST /books", "GET /books/{bookId}")
    )
    detail_url = f"/api/projects/{pid}/dependencies/{edge['id']}"
    detail = client.get(detail_url, headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json() == {
        "id": edge["id"],
        "producer_operation": "POST /books",
        "producer_field": "id",
        "consumer_operation": "GET /books/{bookId}",
        "consumer_field": "bookId",
        "consumer_location": "path",
        "kind": "data",
        "confidence": pytest.approx(0.9),
        "reason": detail.json()["reason"],
    }
    assert "resource match" in detail.json()["reason"]
    assert client.get(
        f"/api/projects/{pid}/dependencies/999999", headers=headers
    ).status_code == 404

    # FR17.1/FR17.2: an invalid upload leaves the graph unchanged.
    assert upload_spec(headers, pid, "invalid_missing_info.yaml").status_code == 422
    assert client.get(graph_url, headers=headers).json() == graph
    assert client.get(detail_url, headers=headers).status_code == 200

    # SEC-2: another user sees neither the graph nor the dependency.
    other = auth_headers("bob@example.com")
    assert client.get(graph_url, headers=other).status_code == 404
    assert client.get(detail_url, headers=other).status_code == 404

    # Petstore v3 also produces a graph without errors.
    pet_pid = new_project(headers, name="Petstore")
    assert upload_spec(headers, pet_pid, "petstore_v3.json").status_code == 201
    pet = client.get(f"/api/projects/{pet_pid}/dependency-graph", headers=headers)
    assert pet.status_code == 200, pet.text
    assert len(pet.json()["nodes"]) == 19
    assert len(pet.json()["edges"]) > 0
    # A dependency of the Petstore spec is not visible through the demo project.
    pet_edge_id = pet.json()["edges"][0]["id"]
    assert client.get(
        f"/api/projects/{pid}/dependencies/{pet_edge_id}", headers=headers
    ).status_code == 404
