"""ATC-12 [FR4.4]: auth config is stored encrypted, returned masked and injected correctly."""

import base64
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.crypto import decrypt_secret
from app.core.masking import mask_headers, mask_mapping, mask_query, mask_value
from app.models.project import Project
from app.services.auth_material import build_auth_material

TOKEN = "tok-live-0123456789-abcd"
HEADER_KEY = "hdr-key-1234567890"
QUERY_KEY = "qry-key-0987654321"
USERNAME = "tester-user"
PASSWORD = "s3cret-pass-wxyz"
BASIC_B64 = base64.b64encode(f"{USERNAME}:{PASSWORD}".encode()).decode()


@pytest.mark.fr("FR4.4")
@pytest.mark.parametrize(
    ("body", "plain_secrets", "expected_masked", "expected_headers", "expected_query"),
    [
        pytest.param(
            {"auth_type": "bearer", "token": TOKEN},
            {"token": TOKEN},
            {"token": "****abcd"},
            {"Authorization": f"Bearer {TOKEN}"},
            {},
            id="bearer",
        ),
        pytest.param(
            {"auth_type": "api_key", "location": "header", "param_name": "X-API-Key",
             "value": HEADER_KEY},
            {"value": HEADER_KEY},
            {"value": "****7890"},
            {"X-API-Key": HEADER_KEY},
            {},
            id="api_key_header",
        ),
        pytest.param(
            {"auth_type": "api_key", "location": "query", "param_name": "api_key",
             "value": QUERY_KEY},
            {"value": QUERY_KEY},
            {"value": "****4321"},
            {},
            {"api_key": QUERY_KEY},
            id="api_key_query",
        ),
        pytest.param(
            {"auth_type": "basic", "username": USERNAME, "password": PASSWORD},
            {"username": USERNAME, "password": PASSWORD},
            {"username": "****user", "password": "****wxyz"},
            {"Authorization": f"Basic {BASIC_B64}"},
            {},
            id="basic",
        ),
        pytest.param(
            {"auth_type": "none"},
            {},
            {},
            {},
            {},
            id="none_after_bearer",
        ),
    ],
)
def test_ATC_12_auth_config_encrypted_and_masked(
    client: TestClient,
    db: Session,
    auth_headers,
    body: dict,
    plain_secrets: dict[str, str],
    expected_masked: dict[str, str],
    expected_headers: dict[str, str],
    expected_query: dict[str, str],
) -> None:
    headers = auth_headers()
    pid = client.post("/api/projects", json={"name": "Secure"}, headers=headers).json()["id"]
    url = f"/api/projects/{pid}/auth"
    is_none = body["auth_type"] == "none"
    if is_none:
        # Changing to "none" must delete a previously stored secret.
        first = client.put(url, json={"auth_type": "bearer", "token": TOKEN}, headers=headers)
        assert first.status_code == 200
    all_plain = list(plain_secrets.values()) + ([TOKEN] if is_none else [])

    put = client.put(url, json=body, headers=headers)
    get = client.get(url, headers=headers)

    # API: only masked values, never the decrypted secret.
    expected_out = {
        "auth_type": body["auth_type"],
        "location": body.get("location"),
        "param_name": body.get("param_name"),
        "masked": expected_masked,
    }
    for response in (put, get):
        assert response.status_code == 200
        assert response.json() == expected_out
        for plain in all_plain:
            assert plain not in response.text

    # DB: the column holds Fernet ciphertext only (or NULL for "none").
    stored = db.execute(
        text("SELECT auth_secret_encrypted FROM projects WHERE id = :id"), {"id": pid}
    ).scalar_one()
    raw_row = db.execute(text("SELECT * FROM projects WHERE id = :id"), {"id": pid}).one()
    for plain in all_plain:
        assert plain not in str(tuple(raw_row))
    if is_none:
        assert stored is None
    else:
        assert stored.startswith("gAAAA")  # Fernet token
        assert json.loads(decrypt_secret(stored)) == plain_secrets

    # build_auth_material: right header / query param for the executor (Prompt 10).
    db.expire_all()
    project = db.get(Project, pid)
    assert project is not None
    material = build_auth_material(project)
    assert material.headers == expected_headers
    assert material.query == expected_query

    # Masking: what would be logged or stored as evidence hides every secret.
    masked_headers = mask_headers(material.headers)
    masked_query = mask_query(material.query)
    assert set(masked_headers) == set(expected_headers)
    for plain in all_plain + [BASIC_B64]:
        assert plain not in str(masked_headers) and plain not in str(masked_query)
    if expected_headers:
        assert all(v.startswith("****") for v in masked_headers.values())
    # A custom API-key header name is masked through extra_names.
    assert mask_headers({"X-Custom": HEADER_KEY}, extra_names=["x-custom"]) == {
        "X-Custom": "****7890"
    }
    assert mask_headers({"Accept": "application/json"}) == {"Accept": "application/json"}

    # mask_value boundaries and nested mask_mapping (the single masking utility).
    assert mask_value("") == ""
    assert mask_value("12345678") == "****"
    assert mask_value("123456789") == "****6789"
    original = {"user": {"Password": "p@ssw0rd-long", "name": "x"},
                "items": [{"access_token": "abc"}], "count": 1}
    assert mask_mapping(original) == {
        "user": {"Password": "****long", "name": "x"},
        "items": [{"access_token": "****"}],
        "count": 1,
    }
    assert original["user"]["Password"] == "p@ssw0rd-long"  # input not mutated
