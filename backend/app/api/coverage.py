"""Black-box coverage endpoint (FR10.1, FR10.2, FR10.4). Routing only.

Owner-only: another user's project is a 404 (SEC-2).
"""

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import DbSession, OwnedProject
from app.schemas.auth import ErrorOut
from app.schemas.coverage import CoverageOut
from app.services.coverage import service as coverage_service

router = APIRouter(prefix="/api/projects/{project_id}", tags=["coverage"])


@router.get(
    "/coverage", response_model=CoverageOut,
    responses={404: {"model": ErrorOut}, 409: {"model": ErrorOut}},
)
def get_coverage(
    project: OwnedProject, db: DbSession, session_id: int | None = Query(default=None),
) -> dict:
    """Operation, path, parameter, partition and status-code coverage (covered/total/percent)."""
    try:
        return coverage_service.get_coverage(db, project, session_id)
    except coverage_service.NoValidSpecificationError:
        raise HTTPException(status.HTTP_409_CONFLICT, "No valid specification") from None
    except coverage_service.CoverageSessionNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Test session not found") from None
