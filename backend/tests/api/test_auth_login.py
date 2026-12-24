"""ATC-05 [FR1.1, FR1.2] and ATC-06 [FR1.1]: sign-in."""

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import VALID_PASSWORD


@pytest.mark.fr("FR1.1", "FR1.2")
def test_ATC_05_sign_in_returns_valid_jwt(client: TestClient, register_user) -> None:
    user_id = register_user(email="carol@example.com").json()["id"]

    # E-mail is matched case-insensitively and trimmed.
    response = client.post(
        "/api/auth/login", json={"email": " Carol@Example.COM ", "password": VALID_PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 30 * 60

    payload = jwt.decode(body["access_token"], get_settings().JWT_SECRET, algorithms=["HS256"])
    assert payload["sub"] == str(user_id)
    assert payload["exp"] - payload["iat"] == 30 * 60

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json() == {"id": user_id, "full_name": "Alice Tester", "email": "carol@example.com"}


@pytest.mark.fr("FR1.1")
@pytest.mark.parametrize(
    ("email", "password", "expected_status"),
    [
        pytest.param("not-an-email", VALID_PASSWORD, 422, id="invalid_email_format"),
        pytest.param("dave@example.com", "abc1234", 422, id="password_7_chars"),
        pytest.param("nobody@example.com", VALID_PASSWORD, 401, id="unknown_email"),
    ],
)
def test_ATC_06_sign_in_input_validation(
    client: TestClient, register_user, email: str, password: str, expected_status: int
) -> None:
    register_user(email="dave@example.com")

    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == expected_status
    assert f'"{password}"' not in response.text  # plain password never echoed back

    if expected_status == 401:
        # Unknown e-mail is indistinguishable from a wrong password.
        wrong_pw = client.post(
            "/api/auth/login", json={"email": "dave@example.com", "password": "wrong1234"}
        )
        assert wrong_pw.status_code == 401
        assert response.json() == wrong_pw.json() == {"detail": "Invalid email or password"}
