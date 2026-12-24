"""Ordered batch planning for parallel execution (FR7.5).

Rule (user decision 2026-12-12, "ordered batches"):
- Cases are walked in id order.
- Consecutive **read-only** cases (every request uses GET, HEAD or OPTIONS) form one batch
  that runs in parallel, with at most ``max_concurrency`` workers.
- A **state-changing** case (any POST/PUT/PATCH/DELETE step) closes the open batch and runs
  alone as a barrier.

Every state change therefore happens at the same point of the sequence as in a sequential
run, so the verdicts equal the sequential verdicts even on a stateful target API.
"""

from collections.abc import Mapping, Sequence

from app.services.generator.models import TestCaseSpec
from app.services.parser.normalizer import NormalizedOperation

#: FR7.5: the default and, in this phase, the maximum number of parallel requests.
MAX_CONCURRENCY = 4
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def validate_concurrency(value: int) -> int:
    """Return ``value`` if it is an int from 1 to :data:`MAX_CONCURRENCY`, else raise ValueError."""
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_CONCURRENCY:
        raise ValueError(f"max_concurrency must be an integer from 1 to {MAX_CONCURRENCY}")
    return value


def case_operation_keys(case: TestCaseSpec) -> list[str]:
    """The operation keys a case sends, in order (one for a single case)."""
    if case.steps:
        return [step.operation for step in case.steps]
    return [case.operation_key]


def is_read_only(case: TestCaseSpec, operations: Mapping[str, NormalizedOperation]) -> bool:
    """True if every request of the case uses a safe method (GET, HEAD, OPTIONS)."""
    return all(operations[key].method.upper() in SAFE_METHODS
               for key in case_operation_keys(case))


def plan_batches(
    cases: Sequence[TestCaseSpec], operations: Mapping[str, NormalizedOperation],
) -> list[list[int]]:
    """Split case indexes into ordered batches (see the module docstring, FR7.5)."""
    batches: list[list[int]] = []
    current: list[int] = []
    for index, case in enumerate(cases):
        if is_read_only(case, operations):
            current.append(index)
            continue
        if current:
            batches.append(current)
            current = []
        batches.append([index])
    if current:
        batches.append(current)
    return batches


__all__ = ["MAX_CONCURRENCY", "SAFE_METHODS", "case_operation_keys", "is_read_only",
           "plan_batches", "validate_concurrency"]
