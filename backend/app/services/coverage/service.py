"""Coverage service: load a project's executions and compute coverage (FR10.1, FR10.2, FR10.4).

Every ``execution_results`` row is a request that was actually sent (prerequisite-failed
steps are never stored). The planned request of a row is ``TestCase.request`` for a single
case and ``TestCase.steps[step_index].request`` for a multi-step case. Values bound from the
resource pool replace valid planned values with valid captured values, so the partitions
are the same.
"""

from collections.abc import Iterable
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models.enums import SessionStatus
from app.models.project import Project
from app.models.specification import Operation, Specification
from app.models.test_session import ExecutionResult, TestCase, TestSession
from app.services.coverage.calculator import auth_header_names, compute_coverage, execution_record
from app.services.coverage.models import ExecutionRecord
from app.services.generator.models import RequestSpec
from app.services.parser.normalizer import NormalizedSpec
from app.services.parser.service import NoValidSpecificationError, get_active_specification


class CoverageSessionNotFoundError(Exception):
    """Unknown session, or a session of another project or of an inactive spec."""


def _planned_request(case: TestCase, step_index: int) -> RequestSpec:
    if case.steps and 0 <= step_index < len(case.steps):
        return RequestSpec.model_validate(case.steps[step_index].get("request") or {})
    return RequestSpec.model_validate(case.request or {})


def get_coverage(db: Session, project: Project, session_id: int | None = None) -> dict[str, Any]:
    """Coverage of one session, or of all the project's sessions on the active spec.

    Raises:
        NoValidSpecificationError: the project has no active, valid specification (409).
        CoverageSessionNotFoundError: ``session_id`` is not a session of this project on
            the active specification (404).
    """
    spec = get_active_specification(db, project)
    if spec is None or spec.normalized is None:
        raise NoValidSpecificationError(project.id)
    query = select(TestSession.id).where(
        TestSession.project_id == project.id, TestSession.specification_id == spec.id,
    )
    if session_id is not None:
        query = query.where(TestSession.id == session_id)
    session_ids = list(db.scalars(query.order_by(TestSession.id)))
    if session_id is not None and not session_ids:
        raise CoverageSessionNotFoundError(session_id)

    normalized = NormalizedSpec.model_validate(spec.normalized)
    operations = {op.key: op for op in normalized.operations}
    auth_headers = auth_header_names(normalized.security_schemes)
    op_keys = dict(db.execute(
        select(Operation.id, Operation.operation_key).where(Operation.specification_id == spec.id)
    ).all())

    records: list[ExecutionRecord] = []
    if session_ids:
        rows = db.execute(
            select(ExecutionResult, TestCase)
            .join(TestCase, TestCase.id == ExecutionResult.test_case_id)
            .where(ExecutionResult.session_id.in_(session_ids))
            .order_by(ExecutionResult.id)
        ).all()
        for result, case in rows:
            op = operations.get(op_keys.get(result.operation_id, ""))
            if op is None:
                continue
            records.append(execution_record(
                op, _planned_request(case, result.step_index), result.status_code, auth_headers,
            ))

    report = compute_coverage(normalized.operations, records, auth_headers)
    return {**report.model_dump(), "specification_id": spec.id, "session_ids": session_ids}


def _active_spec_sessions(project_ids: Iterable[int]):
    """``TestSession`` joined to its project's active, valid specification."""
    return (
        select(TestSession.project_id)
        .join(Specification, and_(
            Specification.id == TestSession.specification_id,
            Specification.is_active.is_(True), Specification.is_valid.is_(True),
        ))
        .where(TestSession.project_id.in_(list(project_ids)))
    )


def exercised_operation_counts(db: Session, project_ids: Iterable[int]) -> dict[int, int]:
    """Operation-coverage numerator per project over its sessions on the active spec (FR3.1).

    Same rule as the calculator: an operation counts once it has a stored execution with a
    response (``status_code`` not NULL).
    """
    ids = list(project_ids)
    if not ids:
        return {}
    query = (
        _active_spec_sessions(ids)
        .add_columns(func.count(func.distinct(ExecutionResult.operation_id)))
        .join(ExecutionResult, ExecutionResult.session_id == TestSession.id)
        .where(ExecutionResult.status_code.is_not(None))
        .group_by(TestSession.project_id)
    )
    return {pid: int(count) for pid, count in db.execute(query).all()}


def completed_on_active_spec(db: Session, project_ids: Iterable[int]) -> set[int]:
    """Projects with at least one completed session on the active spec (status ``tested``)."""
    ids = list(project_ids)
    if not ids:
        return set()
    query = _active_spec_sessions(ids).where(TestSession.status == SessionStatus.COMPLETED)
    return set(db.scalars(query.distinct()))
