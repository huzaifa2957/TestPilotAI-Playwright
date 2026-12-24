"""Pre-execution features of a test request for the ML dataset (FR17.5, Module 10).

Only information known *before* the request is sent is used: the operation's schema, the
planned request and its pool bindings. Status, latency and response data are never used,
so the Module 10 model can predict the outcome before execution.
"""

from typing import Any

from app.services.generator.models import RequestSpec, TestCaseSpec
from app.services.odg.graph import is_protected
from app.services.parser.normalizer import NormalizedOperation
from app.services.partitions import (
    BODY,
    Field,
    is_number,
    numeric_limits,
    operation_fields,
    schema_type,
)

#: The exact feature keys (ATC-30 checks that nothing else is stored).
FEATURE_KEYS: tuple[str, ...] = (
    "method", "path_depth", "path_param_count", "query_param_count", "body_param_count",
    "required_count", "provided_count", "missing_required_count", "type_violation_count",
    "enum_violation_count", "below_min_count", "above_max_count", "length_violation_count",
    "has_auth", "auth_omitted", "body_field_count", "category", "rule_type", "is_multi_step",
    "step_index",
)


def _type_ok(t: str | None, value: Any) -> bool:
    checks = {
        "integer": lambda v: is_number(v) and float(v).is_integer(),
        "number": is_number,
        "string": lambda v: isinstance(v, str),
        "boolean": lambda v: isinstance(v, bool),
        "array": lambda v: isinstance(v, list),
        "object": lambda v: isinstance(v, dict),
    }
    return t is None or checks.get(t, lambda v: True)(value)


def _violations(field: Field, value: Any) -> dict[str, int]:
    """Counts of the rule violations of one provided value."""
    out = {"type": 0, "enum": 0, "below_min": 0, "above_max": 0, "length": 0}
    schema = field.schema
    t = schema_type(schema)
    if schema.get("enum") and value not in schema["enum"]:
        out["enum"] = 1
        return out
    if not _type_ok(t, value):
        out["type"] = 1
        return out
    if t in ("integer", "number"):
        low, low_ex, high, high_ex = numeric_limits(schema)
        if low is not None and (value < low or (low_ex and value == low)):
            out["below_min"] = 1
        if high is not None and (value > high or (high_ex and value == high)):
            out["above_max"] = 1
    elif t == "string" and (len(value) < int(schema.get("minLength") or 0) or (
        schema.get("maxLength") is not None and len(value) > int(schema["maxLength"])
    )):
        out["length"] = 1
    return out


def _step_parts(case: TestCaseSpec, step_index: int) -> tuple[RequestSpec, set[tuple[str, str]]]:
    if case.steps:
        step = case.steps[step_index]
        bound = {(b.consumer_location, b.consumer_field) for b in step.bindings}
        return step.request, bound
    return case.request, set()


def build_pre_execution_features(
    case: TestCaseSpec, operation: NormalizedOperation, step_index: int = 0,
) -> dict[str, Any]:
    """Feature dict of one (step of a) test case; keys are exactly :data:`FEATURE_KEYS`."""
    request, bound = _step_parts(case, step_index)
    containers: dict[str, Any] = {
        "path": request.path_params, "query": request.query, "header": request.headers,
        BODY: request.body if isinstance(request.body, dict) else {},
    }
    fields = operation_fields(operation)
    counts = {"type": 0, "enum": 0, "below_min": 0, "above_max": 0, "length": 0}
    provided = missing_required = 0
    for f in fields:
        if (f.location, f.name) in bound:
            provided += 1  # filled from the resource pool at run time
            continue
        container = containers[f.location]
        if f.name in container:
            provided += 1
            for key, n in _violations(f, container[f.name]).items():
                counts[key] += n
        elif f.required:
            missing_required += 1
    path = operation.path.strip("/")
    return {
        "method": operation.method.upper(),
        "path_depth": len(path.split("/")) if path else 0,
        "path_param_count": sum(f.location == "path" for f in fields),
        "query_param_count": sum(f.location == "query" for f in fields),
        "body_param_count": sum(f.location == BODY for f in fields),
        "required_count": sum(f.required for f in fields),
        "provided_count": provided,
        "missing_required_count": missing_required,
        "type_violation_count": counts["type"],
        "enum_violation_count": counts["enum"],
        "below_min_count": counts["below_min"],
        "above_max_count": counts["above_max"],
        "length_violation_count": counts["length"],
        "has_auth": is_protected(operation),
        "auth_omitted": is_protected(operation) and not request.use_auth,
        "body_field_count": len(request.body) if isinstance(request.body, dict) else 0,
        "category": str(case.category),
        "rule_type": case.rule.split(":", 1)[0],
        "is_multi_step": bool(case.steps),
        "step_index": step_index,
    }
