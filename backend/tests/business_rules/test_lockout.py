"""ATC-07 [FR1.2]: lockout decision table (SEC-8: 5 failures -> locked 15 min)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.auth.lockout import SignInOutcome, evaluate_sign_in
from tests.conftest import VALID_PASSWORD

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
LOCKED = SignInOutcome.LOCKED
INVALID = SignInOutcome.INVALID_CREDENTIALS
SUCCESS = SignInOutcome.SUCCESS

CASES = [
    # id, failed, locked_until, password_ok, expected outcome, new failed, new locked_until
    ("first_failure", 0, None, False, INVALID, 1, None),
    ("fourth_failure", 3, None, False, INVALID, 4, None),
    ("fifth_failure_locks", 4, None, False, LOCKED, 5, NOW + timedelta(minutes=15)),
    (
        "locked_correct_pw_still_locked",
        5, NOW + timedelta(minutes=5), True,
        LOCKED, 5, NOW + timedelta(minutes=5),
    ),
    ("lock_expired_correct_pw", 5, NOW - timedelta(seconds=1), True, SUCCESS, 0, None),
    ("success_resets_counter", 4, None, True, SUCCESS, 0, None),
    ("api_five_wrong_logins_lock", None, None, None, None, None, None),
]


@pytest.mark.fr("FR1.2")
@pytest.mark.parametrize(
    ("failed", "locked_until", "password_ok", "outcome", "new_failed", "new_locked_until"),
    [pytest.param(*row, id=row_id) for row_id, *row in CASES],
)
def test_ATC_07_lockout_decision_table(
    request: pytest.FixtureRequest,
    failed: int | None,
    locked_until: datetime | None,
    password_ok: bool | None,
    outcome: SignInOutcome | None,
    new_failed: int | None,
    new_locked_until: datetime | None,
) -> None:
    if request.node.callspec.id.startswith("api"):
        client = request.getfixturevalue("client")
        request.getfixturevalue("register_user")(email="eve@example.com")
        creds = {"email": "eve@example.com", "password": "wrong1234"}

        for _ in range(4):
            assert client.post("/api/auth/login", json=creds).status_code == 401
        fifth = client.post("/api/auth/login", json=creds)
        assert fifth.status_code == 423
        body = fifth.json()
        assert body["detail"] == "Account locked"
        assert datetime.fromisoformat(body["locked_until"]) > datetime.now(UTC)

        # While locked even the correct password is refused.
        correct = client.post(
            "/api/auth/login", json={"email": "eve@example.com", "password": VALID_PASSWORD}
        )
        assert correct.status_code == 423
        return

    decision = evaluate_sign_in(failed, locked_until, NOW, password_ok)
    assert decision.outcome is outcome
    assert decision.failed_count == new_failed
    assert decision.locked_until == new_locked_until
