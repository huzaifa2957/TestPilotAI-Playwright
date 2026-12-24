"""ATC-01 [INFRA]: health endpoint."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.mark.fr("INFRA")
def test_ATC_01_health_endpoint_returns_ok() -> None:
    client = TestClient(create_app())
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0"}
