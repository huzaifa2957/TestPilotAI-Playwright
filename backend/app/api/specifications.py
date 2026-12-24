"""Specification upload and operation explorer (FR4.1, FR4.2, FR4.5, FR17.1). Routing only.

Routes live under /api/projects/{project_id}; another user's project is a 404 (SEC-2).
"""

from fastapi import APIRouter, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse

from app.api.deps import DbSession, OwnedProject
from app.auth.dependencies import CurrentUser
from app.schemas.auth import ErrorOut
from app.schemas.specifications import (
    ExplorerOut,
    SpecHistoryOut,
    SpecUploadErrorOut,
    SpecUploadOut,
)
from app.services.parser import service as spec_service

router = APIRouter(prefix="/api/projects/{project_id}", tags=["specifications"])

NOT_FOUND = {404: {"model": ErrorOut}}


@router.post(
    "/specifications",
    response_model=SpecUploadOut,
    status_code=status.HTTP_201_CREATED,
    responses={**NOT_FOUND, 422: {"model": SpecUploadErrorOut}},
)
async def upload_specification(
    file: UploadFile, project: OwnedProject, user: CurrentUser, db: DbSession
) -> SpecUploadOut | JSONResponse:
    """Upload an OpenAPI 3.x / Swagger 2.0 file (FR4.1); 422 lists every error (FR4.2)."""
    content = await file.read()
    spec, result = spec_service.upload_specification(
        db, project, user, file.filename or "", content
    )
    if not result.is_valid:
        body = SpecUploadErrorOut(errors=[issue.to_dict() for issue in result.issues])
        return JSONResponse(status_code=422, content=body.model_dump())
    return SpecUploadOut(
        specification_id=spec.id,
        format=spec.spec_format,
        paths_count=spec.paths_count,
        operations_count=spec.operations_count,
    )


@router.get("/specifications", response_model=list[SpecHistoryOut], responses=NOT_FOUND)
def list_specifications(project: OwnedProject, db: DbSession) -> list[SpecHistoryOut]:
    """Upload history of the project, newest first (FR17.1)."""
    return [
        SpecHistoryOut.model_validate(s) for s in spec_service.list_specifications(db, project)
    ]


@router.get(
    "/explorer",
    response_model=ExplorerOut,
    response_model_by_alias=True,
    responses={**NOT_FOUND, 409: {"model": ErrorOut}},
)
def get_explorer(project: OwnedProject, db: DbSession) -> dict:
    """Operations, parameters, responses and auth schemes of the active spec (FR4.5, M08)."""
    try:
        return spec_service.get_explorer(db, project)
    except spec_service.NoValidSpecificationError:
        raise HTTPException(status.HTTP_409_CONFLICT, "No valid specification") from None
