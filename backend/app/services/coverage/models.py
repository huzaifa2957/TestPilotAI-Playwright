"""Pydantic v2 models of black-box API coverage (FR10.1, FR10.2, FR10.4, USE-5)."""

from pydantic import BaseModel, Field


class ExecutionRecord(BaseModel):
    """One sent request as seen by the coverage calculator.

    ``sent_parameters`` holds field labels (``query.limit``, ``body.title``),
    ``partitions`` holds partition keys (``"POST /books|body.title|too_short"``) and
    ``status_code`` is ``None`` for a NO_RESPONSE execution (REL-6).
    """

    operation_key: str
    sent_parameters: frozenset[str] = Field(default_factory=frozenset)
    partitions: list[str] = Field(default_factory=list)
    status_code: int | None = None


class CoverageMetric(BaseModel):
    """A coverage figure with its numerator and denominator (USE-5)."""

    covered: int
    total: int
    percent: float


class UndocumentedStatus(BaseModel):
    """An observed status code that the operation does not document (FR10.2, not counted)."""

    operation_key: str
    status_code: int


class OperationCoverage(BaseModel):
    """Per-operation coverage view (FR10.4)."""

    operation_key: str
    exercised: bool
    partitions_covered: list[str]
    partitions_total: int
    observed_statuses: list[int]
    documented_statuses: list[str]


class CoverageReport(BaseModel):
    """Operation, path, parameter, value-partition and status-code coverage (FR10.1, FR10.2)."""

    operation: CoverageMetric
    path: CoverageMetric
    parameter: CoverageMetric
    value_partition: CoverageMetric
    status_code: CoverageMetric
    undocumented_observed: list[UndocumentedStatus]
    per_operation: list[OperationCoverage]
