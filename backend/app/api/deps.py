"""Shared API dependencies (routing glue only, no business logic)."""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.db.session import get_db
from app.models.project import Project
from app.models.test_session import TestSession
from app.services import project_service
from app.services.executor import service as execution_service

DbSession = Annotated[Session, Depends(get_db)]


def _owned_project(project_id: int, user: CurrentUser, db: DbSession) -> Project:
    try:
        return project_service.get_owned_project(db, user, project_id)
    except project_service.ProjectNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found") from None


#: The caller's project from the ``project_id`` path parameter; 404 otherwise (SEC-2).
OwnedProject = Annotated[Project, Depends(_owned_project)]


def _owned_session(session_id: int, user: CurrentUser, db: DbSession) -> TestSession:
    try:
        return execution_service.get_owned_session(db, user, session_id)
    except execution_service.SessionNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Test session not found") from None


#: The caller's test session from the ``session_id`` path parameter; 404 otherwise (SEC-2).
OwnedTestSession = Annotated[TestSession, Depends(_owned_session)]
