"""ATC-11 [FR4.3]: base URL validation decision table (absolute http/https with a host)."""

import pytest
from fastapi.testclient import TestClient


@pytest.mark.fr("FR4.3")
@pytest.mark.parametrize(
    ("base_url", "expected_status", "stored"),
    [
        pytest.param("https://api.example.com", 200, "https://api.example.com", id="https_ok"),
        pytest.param("http://localhost:8001", 200, "http://localhost:8001", id="localhost_port_ok"),
        pytest.param(
            "http://127.0.0.1:8001/v1/", 200, "http://127.0.0.1:8001/v1", id="trailing_slash_strip"
        ),
        pytest.param("ftp://x.com", 422, None, id="ftp_scheme_rejected"),
        pytest.param("api.example.com", 422, None, id="no_scheme_rejected"),
        pytest.param("", 422, None, id="empty_rejected"),
        pytest.param("http://", 422, None, id="no_host_rejected"),
    ],
)
def test_ATC_11_base_url_validation_decision_table(
    client: TestClient,
    auth_headers,
    base_url: str,
    expected_status: int,
    stored: str | None,
) -> None:
    headers = auth_headers()
    pid = client.post("/api/projects", json={"name": "Target"}, headers=headers).json()["id"]

    response = client.put(
        f"/api/projects/{pid}/environment",
        json={"environment_name": "staging", "base_url": base_url},
        headers=headers,
    )

    assert response.status_code == expected_status
    project = client.get(f"/api/projects/{pid}", headers=headers).json()
    if expected_status == 200:
        assert response.json()["base_url"] == stored
        assert project["base_url"] == stored
        assert project["environment_name"] == "staging"
    else:
        assert project["base_url"] is None  # nothing stored on a rejected URL
        assert project["environment_name"] is None
