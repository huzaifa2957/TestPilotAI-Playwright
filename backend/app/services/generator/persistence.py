"""Persist generated test cases for a test session (FR6.3, FR6.4; used by Prompt 11)."""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.specification import Operation
from app.models.test_session import TestCase, TestSession
from app.services.generator.models import TestCaseSpec


def save_test_cases(
    db: Session, session_id: int, cases: Iterable[TestCaseSpec], *, commit: bool = True
) -> list[TestCase]:
    """Store ``cases`` as ``test_cases`` rows of the session (operation ids from its spec).

    Raises ``ValueError`` for an unknown session or an operation key that is not part of the
    session's specification. With ``commit=False`` the caller owns the transaction.
    """
    session = db.get(TestSession, session_id)
    if session is None:
        raise ValueError(f"Unknown test session: {session_id}")
    op_ids: dict[str, int] = {
        key: op_id for key, op_id in db.execute(
            select(Operation.operation_key, Operation.id)
            .where(Operation.specification_id == session.specification_id)
        ).all()
    }
    rows: list[TestCase] = []
    for case in cases:
        if case.operation_key not in op_ids:
            raise ValueError(f"Operation not in the session's specification: {case.operation_key}")
        rows.append(TestCase(
            session_id=session_id,
            operation_id=op_ids[case.operation_key],
            category=case.category,
            rule=case.rule,
            name=case.name[:255],
            request=case.request.model_dump(mode="json"),
            steps=[s.model_dump(mode="json") for s in case.steps] if case.steps else None,
            expected=case.expected.model_dump(mode="json"),
            partitions=list(case.partitions),
            strategy=case.strategy,
        ))
    db.add_all(rows)
    if commit:
        db.commit()
    else:
        db.flush()
    return rows
