"""Project domain service: workspace, target environment and auth config.

Covers FR3.1, FR3.2, FR4.3 and FR4.4. Every query is scoped to the owner (SEC-2), and
credentials are stored only as Fernet ciphertext (CON-9, SEC-4).
"""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.masking import mask_value
from app.models.enums import AuthLocation, AuthType
from app.models.project import Project
from app.models.specification import Specification
from app.models.user import User
from app.services.coverage.service import completed_on_active_spec, exercised_operation_counts

STATUS_NO_SPEC = "no_spec"
STATUS_SPEC_VALID = "spec_valid"
STATUS_TESTED = "tested"


class ProjectNotFoundError(Exception):
    """The project does not exist or belongs to another user (reported as 404, SEC-2)."""


class DuplicateProjectNameError(Exception):
    """FR3.2: the user already has a project with this name (case-insensitive)."""


@dataclass(frozen=True)
class ProjectSummary:
    """A project plus derived workspace fields (FR3.1)."""

    id: int
    name: str
    description: str
    status: str
    exercised_operations: dict[str, int]
    created_at: datetime
    environment_name: str | None
    base_url: str | None
    auth_type: AuthType


@dataclass(frozen=True)
class MaskedAuthConfig:
    """Auth configuration with masked secret values only (FR4.4)."""

    auth_type: AuthType
    location: AuthLocation | None
    param_name: str | None
    masked: dict[str, str]


def _status(active_ops: int | None, tested: bool) -> str:
    if active_ops is None:
        return STATUS_NO_SPEC
    return STATUS_TESTED if tested else STATUS_SPEC_VALID


def _summary(
    project: Project, active_ops: int | None, covered: int = 0, tested: bool = False,
) -> ProjectSummary:
    # FR3.1: exercised operations = operation-coverage numerator/denominator (FR10.1) over the
    # project's sessions on the active spec; "tested" once such a session has completed.
    return ProjectSummary(
        id=project.id,
        name=project.name,
        description=project.description or "",
        status=_status(active_ops, tested),
        exercised_operations={
            "covered": covered if active_ops is not None else 0, "total": active_ops or 0,
        },
        created_at=project.created_at,
        environment_name=project.environment_name,
        base_url=project.base_url,
        auth_type=project.auth_type,
    )


def _summaries(db: Session, rows: list[Any]) -> list[ProjectSummary]:
    ids = [project.id for project, _ in rows]
    covered = exercised_operation_counts(db, ids)
    tested = completed_on_active_spec(db, ids)
    return [
        _summary(project, ops, covered.get(project.id, 0), project.id in tested)
        for project, ops in rows
    ]


def _with_active_spec_ops():
    """SELECT Project + the active valid spec's operations_count (NULL when there is none)."""
    return select(Project, Specification.operations_count).outerjoin(
        Specification,
        and_(
            Specification.project_id == Project.id,
            Specification.is_active.is_(True),
            Specification.is_valid.is_(True),
        ),
    )


def list_projects(db: Session, user: User) -> list[ProjectSummary]:
    """Return only the caller's projects, newest first (FR3.1, SEC-2)."""
    rows = db.execute(
        _with_active_spec_ops()
        .where(Project.owner_id == user.id)
        .order_by(Project.created_at.desc(), Project.id.desc())
    ).all()
    return _summaries(db, list(rows))


def get_owned_project(db: Session, user: User, project_id: int) -> Project:
    """Return the project if it belongs to ``user``.

    Raises:
        ProjectNotFoundError: if it does not exist or belongs to someone else.
    """
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.owner_id == user.id)
    )
    if project is None:
        raise ProjectNotFoundError(project_id)
    return project


def summarize_project(db: Session, project: Project) -> ProjectSummary:
    """Return the workspace summary of one (already ownership-checked) project."""
    row = db.execute(_with_active_spec_ops().where(Project.id == project.id)).first()
    return _summaries(db, [(project, row[1] if row else None)])[0]


def create_project(db: Session, user: User, name: str, description: str) -> ProjectSummary:
    """Create a project for ``user`` (FR3.2).

    Raises:
        DuplicateProjectNameError: if the user already has this name (case-insensitive).
    """
    exists = db.scalar(
        select(Project.id).where(
            Project.owner_id == user.id, func.lower(Project.name) == name.lower()
        )
    )
    if exists is not None:
        raise DuplicateProjectNameError(name)
    project = Project(owner_id=user.id, name=name, description=description)
    db.add(project)
    try:
        db.commit()
    except IntegrityError as exc:  # concurrent create with the same name
        db.rollback()
        raise DuplicateProjectNameError(name) from exc
    db.refresh(project)
    return summarize_project(db, project)


def rename_project(db: Session, project: Project, name: str) -> ProjectSummary:
    """Rename an (already ownership-checked) project, keeping names unique per user (FR3.2).

    Raises:
        DuplicateProjectNameError: if another project of the owner has this name
            (case-insensitive).
    """
    clash = db.scalar(
        select(Project.id).where(
            Project.owner_id == project.owner_id,
            Project.id != project.id,
            func.lower(Project.name) == name.lower(),
        )
    )
    if clash is not None:
        raise DuplicateProjectNameError(name)
    project.name = name
    try:
        db.commit()
    except IntegrityError as exc:  # concurrent create/rename with the same name
        db.rollback()
        raise DuplicateProjectNameError(name) from exc
    db.refresh(project)
    return summarize_project(db, project)


def set_environment(
    db: Session, project: Project, environment_name: str, base_url: str
) -> ProjectSummary:
    """Store the environment name and the (already validated) base URL (FR4.3)."""
    project.environment_name = environment_name
    project.base_url = base_url
    db.commit()
    db.refresh(project)
    return summarize_project(db, project)


#: Fields of an auth configuration that are secrets and therefore stored encrypted.
SECRET_FIELDS: dict[AuthType, tuple[str, ...]] = {
    AuthType.NONE: (),
    AuthType.BEARER: ("token",),
    AuthType.API_KEY: ("value",),
    AuthType.BASIC: ("username", "password"),
}


def set_auth_config(db: Session, project: Project, config: dict[str, Any]) -> MaskedAuthConfig:
    """Replace the project's auth configuration with a validated ``config`` (FR4.4).

    ``config`` holds ``auth_type`` plus that type's fields. Only the secret fields
    (token / value / username+password) are stored, as encrypted JSON in
    ``auth_secret_encrypted``. ``none`` deletes any stored secret. The whole previous
    configuration is always replaced.
    """
    auth_type = AuthType(config["auth_type"])
    project.auth_type = auth_type
    if auth_type is AuthType.API_KEY:
        project.auth_location = AuthLocation(config["location"])
        project.auth_param_name = config["param_name"]
    else:
        project.auth_location = None
        project.auth_param_name = None
    secrets = {name: config[name] for name in SECRET_FIELDS[auth_type]}
    project.auth_secret_encrypted = encrypt_secret(json.dumps(secrets)) if secrets else None
    db.commit()
    db.refresh(project)
    return get_masked_auth_config(project)


def load_secrets(project: Project) -> dict[str, Any]:
    """Decrypt the stored secret fields. Internal use only: never return them to a client."""
    if not project.auth_secret_encrypted:
        return {}
    return json.loads(decrypt_secret(project.auth_secret_encrypted))


def get_masked_auth_config(project: Project) -> MaskedAuthConfig:
    """Return the auth configuration with every secret value masked (FR4.4, CON-9)."""
    secrets = load_secrets(project)
    return MaskedAuthConfig(
        auth_type=project.auth_type,
        location=project.auth_location,
        param_name=project.auth_param_name,
        masked={key: mask_value(str(value)) for key, value in secrets.items()},
    )
