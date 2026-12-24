"""Project endpoints under /api/projects (FR3.1, FR3.2, FR4.3, FR4.4). Routing only.

Every route requires a signed-in user. A project of another user is reported as 404,
never 403, so its existence is not leaked (SEC-2).
"""

from dataclasses import asdict

from fastapi import APIRouter, HTTPException, status

from app.api.deps import DbSession, OwnedProject
from app.auth.dependencies import CurrentUser
from app.schemas.auth import ErrorOut
from app.schemas.projects import (
    AuthConfigIn,
    AuthConfigOut,
    EnvironmentUpdate,
    ProjectCreate,
    ProjectDetailOut,
    ProjectOut,
    ProjectRename,
)
from app.services import project_service

router = APIRouter(prefix="/api/projects", tags=["projects"])

NOT_FOUND = {404: {"model": ErrorOut}}


@router.get("", response_model=list[ProjectOut])
def list_projects(user: CurrentUser, db: DbSession) -> list[dict]:
    """List the caller's projects, newest first (FR3.1)."""
    return [asdict(p) for p in project_service.list_projects(db, user)]


@router.post(
    "",
    response_model=ProjectDetailOut,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorOut}},
)
def create_project(body: ProjectCreate, user: CurrentUser, db: DbSession) -> dict:
    """Create a project (FR3.2); names are unique per user, case-insensitively."""
    try:
        summary = project_service.create_project(db, user, body.name, body.description)
    except project_service.DuplicateProjectNameError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A project with this name already exists"
        ) from None
    return asdict(summary)


@router.get("/{project_id}", response_model=ProjectDetailOut, responses=NOT_FOUND)
def get_project(project: OwnedProject, db: DbSession) -> dict:
    """Open one of the caller's projects (FR3.1)."""
    return asdict(project_service.summarize_project(db, project))


@router.patch(
    "/{project_id}",
    response_model=ProjectDetailOut,
    responses={**NOT_FOUND, 409: {"model": ErrorOut}},
)
def rename_project(body: ProjectRename, project: OwnedProject, db: DbSession) -> dict:
    """Rename one of the caller's projects (FR3.2 naming rule)."""
    try:
        summary = project_service.rename_project(db, project, body.name)
    except project_service.DuplicateProjectNameError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A project with this name already exists"
        ) from None
    return asdict(summary)


@router.put("/{project_id}/environment", response_model=ProjectDetailOut, responses=NOT_FOUND)
def set_environment(body: EnvironmentUpdate, project: OwnedProject, db: DbSession) -> dict:
    """Set the environment name and base URL of the target API (FR4.3)."""
    summary = project_service.set_environment(db, project, body.environment_name, body.base_url)
    return asdict(summary)


@router.put("/{project_id}/auth", response_model=AuthConfigOut, responses=NOT_FOUND)
def set_auth(body: AuthConfigIn, project: OwnedProject, db: DbSession) -> dict:
    """Configure target-API authentication; the response holds masked values only (FR4.4)."""
    return asdict(project_service.set_auth_config(db, project, body.model_dump()))


@router.get("/{project_id}/auth", response_model=AuthConfigOut, responses=NOT_FOUND)
def get_auth(project: OwnedProject) -> dict:
    """Return the auth configuration with masked secrets only (FR4.4, CON-9)."""
    return asdict(project_service.get_masked_auth_config(project))
