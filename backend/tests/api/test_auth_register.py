"""ATC-03 [FR2.1]: registration and duplicate e-mail."""

import bcrypt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from tests.conftest import VALID_PASSWORD


@pytest.mark.fr("FR2.1")
def test_ATC_03_register_success_and_duplicate_email(
    client: TestClient, db: Session, register_user
) -> None:
    # Positive: valid registration -> 201 with public fields only.
    response = register_user(email="  Alice@Example.com ")
    assert response.status_code == 201
    body = response.json()
    assert body == {"id": body["id"], "full_name": "Alice Tester", "email": "alice@example.com"}
    assert VALID_PASSWORD not in response.text

    # Stored hashed with bcrypt, never in plain text (FR1.2).
    user = db.scalar(select(User).where(User.id == body["id"]))
    assert user is not None
    assert user.email == "alice@example.com"
    assert user.password_hash != VALID_PASSWORD
    assert user.password_hash.startswith("$2b$")
    assert bcrypt.checkpw(VALID_PASSWORD.encode(), user.password_hash.encode())
    assert user.failed_login_count == 0 and user.locked_until is None

    # Negative: same e-mail again (exact and different letter case) -> 409.
    for duplicate in ("alice@example.com", "ALICE@EXAMPLE.COM"):
        dup = register_user(email=duplicate, full_name="Someone Else")
        assert dup.status_code == 409
        assert dup.json() == {"detail": "Email already registered"}

    assert len(db.scalars(select(User)).all()) == 1
