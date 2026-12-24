"""Execution service: run a session's test cases and read the results (FR7.1-FR7.4, FR17.5).

:func:`run_session_cases` is the DB orchestration around :class:`Executor`. The read
functions back the result endpoints (owner-only, SEC-2). Sessions are created elsewhere
by ``services.session_service`` (Prompt 11).
"""

from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock, masking
from app.core.config import get_settings
from app.models.dataset import DatasetRecord
from app.models.enums import SessionStatus, TestCategory, Verdict
from app.models.project import Project
from app.models.specification import Operation, Specification
from app.models.test_session import ExecutionResult, TestCase, TestSession
from app.models.user import User
from app.services.auth_material import build_auth_material
from app.services.executor.dataset import label_for
from app.services.executor.runner import Executor
from app.services.executor.verdict import expected_label
from app.services.generator.models import ExpectedSpec, RequestSpec, TestCaseSpec, TestStep
from app.services.odg.service import session_dag
from app.services.parser.normalizer import NormalizedSpec


class SessionNotFoundError(Exception):
    """Unknown test session, or a session of another user's project (SEC-2)."""


class ResultNotFoundError(Exception):
    """Unknown execution result, or one of another session."""


class SessionNotRunnableError(Exception):
    """The session cannot run (e.g. no base URL or no valid specification)."""


# --- Running --------------------------------------------------------------------------------


def _case_spec(row: TestCase, op_key: str) -> TestCaseSpec:
    return TestCaseSpec(
        operation_key=op_key,
        category=row.category,
        rule=row.rule or "",
        name=row.name,
        request=RequestSpec.model_validate(row.request or {}),
        steps=[TestStep.model_validate(s) for s in row.steps] if row.steps else None,
        expected=ExpectedSpec.model_validate(row.expected or {}),
        partitions=list(row.partitions or []),
        strategy=row.strategy,
    )


def run_session_cases(
    db: Session, session_id: int, *, client: httpx.Client | None = None,
    timeout: float | None = None, notices: list[tuple[str, str]] | None = None,
    max_concurrency: int | None = None,
) -> TestSession:
    """Execute every test case of the session and store the outcome (FR7.5, FR17.5).

    Cases run in ordered parallel batches with at most ``max_concurrency`` parallel requests
    (default ``EXECUTOR_MAX_CONCURRENCY`` = 4, FR7.5); all DB rows are then written in this
    (main) thread in case-id order, so no worker ever touches the DB session.

    Stores, per sent request, an ``execution_results`` row with masked evidence and a
    ``dataset_records`` row when a response was received. Stores the test-level verdict on
    ``test_cases``, plus the timestamped log and the masked pool snapshot on the session.
    Status goes ``running`` -> ``completed`` (``failed`` on an unexpected error).
    ``notices`` are ``(level, message)`` entries from generation (e.g. the FR17.4 LLM
    fallback); they are written to the log right after "run started".

    Raises:
        SessionNotFoundError: unknown session.
        SessionNotRunnableError: no stored authorization confirmation (CON-8, SEC-9), no base
            URL or no valid specification.
    """
    session = db.get(TestSession, session_id)
    if session is None:
        raise SessionNotFoundError(session_id)
    # CON-8 defence in depth: no execution path without a stored confirmation (user + time).
    if not (session.authorization_confirmed and session.authorization_confirmed_by is not None
            and session.authorization_confirmed_at is not None):
        raise SessionNotRunnableError("The session has no stored authorization confirmation")
    project: Project = session.project
    spec = db.get(Specification, session.specification_id)
    if spec is None or not spec.is_valid or spec.normalized is None:
        raise SessionNotRunnableError("The session's specification is not valid")
    if not project.base_url:
        raise SessionNotRunnableError("The project has no base URL")

    normalized = NormalizedSpec.model_validate(spec.normalized)
    operations = {op.key: op for op in normalized.operations}
    op_rows = {
        op_id: key for op_id, key in db.execute(
            select(Operation.id, Operation.operation_key)
            .where(Operation.specification_id == spec.id)
        ).all()
    }
    key_to_id = {key: op_id for op_id, key in op_rows.items()}
    cases = list(db.scalars(
        select(TestCase).where(TestCase.session_id == session.id).order_by(TestCase.id)
    ))

    executor = Executor(
        project.base_url, build_auth_material(project), timeout=timeout, client=client,
        operations=operations, graph=session_dag(db, spec),
    )
    session.status = SessionStatus.RUNNING
    session.started_at = clock.utcnow()
    session.finished_at = None
    db.commit()
    executor.info(f"run started: {len(cases)} test cases against {project.base_url}")
    for level, message in notices or []:
        (executor.warning if level == "WARNING" else executor.info)(message)
    workers = (max_concurrency if max_concurrency is not None
               else get_settings().EXECUTOR_MAX_CONCURRENCY)
    try:
        outcomes = executor.run_cases(
            [_case_spec(row, op_rows[row.operation_id]) for row in cases], workers,
        )
        for row, outcome in zip(cases, outcomes, strict=True):
            for step in outcome.steps:
                result = ExecutionResult(
                    session_id=session.id, test_case_id=row.id,
                    operation_id=key_to_id[step.operation_key], step_index=step.step_index,
                    request=step.request, response=step.response, assertions=step.assertions,
                    verdict=step.verdict, verdict_reason=step.reason,
                    status_code=step.status_code, latency_ms=step.latency_ms,
                    executed_at=step.executed_at,
                )
                db.add(result)
                label = label_for(step.status_code)
                if step.status_code is not None and label is None:
                    executor.warning(
                        f"{step.operation_key}: status {step.status_code} has no dataset label"
                    )
                if label is not None:
                    db.flush()
                    db.add(DatasetRecord(
                        session_id=session.id, execution_result_id=result.id,
                        operation_key=step.operation_key,
                        features=_masked_features(executor, step.features),
                        label=label, status_code=step.status_code,
                    ))
            row.verdict = outcome.verdict
            row.verdict_reason = outcome.reason
            db.flush()
        session.status = SessionStatus.COMPLETED
        executor.info("run completed")
    except Exception as exc:
        session.status = SessionStatus.FAILED
        executor.warning(f"run failed: {type(exc).__name__}: {exc}")
        raise
    finally:
        session.finished_at = clock.utcnow()
        session.execution_log = list(executor.log)
        session.resource_pool = {"entries": executor.pool_snapshot()}
        executor.close()
        db.commit()
    return session


def _masked_features(executor: Executor, value: Any) -> Any:
    """Dataset features after ``mask_mapping`` and secret redaction (FR17.5, CON-9)."""
    return masking.redact_secrets(masking.mask_mapping(value), executor.secrets)


# --- Reading --------------------------------------------------------------------------------


def get_owned_session(db: Session, user: User, session_id: int) -> TestSession:
    """The session if its project belongs to ``user``; otherwise :class:`SessionNotFoundError`."""
    session = db.scalar(
        select(TestSession).join(Project, Project.id == TestSession.project_id)
        .where(TestSession.id == session_id, Project.owner_id == user.id)
    )
    if session is None:
        raise SessionNotFoundError(session_id)
    return session


def _executed_cases(db: Session, session: TestSession) -> list[TestCase]:
    return list(db.scalars(
        select(TestCase)
        .where(TestCase.session_id == session.id, TestCase.verdict.is_not(None))
        .order_by(TestCase.id)
    ))


def get_summary(db: Session, session: TestSession) -> dict[str, Any]:
    """Total, passed, failed, no-response tests, run duration (FR7.1) and warnings (FR17.4)."""
    cases = _executed_cases(db, session)
    duration = None
    if session.started_at and session.finished_at:
        duration = round((session.finished_at - session.started_at).total_seconds() * 1000, 1)
    return {
        "total": len(cases),
        "passed": sum(c.verdict is Verdict.PASS for c in cases),
        "failed": sum(c.verdict is Verdict.FAIL for c in cases),
        "no_response": sum(c.verdict is Verdict.NO_RESPONSE for c in cases),
        "duration_ms": duration,
        "warnings": [str(w) for w in (session.warnings or [])],
    }


def _operation_keys(db: Session, session: TestSession) -> dict[int, str]:
    return dict(db.execute(
        select(Operation.id, Operation.operation_key)
        .where(Operation.specification_id == session.specification_id)
    ).all())


def list_results(
    db: Session, session: TestSession, verdict: Verdict | None = None,
    category: TestCategory | None = None,
) -> list[dict[str, Any]]:
    """One row per executed test with its step rows (FR7.2), optionally filtered."""
    keys = _operation_keys(db, session)
    results = list(db.scalars(
        select(ExecutionResult).where(ExecutionResult.session_id == session.id)
        .order_by(ExecutionResult.test_case_id, ExecutionResult.step_index)
    ))
    by_case: dict[int, list[ExecutionResult]] = {}
    for r in results:
        by_case.setdefault(r.test_case_id, []).append(r)
    rows: list[dict[str, Any]] = []
    for case in _executed_cases(db, session):
        if verdict is not None and case.verdict is not verdict:
            continue
        if category is not None and case.category is not category:
            continue
        steps = by_case.get(case.id, [])
        last = steps[-1] if steps else None
        latencies = [s.latency_ms for s in steps if s.latency_ms is not None]
        rows.append({
            "result_id": last.id if last else None,
            "test_case_id": case.id,
            "test_name": case.name,
            "operation": keys.get(case.operation_id, ""),
            "category": case.category,
            "expected": expected_label(ExpectedSpec.model_validate(case.expected or {})),
            "actual_status": last.status_code if last else None,
            "verdict": case.verdict,
            "verdict_reason": case.verdict_reason,
            "latency_ms": round(sum(latencies), 3) if latencies else None,
            "steps": [
                {
                    "result_id": s.id, "step_index": s.step_index,
                    "operation": keys.get(s.operation_id, ""), "actual_status": s.status_code,
                    "verdict": s.verdict, "verdict_reason": s.verdict_reason,
                    "latency_ms": s.latency_ms,
                }
                for s in steps
            ] if case.steps else [],
        })
    return rows


def get_result(db: Session, session: TestSession, result_id: int) -> dict[str, Any]:
    """Full masked request, response and assertion rows of one result (FR7.3)."""
    result = db.get(ExecutionResult, result_id)
    if result is None or result.session_id != session.id:
        raise ResultNotFoundError(result_id)
    case = result.test_case
    return {
        "result_id": result.id,
        "test_case_id": case.id,
        "test_name": case.name,
        "operation": _operation_keys(db, session).get(result.operation_id, ""),
        "step_index": result.step_index,
        "verdict": result.verdict,
        "verdict_reason": result.verdict_reason,
        "status_code": result.status_code,
        "latency_ms": result.latency_ms,
        "executed_at": result.executed_at,
        "request": result.request,
        "response": result.response,
        "assertions": result.assertions,
    }


def get_log(session: TestSession) -> list[dict[str, Any]]:
    """Timestamped execution log entries (FR7.4)."""
    return list(session.execution_log or [])
