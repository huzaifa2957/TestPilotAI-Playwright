"""Operation Dependency Graph and call-sequence endpoints (FR5.1-FR5.3, FR17.2). Routing only.

Routes live under /api/projects/{project_id}; another user's project is a 404 (SEC-2).
"""

from fastapi import APIRouter, HTTPException, status

from app.api.deps import DbSession, OwnedProject
from app.schemas.auth import ErrorOut
from app.schemas.odg import DependencyDetailOut, DependencyGraphOut, SequencesOut
from app.services.odg import service as odg_service

router = APIRouter(prefix="/api/projects/{project_id}", tags=["dependency-graph"])

RESPONSES = {404: {"model": ErrorOut}, 409: {"model": ErrorOut}}


def _no_spec() -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, "No valid specification")


@router.get("/dependency-graph", response_model=DependencyGraphOut, responses=RESPONSES)
def get_dependency_graph(project: OwnedProject, db: DbSession) -> dict:
    """Nodes, edges and unresolved parameters of the active spec's ODG (FR5.1, FR17.2)."""
    try:
        return odg_service.get_dependency_graph(db, project)
    except odg_service.NoValidSpecificationError:
        raise _no_spec() from None


@router.get(
    "/dependencies/{dependency_id}", response_model=DependencyDetailOut, responses=RESPONSES
)
def get_dependency(dependency_id: int, project: OwnedProject, db: DbSession) -> dict:
    """Producer field, consumer field, confidence and reason of one dependency (FR5.2)."""
    try:
        return odg_service.get_dependency(db, project, dependency_id)
    except odg_service.NoValidSpecificationError:
        raise _no_spec() from None
    except odg_service.DependencyNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dependency not found") from None


@router.get("/sequences", response_model=SequencesOut, responses=RESPONSES)
def get_sequences(project: OwnedProject, db: DbSession) -> dict:
    """Topologically ordered call sequences (auth first) and broken cycle edges (FR5.3, FR17.2)."""
    try:
        return odg_service.get_sequences(db, project)
    except odg_service.NoValidSpecificationError:
        raise _no_spec() from None
