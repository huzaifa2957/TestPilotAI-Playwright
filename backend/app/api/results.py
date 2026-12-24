"""Functional-results endpoints under /api/sessions/{session_id} (FR7.1-FR7.4). Routing only.

Owner-only: a session of another user's project is a 404 (SEC-2).
"""

from fastapi import APIRouter, HTTPException, status

from app.api.deps import DbSession, OwnedTestSession
from app.models.enums import TestCategory, Verdict
from app.schemas.auth import ErrorOut
from app.schemas.results import LogEntryOut, ResultDetailOut, ResultRowOut, SessionSummaryOut
from app.services.executor import service as execution_service

router = APIRouter(prefix="/api/sessions/{session_id}", tags=["results"])

NOT_FOUND = {404: {"model": ErrorOut}}


@router.get("/summary", response_model=SessionSummaryOut, responses=NOT_FOUND)
def get_summary(session: OwnedTestSession, db: DbSession) -> dict:
    """Total, passed, failed and no-response tests and the run duration (FR7.1)."""
    return execution_service.get_summary(db, session)


@router.get("/results", response_model=list[ResultRowOut], responses=NOT_FOUND)
def list_results(
    session: OwnedTestSession, db: DbSession,
    verdict: Verdict | None = None, category: TestCategory | None = None,
) -> list[dict]:
    """Per test: operation, expected, actual status, verdict and latency (FR7.2)."""
    return execution_service.list_results(db, session, verdict, category)


@router.get("/results/{result_id}", response_model=ResultDetailOut, responses=NOT_FOUND)
def get_result(result_id: int, session: OwnedTestSession, db: DbSession) -> dict:
    """Masked request, response and assertion comparison of one result (FR7.3)."""
    try:
        return execution_service.get_result(db, session, result_id)
    except execution_service.ResultNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Result not found") from None


@router.get("/log", response_model=list[LogEntryOut], responses=NOT_FOUND)
def get_log(session: OwnedTestSession) -> list[dict]:
    """Timestamped execution log incl. resolved prerequisites and captured values (FR7.4)."""
    return execution_service.get_log(session)
