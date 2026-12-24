"""ATC-31 [FR6.7, FR6.4]: session start decision table (CON-8, SEC-9).

Each row checks the pure ``can_start_session`` decision and the
``POST /api/projects/{id}/sessions`` endpoint. A session is stored only when every rule holds;
the confirmation is stored with the caller and the time.
"""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import clock
from app.models.test_session import TestSession
from app.models.user import User
from app.services.executor.service import SessionNotRunnableError, run_session_cases
from app.services.session_service import can_start_session
from tests.conftest import DEMO_API_DIR

BASE_URL = "http://127.0.0.1:8001"
VALID_SCOPE = {"operation_keys": ["POST /orders"]}


def _body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "scope": VALID_SCOPE,
        "categories": ["positive", "boundary"],
        "strategies": {"schema_rules": True},
        "authorization_confirmed": True,
    }
    body.update(overrides)
    return body


# (id, pure flags or None, upload spec, set base URL, body overrides, status, reasons)
ROWS = [
    ("all_conditions_true", (True, True, True, True, True), True, True, {}, 201, ()),
    ("authorization_not_confirmed", (False, True, True, True, True), True, True,
     {"authorization_confirmed": False}, 422, ("authorization_not_confirmed",)),
    ("no_valid_specification", (True, False, True, True, True), False, True,
     {}, 422, ("no_valid_specification",)),
    ("base_url_missing", (True, True, False, True, True), True, False,
     {}, 422, ("base_url_missing",)),
    ("empty_scope", (True, True, True, False, True), True, True,
     {"scope": {"operation_keys": []}}, 422, ("empty_or_unknown_scope",)),
    ("unknown_operation_key", (True, True, True, False, True), True, True,
     {"scope": {"operation_keys": ["POST /orders", "GET /nope"]}}, 422,
     ("empty_or_unknown_scope",)),
    ("unknown_sequence_id", (True, True, True, False, True), True, True,
     {"scope": {"sequence_id": "op:GET /nope"}}, 422, ("empty_or_unknown_scope",)),
    ("schema_rules_disabled", (True, True, True, True, False), True, True,
     {"strategies": {"schema_rules": False}}, 422, ("no_generation_strategy",)),
    ("both_strategies_disabled", (True, True, True, True, False), True, True,
     {"strategies": {"schema_rules": False, "llm": False}}, 422, ("no_generation_strategy",)),
    ("no_confirmation_and_no_spec", (False, False, True, True, True), False, True,
     {"authorization_confirmed": False}, 422,
     ("authorization_not_confirmed", "no_valid_specification")),
    # Schema rules (Pydantic 422, endpoint only): mutation is not built (llm: see ATC-38).
    ("mutation_strategy_rejected", None, True, True,
     {"strategies": {"schema_rules": True, "mutation": True}}, 422, None),
    ("both_scope_kinds_rejected", None, True, True,
     {"scope": {"operation_keys": ["POST /orders"], "sequence_id": "crud:order"}}, 422, None),
    ("empty_categories_rejected", None, True, True, {"categories": []}, 422, None),
]


@pytest.mark.fr("FR6.7", "FR6.4")
@pytest.mark.parametrize(
    ("flags", "with_spec", "with_base_url", "overrides", "expected_status", "reasons"),
    [pytest.param(*row[1:], id=row[0]) for row in ROWS],
)
def test_ATC_31_session_start_decision_table(
    client: TestClient, db: Session, auth_headers, new_project, upload_spec,
    flags: tuple[bool, ...] | None, with_spec: bool, with_base_url: bool,
    overrides: dict[str, Any], expected_status: int, reasons: tuple[str, ...] | None,
) -> None:
    # Pure decision function.
    if flags is not None:
        allowed, got = can_start_session(*flags)
        assert allowed is (expected_status == 201)
        assert got == reasons

    # Endpoint.
    headers = auth_headers()
    project_id = new_project(headers)
    if with_spec:
        spec = (DEMO_API_DIR / "openapi.yaml").read_bytes()
        assert upload_spec(headers, project_id, "openapi.yaml", spec).status_code == 201
    if with_base_url:
        assert client.put(f"/api/projects/{project_id}/environment",
                          json={"environment_name": "demo", "base_url": BASE_URL},
                          headers=headers).status_code == 200

    response = client.post(f"/api/projects/{project_id}/sessions",
                           json=_body(**overrides), headers=headers)

    assert response.status_code == expected_status, response.text
    if expected_status == 201:
        data = response.json()
        assert data["status"] == "ready"
        row = db.get(TestSession, data["session_id"])
        caller = db.query(User).filter(User.email == "alice@example.com").one()
        assert row.authorization_confirmed is True
        assert row.authorization_confirmed_by == caller.id  # SEC-9: who
        assert abs(clock.utcnow() - row.authorization_confirmed_at) < timedelta(seconds=5)
        assert row.scope == VALID_SCOPE
        assert row.categories == ["positive", "boundary"]
        assert row.strategies == ["schema_rules"]
        assert row.test_cases == []  # cases are generated at run time

        # CON-8 defence in depth: without the stored confirmation nothing can execute,
        # neither through the run endpoint nor through a direct executor call.
        row.authorization_confirmed_at = None
        db.commit()
        run = client.post(f"/api/sessions/{row.id}/run", headers=headers)
        assert run.status_code == 409
        assert run.json()["detail"]["reasons"] == ["authorization_not_confirmed"]
        with pytest.raises(SessionNotRunnableError):
            run_session_cases(db, row.id)
        db.refresh(row)
        assert row.status == "ready" and row.started_at is None
    else:
        detail = response.json()["detail"]
        if reasons is not None:  # business rule: every failed reason is reported
            assert detail["reasons"] == list(reasons)
        else:  # schema rule: standard validation error list
            assert isinstance(detail, list) and detail
        assert db.query(TestSession).count() == 0  # nothing stored without all rules
