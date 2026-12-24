"""Request/response schemas of the test-session endpoints (FR6.1, FR6.3, FR6.4, FR6.7)."""

from datetime import datetime
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import SessionStatus, TestCategory
from app.schemas.results import SessionSummaryOut


class SessionScope(BaseModel):
    """What to test: operation keys **or** one workflow / call sequence (FR6.1).

    Exactly one of the two must be given. An empty list or an unknown key/id passes this
    schema on purpose: the service reports it as ``empty_or_unknown_scope``.
    """

    model_config = ConfigDict(extra="forbid")

    operation_keys: list[str] | None = None
    sequence_id: str | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.operation_keys is None) == (self.sequence_id is None):
            raise ValueError("Give exactly one of 'operation_keys' or 'sequence_id'")
        return self


class SessionStrategies(BaseModel):
    """Generation strategies (FR6.4): schema rules and LLM-assisted (Gemini, Prompt 18).

    At least one must be enabled (checked by the session service, reason
    ``no_generation_strategy``). ``extra="forbid"``: mutation / prioritisation keys are
    rejected with 422 (not built).
    """

    model_config = ConfigDict(extra="forbid")

    schema_rules: bool
    llm: bool = False

    def enabled(self) -> list[str]:
        """Names of the enabled strategies, in a fixed order."""
        return [name for name, on in (("schema_rules", self.schema_rules), ("llm", self.llm))
                if on]


class SessionCreate(BaseModel):
    """Body of POST /api/projects/{project_id}/sessions (FR6.1, FR6.3, FR6.4, FR6.7)."""

    model_config = ConfigDict(extra="forbid")

    scope: SessionScope
    categories: list[TestCategory] = Field(min_length=1)
    strategies: SessionStrategies
    authorization_confirmed: bool
    seed: int = 0

    @field_validator("categories")
    @classmethod
    def _dedupe(cls, value: list[TestCategory]) -> list[TestCategory]:
        """Keep the first occurrence of each category, in TestCategory order."""
        chosen = set(value)
        return [c for c in TestCategory if c in chosen]


class SessionCreatedOut(BaseModel):
    """Response of a created session (FR6.7: confirmation time stored, SEC-9)."""

    session_id: int
    status: SessionStatus
    authorization_confirmed_at: datetime


class SessionRunOut(SessionSummaryOut):
    """Response of POST /api/sessions/{id}/run: the FR7.1 summary plus id and status."""

    session_id: int
    status: SessionStatus


class SessionListItemOut(BaseModel):
    """One row of a project's session list."""

    id: int
    status: SessionStatus
    created_at: datetime
    totals: SessionSummaryOut


class SessionDetailOut(BaseModel):
    """Configuration, authorization confirmation and totals of one session (FR6.x, SEC-9)."""

    id: int
    project_id: int
    specification_id: int
    status: SessionStatus
    scope: dict[str, Any]
    categories: list[TestCategory]
    strategies: list[str]
    seed: int
    authorization_confirmed: bool
    authorization_confirmed_by: int | None
    authorization_confirmed_at: datetime | None
    created_by: int | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    totals: SessionSummaryOut


class PoolEntryOut(BaseModel):
    """One resource-pool entry; secret values are masked (FR5.4, SEC-5)."""

    key: str
    value: Any
    secret: bool
    producer_operation: str | None = None
    captured_at: str | None = None


class ResourcePoolOut(BaseModel):
    """Masked resource-pool snapshot of the last run (FR5.4)."""

    entries: list[PoolEntryOut]


class SessionErrorDetail(BaseModel):
    """Failed session rules: 422 on create, 409 on run (FR6.4, FR6.7, CON-8)."""

    message: str
    reasons: list[str]


class SessionErrorOut(BaseModel):
    """Error body of a failed session rule or state check."""

    detail: SessionErrorDetail
