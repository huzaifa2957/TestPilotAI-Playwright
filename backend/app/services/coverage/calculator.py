"""Black-box API coverage calculator (FR10.1, FR10.2, FR10.4, USE-5). Pure functions, no I/O.

Rules:

- **operation** (FR10.1): an operation is an HTTP method combined with a documented path. It
  is exercised when at least one execution of it received a response. NO_RESPONSE never
  counts.
- **path**: a documented path is covered when at least one of its operations is exercised.
- **parameter**: path, query and header parameters (auth headers excluded) and top-level
  body properties. A parameter is covered when it is present in at least one sent request.
  NO_RESPONSE executions count, because the request was sent.
- **value_partition**: the partitions of every documented parameter, from
  :mod:`app.services.partitions` (the same functions the generator uses). NO_RESPONSE
  executions count.
- **status_code** (FR10.2): documented (operation, status code) pairs, where a key is an exact
  3-digit code or an ``NXX`` range and ``default`` is excluded. A pair is covered when a
  matching code is observed. Observed codes that match no documented key are listed in
  ``undocumented_observed`` and are not counted.

Every metric is ``{covered, total, percent}``, with percent rounded to 1 decimal and ``0.0``
when total is 0.
"""

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from app.services.coverage.models import (
    CoverageMetric,
    CoverageReport,
    ExecutionRecord,
    OperationCoverage,
    UndocumentedStatus,
)
from app.services.parser.normalizer import NormalizedOperation
from app.services.partitions import (
    BODY,
    Field,
    field_partitions,
    operation_fields,
    partition_key,
    request_partitions,
)

DEFAULT_AUTH_HEADERS: frozenset[str] = frozenset({"authorization"})


def metric(covered: int, total: int) -> CoverageMetric:
    """``{covered, total, percent}``: percent has 1 decimal and is ``0.0`` when total is 0."""
    percent = round(100.0 * covered / total, 1) if total else 0.0
    return CoverageMetric(covered=covered, total=total, percent=percent)


def auth_header_names(security_schemes: Mapping[str, Any] | None) -> frozenset[str]:
    """``authorization`` plus the header names of ``apiKey`` security schemes, lower-cased."""
    names = set(DEFAULT_AUTH_HEADERS)
    for scheme in (security_schemes or {}).values():
        if (isinstance(scheme, dict) and scheme.get("type") == "apiKey"
                and scheme.get("in") == "header" and scheme.get("name")):
            names.add(str(scheme["name"]).lower())
    return frozenset(names)


def _is_auth_header(f: Field, auth_headers: frozenset[str]) -> bool:
    return f.location == "header" and f.name.lower() in auth_headers


def coverage_fields(
    op: NormalizedOperation, auth_headers: frozenset[str] = DEFAULT_AUTH_HEADERS,
) -> list[Field]:
    """The documented parameters of ``op`` that count for coverage (auth headers excluded)."""
    return [f for f in operation_fields(op) if not _is_auth_header(f, auth_headers)]


def operation_partition_universe(
    op: NormalizedOperation, auth_headers: frozenset[str] = DEFAULT_AUTH_HEADERS,
) -> list[str]:
    """Every partition key of ``op``'s coverage fields, in field order."""
    return [
        partition_key(op.key, f, part)
        for f in coverage_fields(op, auth_headers) for part in field_partitions(f)
    ]


def execution_record(
    op: NormalizedOperation, request: Any, status_code: int | None,
    auth_headers: frozenset[str] = DEFAULT_AUTH_HEADERS,
) -> ExecutionRecord:
    """Build the record of one sent request (``RequestSpec``-like ``request``).

    Partitions come from :func:`app.services.partitions.request_partitions`, the generator's
    own function. Auth-header partitions are dropped.
    """
    containers: dict[str, Any] = {
        "path": request.path_params, "query": request.query, "header": request.headers,
        BODY: request.body if isinstance(request.body, dict) else None,
    }
    fields = coverage_fields(op, auth_headers)
    sent = frozenset(
        f.label for f in fields
        if containers[f.location] is not None and f.name in containers[f.location]
    )
    allowed = {f.label for f in fields}
    partitions = [
        key for key in request_partitions(op, request) if key.split("|")[1] in allowed
    ]
    return ExecutionRecord(
        operation_key=op.key, sent_parameters=sent, partitions=partitions,
        status_code=status_code,
    )


def _documented_statuses(op: NormalizedOperation) -> list[str]:
    """Exact 3-digit codes and ``NXX`` ranges, in spec order. ``default`` is excluded."""
    keys: list[str] = []
    for raw in op.responses:
        key = str(raw).upper()
        if len(key) == 3 and (key.isdigit() or (key[0] in "12345" and key[1:] == "XX")):
            keys.append(key)
    return keys


def _matches(documented: str, code: int) -> bool:
    if documented.endswith("XX"):
        return code // 100 == int(documented[0])
    return int(documented) == code


def compute_coverage(
    operations: Sequence[NormalizedOperation],
    executions: Iterable[ExecutionRecord],
    auth_headers: frozenset[str] = DEFAULT_AUTH_HEADERS,
) -> CoverageReport:
    """Compute black-box coverage of ``operations`` from ``executions`` (FR10.1, FR10.2, FR10.4).

    Executions of an operation key that is not in ``operations`` are ignored.
    """
    by_key = {op.key: op for op in operations}
    sent: dict[str, set[str]] = {k: set() for k in by_key}
    parts: dict[str, set[str]] = {k: set() for k in by_key}
    observed: dict[str, set[int]] = {k: set() for k in by_key}
    for rec in executions:
        if rec.operation_key not in by_key:
            continue
        sent[rec.operation_key].update(rec.sent_parameters)
        parts[rec.operation_key].update(rec.partitions)
        if rec.status_code is not None:
            observed[rec.operation_key].add(rec.status_code)

    exercised_ops = 0
    paths = {op.path for op in operations}
    exercised_paths: set[str] = set()
    params_total = params_covered = 0
    parts_total = parts_covered = 0
    pairs_total = pairs_covered = 0
    undocumented: list[UndocumentedStatus] = []
    per_operation: list[OperationCoverage] = []

    for op in operations:
        exercised = bool(observed[op.key])
        if exercised:
            exercised_ops += 1
            exercised_paths.add(op.path)

        labels = [f.label for f in coverage_fields(op, auth_headers)]
        params_total += len(labels)
        params_covered += sum(label in sent[op.key] for label in labels)

        universe = operation_partition_universe(op, auth_headers)
        covered_parts = [key for key in universe if key in parts[op.key]]
        parts_total += len(universe)
        parts_covered += len(covered_parts)

        documented = _documented_statuses(op)
        pairs_total += len(documented)
        pairs_covered += sum(
            any(_matches(doc, code) for code in observed[op.key]) for doc in documented
        )
        for code in sorted(observed[op.key]):
            if not any(_matches(doc, code) for doc in documented):
                undocumented.append(UndocumentedStatus(operation_key=op.key, status_code=code))

        per_operation.append(OperationCoverage(
            operation_key=op.key, exercised=exercised, partitions_covered=covered_parts,
            partitions_total=len(universe), observed_statuses=sorted(observed[op.key]),
            documented_statuses=documented,
        ))

    undocumented.sort(key=lambda u: (u.operation_key, u.status_code))
    return CoverageReport(
        operation=metric(exercised_ops, len(operations)),
        path=metric(len(exercised_paths), len(paths)),
        parameter=metric(params_covered, params_total),
        value_partition=metric(parts_covered, parts_total),
        status_code=metric(pairs_covered, pairs_total),
        undocumented_observed=undocumented,
        per_operation=per_operation,
    )


__all__ = [
    "DEFAULT_AUTH_HEADERS", "auth_header_names", "compute_coverage", "coverage_fields",
    "execution_record", "metric", "operation_partition_universe",
]
