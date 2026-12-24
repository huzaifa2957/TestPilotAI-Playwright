"""Request/response schemas for /api/projects (FR3.1, FR3.2, FR4.3, FR4.4)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

from app.models.enums import AuthLocation, AuthType
from app.services.project_rules import normalize_base_url


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


ProjectStatus = Literal["no_spec", "spec_valid", "tested"]
NonEmptySecret = Annotated[str, Field(min_length=1, max_length=4096)]


class ProjectCreate(BaseModel):
    """Body of POST /api/projects (FR3.2)."""

    name: Annotated[str, BeforeValidator(_strip), Field(min_length=1, max_length=100)]
    description: Annotated[str, BeforeValidator(_strip), Field(max_length=500)] = ""


class ProjectRename(BaseModel):
    """Body of PATCH /api/projects/{id} (FR3.2 naming rule applied to a rename)."""

    name: Annotated[str, BeforeValidator(_strip), Field(min_length=1, max_length=100)]


class ExercisedOperations(BaseModel):
    """Operations exercised by test runs out of the active spec's operations (FR3.1)."""

    covered: int
    total: int


class ProjectOut(BaseModel):
    """One row of the workspace project list (FR3.1)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    status: ProjectStatus
    exercised_operations: ExercisedOperations
    created_at: datetime


class ProjectDetailOut(ProjectOut):
    """A single project with its target environment (FR3.1, FR4.3, FR4.4)."""

    environment_name: str | None
    base_url: str | None
    auth_type: AuthType


class EnvironmentUpdate(BaseModel):
    """Body of PUT /api/projects/{id}/environment (FR4.3)."""

    environment_name: Annotated[str, BeforeValidator(_strip), Field(min_length=1, max_length=50)]
    base_url: str

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        """FR4.3 rule: absolute http/https URL with a host; trailing slash stripped."""
        return normalize_base_url(value)


class AuthNoneIn(BaseModel):
    """No authentication (FR4.4)."""

    model_config = ConfigDict(extra="forbid")

    auth_type: Literal[AuthType.NONE]


class AuthBearerIn(BaseModel):
    """Bearer token authentication (FR4.4)."""

    model_config = ConfigDict(extra="forbid")

    auth_type: Literal[AuthType.BEARER]
    token: NonEmptySecret


class AuthApiKeyIn(BaseModel):
    """API key sent in a header or query parameter (FR4.4)."""

    model_config = ConfigDict(extra="forbid")

    auth_type: Literal[AuthType.API_KEY]
    location: AuthLocation
    param_name: Annotated[str, BeforeValidator(_strip), Field(min_length=1, max_length=120)]
    value: NonEmptySecret


class AuthBasicIn(BaseModel):
    """HTTP Basic authentication (FR4.4)."""

    model_config = ConfigDict(extra="forbid")

    auth_type: Literal[AuthType.BASIC]
    username: NonEmptySecret
    password: NonEmptySecret


AuthConfigIn = Annotated[
    AuthNoneIn | AuthBearerIn | AuthApiKeyIn | AuthBasicIn,
    Field(discriminator="auth_type"),
]


class AuthConfigOut(BaseModel):
    """Stored auth configuration with every secret masked (FR4.4, CON-9)."""

    auth_type: AuthType
    location: AuthLocation | None
    param_name: str | None
    masked: dict[str, str]
