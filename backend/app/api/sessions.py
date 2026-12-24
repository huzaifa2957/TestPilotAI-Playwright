"""Test-session endpoints (FR6.1, FR6.3, FR6.4, FR6.7, FR5.4). Routing only.

Owner-only: another user's project or session is a 404 (SEC-2). Execution is synchronous
(DECISIONS.md, Prompt 11).
"""

from fastapi import APIRouter, HTTPException, status

from app.api.deps import DbSession, OwnedProject, OwnedTestSession
from app.auth.dependencies import CurrentUser
from app.schemas.auth import ErrorOut
from app.schemas.sessions import (
    ResourcePoolOut,
    SessionCreate,
    SessionCreatedOut,
    SessionDetailOut,
    SessionErrorOut,
    SessionListItemOut,
    SessionRunOut,
)
from app.services import session_service

router = APIRouter(tags=["sessions"])

NOT_FOUND = {404: {"model": ErrorOut}}


@router.post(
    "/api/projects/{project_id}/sessions",
    response_model=SessionCreatedOut,
    status_code=status.HTTP_201_CREATED,
    responses={**NOT_FOUND, 422: {"model": SessionErrorOut}},
)
def create_session(
    body: SessionCreate, project: OwnedProject, user: CurrentUser, db: DbSession,
) -> dict:
    """Create a ready session; requires the authorization confirmation (FR6.7, CON-8)."""
    try:
        session = session_service.create_session(db, user, project, body)
    except session_service.SessionRuleError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": "Session cannot start", "reasons": list(exc.reasons)},
        ) from None
    return {
        "session_id": session.id,
        "status": session.status,
        "authorization_confirmed_at": session.authorization_confirmed_at,
    }


@router.get(
    "/api/projects/{project_id}/sessions",
    response_model=list[SessionListItemOut],
    responses=NOT_FOUND,
)
def list_sessions(project: OwnedProject, db: DbSession) -> list[dict]:
    """The project's sessions with status and totals."""
    return session_service.list_sessions(db, project)


@router.get("/api/sessions/{session_id}", response_model=SessionDetailOut, responses=NOT_FOUND)
def get_session(session: OwnedTestSession, db: DbSession) -> dict:
    """Scope, categories, strategies and the confirmation user and time (FR6.x, SEC-9)."""
    return session_service.session_detail(db, session)


@router.post(
    "/api/sessions/{session_id}/run",
    response_model=SessionRunOut,
    responses={**NOT_FOUND, 409: {"model": SessionErrorOut}},
)
def run_session(session: OwnedTestSession, db: DbSession) -> dict:
    """Generate and execute the session's tests synchronously; returns the FR7.1 summary."""
    try:
        return session_service.run_session(db, session)
    except session_service.SessionStateError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {"message": exc.message, "reasons": list(exc.reasons)},
        ) from None


@router.get(
    "/api/sessions/{session_id}/resource-pool",
    response_model=ResourcePoolOut,
    responses=NOT_FOUND,
)
def get_resource_pool(session: OwnedTestSession) -> dict:
    """Masked resource-pool snapshot of the last run (FR5.4, SEC-5)."""
    return session_service.resource_pool(session)
