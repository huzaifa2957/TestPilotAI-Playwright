"""ATC-08 [FR1.2]: protected route requires a valid JWT."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app.auth.tokens import create_access_token
from app.core import clock


@pytest.mark.fr("FR1.2")
@pytest.mark.parametrize(
    ("case", "expected_status"),
    [
        pytest.param("no_header", 401, id="no_header"),
        pytest.param("malformed", 401, id="malformed_token"),
        pytest.param("expired", 401, id="expired_token"),
        pytest.param("other_secret", 401, id="signed_with_other_secret"),
        pytest.param("valid", 200, id="valid_token"),
    ],
)
def test_ATC_08_protected_route_requires_valid_token(
    client: TestClient,
    register_user,
    monkeypatch: pytest.MonkeyPatch,
    case: str,
    expected_status: int,
) -> None:
    user_id = register_user(email="frank@example.com").json()["id"]
    headers: dict[str, str] = {}

    if case == "malformed":
        headers["Authorization"] = "Bearer not.a.jwt"
    elif case == "expired":
        # Issue the token 31 minutes in the past -> already expired (30-min lifetime).
        past = datetime.now(UTC) - timedelta(minutes=31)
        monkeypatch.setattr(clock, "utcnow", lambda: past)
        token = create_access_token(user_id)
        monkeypatch.undo()
        headers["Authorization"] = f"Bearer {token}"
    elif case == "other_secret":
        now = datetime.now(UTC)
        forged = jwt.encode(
            {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=30)},
            "a-completely-different-secret-of-sufficient-length",
            algorithm="HS256",
        )
        headers["Authorization"] = f"Bearer {forged}"
    elif case == "valid":
        headers["Authorization"] = f"Bearer {create_access_token(user_id)}"

    response = client.get("/api/auth/me", headers=headers)
    assert response.status_code == expected_status
    if expected_status == 401:
        assert response.headers["www-authenticate"] == "Bearer"
    else:
        assert response.json()["email"] == "frank@example.com"
