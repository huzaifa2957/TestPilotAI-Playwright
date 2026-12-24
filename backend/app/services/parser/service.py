"""Specification service: store uploads, keep the active spec, build the explorer.

FR4.1, FR4.2, FR4.5, FR17.1. Rule (FR17.1): an invalid specification never replaces the
last valid one. Every upload is stored as a ``specifications`` row for the history.
"""

from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.models.enums import ParamLocation, SpecFormat
from app.models.project import Project
from app.models.specification import Operation, Parameter, Specification
from app.models.user import User
from app.services.parser.loader import ALLOWED_EXTENSIONS, MAX_SPEC_BYTES
from app.services.parser.normalizer import NormalizedOperation
from app.services.parser.pipeline import ParseResult, parse_specification


class NoValidSpecificationError(Exception):
    """The project has no active, valid specification (FR4.2: it cannot be explored/tested)."""


def _raw_text(filename: str, content: bytes) -> str:
    """Raw content to store: decoded text, or "" for oversized/undecodable/wrong-type files."""
    if len(content) > MAX_SPEC_BYTES or not filename.lower().endswith(ALLOWED_EXTENSIONS):
        return ""
    try:
        return content.decode("utf-8-sig").replace("\x00", "")
    except UnicodeDecodeError:
        return ""


def _parameter_rows(op: NormalizedOperation) -> list[Parameter]:
    """Operation parameters plus top-level body properties (location ``body``)."""
    rows = [
        Parameter(
            name=p.name, location=ParamLocation(p.location), required=p.required,
            schema_=p.schema_,
        )
        for p in op.parameters
        if p.location in ParamLocation._value2member_map_
    ]
    body = op.request_body_schema or {}
    properties = body.get("properties") if isinstance(body, dict) else None
    if isinstance(properties, dict):
        required = set(body.get("required") or [])
        rows.extend(
            Parameter(
                name=name, location=ParamLocation.BODY, required=name in required,
                schema_=schema if isinstance(schema, dict) else None,
            )
            for name, schema in properties.items()
        )
    return rows


def upload_specification(
    db: Session, project: Project, user: User, filename: str, content: bytes
) -> tuple[Specification, ParseResult]:
    """Parse, validate and store an uploaded specification (FR4.1, FR4.2, FR17.1).

    A row is always stored. Only a valid spec becomes active (the previous active spec is
    deactivated, its operations stay with it) and gets its dependencies inferred (FR17.2);
    an invalid one leaves everything untouched.
    """
    result = parse_specification(filename, content)
    spec = Specification(
        project_id=project.id,
        filename=(filename or "")[:255],
        spec_format=result.format,
        raw_content=_raw_text(filename or "", content),
        is_valid=result.is_valid,
        is_active=False,
        errors=[issue.to_dict() for issue in result.issues],
        uploaded_by=user.id,
    )
    normalized = result.normalized
    if normalized is not None:
        db.execute(
            update(Specification)
            .where(Specification.project_id == project.id, Specification.is_active.is_(True))
            .values(is_active=False)
        )
        spec.is_active = True
        spec.normalized = normalized.model_dump(mode="json", by_alias=True)
        spec.paths_count = normalized.paths_count
        spec.operations_count = normalized.operations_count
        for op in normalized.operations:
            spec.operations.append(
                Operation(
                    operation_key=op.key,
                    method=op.method,
                    path=op.path,
                    operation_id_text=op.operation_id,
                    summary=op.summary,
                    tags=op.tags,
                    security=op.security,
                    request_body_schema=op.request_body_schema,
                    responses={
                        code: r.model_dump(mode="json", by_alias=True)
                        for code, r in op.responses.items()
                    },
                    parameters=_parameter_rows(op),
                )
            )
    db.add(spec)
    if spec.is_active:
        # FR17.2: build the ODG right after a valid upload, in the same transaction.
        # Imported here because odg.service depends on this module.
        from app.services.odg.service import analyse_specification

        db.flush()
        analyse_specification(db, spec.id, commit=False)
    db.commit()
    db.refresh(spec)
    return spec, result


def list_specifications(db: Session, project: Project) -> list[Specification]:
    """Upload history of a project, newest first."""
    return list(
        db.scalars(
            select(Specification)
            .where(Specification.project_id == project.id)
            .order_by(Specification.uploaded_at.desc(), Specification.id.desc())
        )
    )


def get_active_specification(db: Session, project: Project) -> Specification | None:
    """The project's active, valid specification, if any."""
    return db.scalar(
        select(Specification).where(
            Specification.project_id == project.id,
            Specification.is_active.is_(True),
            Specification.is_valid.is_(True),
        )
    )


def get_explorer(db: Session, project: Project) -> dict[str, Any]:
    """Operations, parameters, responses and security schemes of the active spec (FR4.5).

    Raises:
        NoValidSpecificationError: when there is no active, valid specification.
    """
    spec = get_active_specification(db, project)
    if spec is None:
        raise NoValidSpecificationError(project.id)
    operations = db.scalars(
        select(Operation)
        .where(Operation.specification_id == spec.id)
        .options(selectinload(Operation.parameters))
        .order_by(Operation.id)
    ).all()
    return {
        "specification_id": spec.id,
        "format": SpecFormat(spec.spec_format),
        "security_schemes": (spec.normalized or {}).get("security_schemes", {}),
        "operations": [
            {
                "key": op.operation_key,
                "method": op.method,
                "path": op.path,
                "operation_id": op.operation_id_text,
                "summary": op.summary,
                "tags": op.tags,
                "parameters": [
                    {
                        "name": p.name,
                        "location": p.location,
                        "required": p.required,
                        "schema": p.schema_,
                    }
                    for p in sorted(op.parameters, key=lambda p: p.id)
                ],
                "request_body_schema": op.request_body_schema,
                "responses": op.responses,
                "security": op.security or [],
            }
            for op in operations
        ],
    }
