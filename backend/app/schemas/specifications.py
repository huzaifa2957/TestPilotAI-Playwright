"""Request/response schemas for specification upload and the explorer (FR4.1-FR4.5, FR17.1)."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ParamLocation, SpecFormat


class IssueOut(BaseModel):
    """One validation error with its location (FR4.2)."""

    message: str
    location: str


class SpecUploadOut(BaseModel):
    """201 body of POST /specifications (FR4.2: counts of paths and operations)."""

    specification_id: int
    format: SpecFormat
    paths_count: int
    operations_count: int


class SpecUploadErrorOut(BaseModel):
    """422 body of POST /specifications (FR4.2: the validation errors)."""

    errors: list[IssueOut]


class SpecHistoryOut(BaseModel):
    """One row of the upload history."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    format: SpecFormat = Field(validation_alias="spec_format")
    is_valid: bool
    is_active: bool
    uploaded_at: datetime
    paths_count: int
    operations_count: int


class ExplorerParameterOut(BaseModel):
    """A parameter in the explorer (FR4.5)."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    location: ParamLocation
    required: bool
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")


class ExplorerResponseOut(BaseModel):
    """A documented response in the explorer (FR4.5)."""

    model_config = ConfigDict(populate_by_name=True)

    description: str = ""
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")


class ExplorerOperationOut(BaseModel):
    """One operation in the explorer (FR4.5)."""

    key: str
    method: str
    path: str
    operation_id: str | None
    summary: str | None
    tags: list[str]
    parameters: list[ExplorerParameterOut]
    request_body_schema: dict[str, Any] | None
    responses: dict[str, ExplorerResponseOut]
    security: list[dict[str, list[str]]]


class ExplorerOut(BaseModel):
    """GET /explorer body: the active specification's operations (FR4.5, M08)."""

    specification_id: int
    format: SpecFormat
    security_schemes: dict[str, Any]
    operations: list[ExplorerOperationOut]
