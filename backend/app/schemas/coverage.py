"""Response schema of GET /api/projects/{id}/coverage (FR10.1, FR10.2, FR10.4, USE-5)."""

from app.services.coverage.models import (
    CoverageMetric,
    CoverageReport,
    OperationCoverage,
    UndocumentedStatus,
)


class CoverageOut(CoverageReport):
    """Coverage report plus the specification and the sessions it was computed from."""

    specification_id: int
    session_ids: list[int]


__all__ = ["CoverageMetric", "CoverageOut", "OperationCoverage", "UndocumentedStatus"]
