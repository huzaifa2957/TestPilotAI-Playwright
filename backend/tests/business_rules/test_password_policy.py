"""ATC-04 [FR2.2]: password policy decision table."""

import pytest

from app.auth.policy import (
    PASSWORD_MISMATCH,
    PASSWORD_NO_LETTER,
    PASSWORD_NO_NUMBER,
    PASSWORD_TOO_LONG,
    PASSWORD_TOO_SHORT,
    validate_password_policy,
)

API = "api"  # marker for the API-level row

CASES = [
    # id, password, confirm, expected errors
    ("valid", "abc12345", "abc12345", []),
    ("no_number", "abcdefgh", "abcdefgh", [PASSWORD_NO_NUMBER]),
    ("no_letter", "12345678", "12345678", [PASSWORD_NO_LETTER]),
    ("too_short_7_boundary", "abc1234", "abc1234", [PASSWORD_TOO_SHORT]),
    ("exactly_8_boundary", "abcd1234", "abcd1234", []),
    ("mismatch", "abc12345", "abc12346", [PASSWORD_MISMATCH]),
    ("empty", "", "", [PASSWORD_TOO_SHORT, PASSWORD_NO_LETTER, PASSWORD_NO_NUMBER]),
    ("72_bytes_boundary", "a1" * 36, "a1" * 36, []),
    ("73_bytes_too_long", "a1" * 36 + "b", "a1" * 36 + "b", [PASSWORD_TOO_LONG]),
    (
        "api_weak_password_lists_all_errors",
        "short",
        "other",
        [PASSWORD_TOO_SHORT, PASSWORD_NO_NUMBER, PASSWORD_MISMATCH],
    ),
]


@pytest.mark.fr("FR2.2")
@pytest.mark.parametrize(
    ("password", "confirm", "expected"),
    [pytest.param(p, c, e, id=i) for i, p, c, e in CASES],
)
def test_ATC_04_password_policy_decision_table(
    password: str, confirm: str, expected: list[str], request: pytest.FixtureRequest
) -> None:
    assert validate_password_policy(password, confirm) == expected

    if request.node.callspec.id.startswith(API):
        # API level: register rejects with 422 and lists every policy error.
        client = request.getfixturevalue("client")
        response = client.post(
            "/api/auth/register",
            json={
                "full_name": "Bob",
                "email": "bob@example.com",
                "password": password,
                "password_confirm": confirm,
            },
        )
        assert response.status_code == 422
        errors = response.json()["detail"]
        policy = [e for e in errors if e["type"] == "password_policy"]
        assert len(policy) == 1
        assert policy[0]["ctx"]["errors"] == expected
        # The submitted passwords are never echoed back in the 422 body.
        assert "input" not in policy[0]
        assert f'"{password}"' not in response.text and f'"{confirm}"' not in response.text
