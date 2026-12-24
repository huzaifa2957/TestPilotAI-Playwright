"""ATC-26 [FR6.3, FR5.3]: multi-step cases follow the ODG call sequences.

The case for GET /orders/{orderId} runs login -> POST /books -> POST /orders ->
GET /orders/{orderId}, binding bookId from ``pool:book.id`` and orderId from
``pool:order.id``; every step expects its documented 2xx. Selecting only "positive" yields
no other category. Generated cases are persisted for a session via ``save_test_cases``.
"""

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import TestCategory
from app.models.project import Project
from app.models.specification import Operation, Specification
from app.models.test_session import TestCase, TestSession
from app.services.generator.persistence import save_test_cases
from app.services.generator.service import generate
from app.services.parser.pipeline import parse_specification
from tests.conftest import DEMO_API_DIR

DEMO_SPEC: Path = DEMO_API_DIR / "openapi.yaml"
LOGIN = "POST /auth/login"
TARGET = "GET /orders/{orderId}"


@pytest.mark.fr("FR6.3", "FR5.3")
def test_ATC_26_multi_step_cases_follow_sequences(
    db: Session, auth_headers, new_project, upload_spec
) -> None:
    result = parse_specification(DEMO_SPEC.name, DEMO_SPEC.read_bytes())
    assert result.normalized is not None
    spec = result.normalized

    multi = generate(spec, categories=["multi_step"], seed=0)
    assert multi and all(c.category is TestCategory.MULTI_STEP for c in multi)
    assert all(c.steps and len(c.steps) > 1 for c in multi), "no single-step workflows"
    case = next(c for c in multi if c.rule == f"sequence:op:{TARGET}")
    assert case.operation_key == TARGET
    assert [s.operation for s in case.steps] == [LOGIN, "POST /books", "POST /orders", TARGET]

    sources = {s.operation: {(b.consumer_field, b.source) for b in s.bindings} for s in case.steps}
    assert ("bookId", "pool:book.id") in sources["POST /orders"]
    assert ("orderId", "pool:order.id") in sources[TARGET]
    for step in case.steps[1:]:  # every protected step uses the login token
        assert any(src == "pool:auth.access_token" for _, src in sources[step.operation])
    expected = {s.operation: s.expected.status_codes for s in case.steps}
    assert expected == {LOGIN: [200], "POST /books": [201], "POST /orders": [201], TARGET: [200]}
    assert all(s.expected.check_schema for s in case.steps)  # BUG-04 is caught on the last step
    assert case.steps[0].request.body == {"username": "alice", "password": "alice-pass-1"}
    assert case.request == case.steps[-1].request and case.expected == case.steps[-1].expected
    assert generate(spec, categories=["multi_step"], seed=0) == multi  # deterministic

    # Scope: a multi-step case is generated only for targets in scope.
    scoped = generate(spec, operations_scope=[TARGET], categories=["multi_step"])
    assert [c.rule for c in scoped] == [f"sequence:op:{TARGET}"]

    # Category selection (FR6.3): only positive cases.
    positives = generate(spec, categories=["positive"])
    assert {c.category for c in positives} == {TestCategory.POSITIVE}
    assert len(positives) == len(spec.operations)

    # Persistence helper (used by Prompt 11).
    headers = auth_headers()
    pid = new_project(headers)
    assert upload_spec(headers, pid, DEMO_SPEC.name, content=DEMO_SPEC.read_bytes()).status_code \
        == 201
    project = db.get(Project, pid)
    assert project is not None
    spec_row = db.scalars(
        select(Specification).where(Specification.project_id == pid, Specification.is_active)
    ).one()
    session = TestSession(project_id=pid, specification_id=spec_row.id, created_by=project.owner_id)
    db.add(session)
    db.commit()
    rows = save_test_cases(db, session.id, [*positives, case])
    assert len(rows) == len(positives) + 1
    stored = db.scalars(select(TestCase).where(TestCase.session_id == session.id)).all()
    assert len(stored) == len(rows)
    target_op = db.scalars(select(Operation).where(
        Operation.specification_id == spec_row.id, Operation.operation_key == TARGET,
    )).one()
    stored_multi = next(r for r in stored if r.category is TestCategory.MULTI_STEP)
    assert stored_multi.operation_id == target_op.id
    assert [s["operation"] for s in stored_multi.steps] == [s.operation for s in case.steps]
    assert all(r.strategy == "schema_rules" for r in stored)
    with pytest.raises(ValueError):
        save_test_cases(db, 999999, positives)
