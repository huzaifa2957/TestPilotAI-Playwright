"""Schemas of the functional-results endpoints (FR7.1-FR7.4)."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.models.enums import TestCategory, Verdict


class SessionSummaryOut(BaseModel):
    """Totals and duration of a functional run (FR7.1)."""

    total: int
    passed: int
    failed: int
    no_response: int
    duration_ms: float | None
    warnings: list[str] = []  # FR17.4: e.g. "LLM unavailable: generation continued with ..."


class StepRowOut(BaseModel):
    """One step of a multi-step test (FR7.2)."""

    result_id: int
    step_index: int
    operation: str
    actual_status: int | None
    verdict: Verdict
    verdict_reason: str | None
    latency_ms: float | None


class ResultRowOut(BaseModel):
    """One executed test: operation, expected, actual, verdict and latency (FR7.2)."""

    result_id: int | None
    test_case_id: int
    test_name: str
    operation: str
    category: TestCategory
    expected: str
    actual_status: int | None
    verdict: Verdict
    verdict_reason: str | None
    latency_ms: float | None
    steps: list[StepRowOut] = []


class ResultDetailOut(BaseModel):
    """Full masked request, response and assertion comparison of one result (FR7.3)."""

    result_id: int
    test_case_id: int
    test_name: str
    operation: str
    step_index: int
    verdict: Verdict
    verdict_reason: str | None
    status_code: int | None
    latency_ms: float | None
    executed_at: datetime | None
    request: dict[str, Any]
    response: dict[str, Any] | None
    assertions: list[dict[str, Any]]


class LogEntryOut(BaseModel):
    """One timestamped execution-log entry (FR7.4)."""

    ts: str
    level: str
    message: str
