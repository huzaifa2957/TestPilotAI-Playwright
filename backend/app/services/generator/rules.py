"""Schema-rule test-case rules, one function per category (FR6.3, FR6.4 schema-rule part).

- positive: one case per operation, all fields valid; expects the documented 2xx and checks
  the response schema.
- negative: missing_required / wrong_type / invalid_enum / unknown_resource / missing_auth;
  expects the documented 4xx among 400/404/422 (any 4xx if none is documented),
  unknown_resource expects 404 and missing_auth 401 (each only when documented).
- boundary: at_min/at_max (valid) and below_min/above_max (invalid) for numbers;
  at_min_length/at_max_length (valid), below_min_length (+ empty_string)/above_max_length
  (invalid) for strings; at most :data:`MAX_BOUNDARY_CASES` per operation.
- multi_step: one case per ODG call sequence (> 1 step) with positive values per step.

Every case starts from the operation's positive request and changes one thing. Pure.
"""

from collections.abc import Callable
from typing import Any

from app.models.enums import TestCategory
from app.services.generator.models import ExpectedSpec, RequestSpec, TestCaseSpec, TestStep
from app.services.generator.values import ValueFactory, numeric_bounds, wrong_type_value
from app.services.odg.graph import is_protected
from app.services.odg.sequences import CallSequence
from app.services.parser.normalizer import NormalizedOperation
from app.services.partitions import (
    BODY,
    Field,
    operation_fields,
    request_partitions,
    schema_type,
)

MAX_BOUNDARY_CASES = 12
CLIENT_ERROR_CODES: tuple[int, ...] = (400, 404, 422)
UNKNOWN_INTEGER_ID = 999999
INVALID_ENUM_VALUE = "__invalid_enum__"
_CONTAINER = {"path": "path_params", "query": "query", "header": "headers"}

FactoryFor = Callable[[str], ValueFactory]


# --- Expectations -------------------------------------------------------------------------


def _documented_codes(op: NormalizedOperation) -> list[int]:
    return sorted(int(c) for c in op.responses if c.isdigit())


def success_expected(op: NormalizedOperation) -> ExpectedSpec:
    """Documented 2xx codes (else class ``2xx``); the response schema is checked."""
    codes = [c for c in _documented_codes(op) if 200 <= c < 300]
    if codes:
        return ExpectedSpec(status_codes=codes, check_schema=True)
    return ExpectedSpec(status_class="2xx", check_schema=True)


def client_error_expected(op: NormalizedOperation) -> ExpectedSpec:
    """Documented 4xx among 400/404/422; class ``4xx`` when none of them is documented."""
    codes = [c for c in _documented_codes(op) if c in CLIENT_ERROR_CODES]
    if codes:
        return ExpectedSpec(status_codes=codes)
    return ExpectedSpec(status_class="4xx")


# --- Request helpers ----------------------------------------------------------------------


def positive_request(op: NormalizedOperation, factory: ValueFactory) -> RequestSpec:
    """All parameters (required and optional) and a full valid body."""
    request = RequestSpec()
    for p in op.parameters:
        container = _CONTAINER.get(p.location)
        if container is not None:
            getattr(request, container)[p.name] = factory.value(p.schema_ or {"type": "string"})
    if op.request_body_schema:
        request.body = factory.value(op.request_body_schema)
    return request


def _with_value(request: RequestSpec, field: Field, value: Any) -> RequestSpec:
    new = request.model_copy(deep=True)
    if field.location == BODY:
        new.body = {**(new.body if isinstance(new.body, dict) else {}), field.name: value}
    else:
        getattr(new, _CONTAINER[field.location])[field.name] = value
    return new


def _without(request: RequestSpec, field: Field) -> RequestSpec:
    new = request.model_copy(deep=True)
    container = new.body if field.location == BODY else getattr(new, _CONTAINER[field.location])
    if isinstance(container, dict):
        container.pop(field.name, None)
    return new


def _case(
    op: NormalizedOperation, category: TestCategory, rule: str, request: RequestSpec,
    expected: ExpectedSpec,
) -> TestCaseSpec:
    return TestCaseSpec(
        operation_key=op.key, category=category, rule=rule,
        name=f"{op.key} [{category.value}] {rule}"[:255],
        request=request, expected=expected, partitions=request_partitions(op, request),
    )


# --- Categories ---------------------------------------------------------------------------


def positive_cases(op: NormalizedOperation, factory: ValueFactory) -> list[TestCaseSpec]:
    """Exactly one positive case: every field valid, documented 2xx expected (FR6.3)."""
    return [_case(op, TestCategory.POSITIVE, "positive", positive_request(op, factory),
                  success_expected(op))]


def negative_cases(op: NormalizedOperation, factory: ValueFactory) -> list[TestCaseSpec]:
    """Missing required, wrong type, invalid enum, unknown resource and missing auth (FR6.3)."""
    base = positive_request(op, factory)
    error = client_error_expected(op)
    fields = operation_fields(op)
    cases: list[TestCaseSpec] = []
    neg = TestCategory.NEGATIVE
    for f in fields:
        if f.required and f.location != "path":
            cases.append(_case(op, neg, f"missing_required:{f.name}", _without(base, f), error))
    for f in fields:
        t = schema_type(f.schema)
        if t is None or (t == "string" and f.location != BODY):
            continue  # a number sent as a query/path/header string is still a valid string
        cases.append(_case(
            op, neg, f"wrong_type:{f.name}", _with_value(base, f, wrong_type_value(f.schema)),
            error,
        ))
    for f in fields:
        enum = f.schema.get("enum")
        if enum:
            numeric = [v for v in enum if isinstance(v, int | float) and not isinstance(v, bool)]
            bad = max(numeric) + 1 if numeric and len(numeric) == len(enum) else INVALID_ENUM_VALUE
            cases.append(_case(op, neg, f"invalid_enum:{f.name}", _with_value(base, f, bad), error))
    if "404" in op.responses:
        for f in fields:
            if f.location == "path":
                unknown = (UNKNOWN_INTEGER_ID if schema_type(f.schema) in ("integer", "number")
                           else factory.uuid())
                cases.append(_case(
                    op, neg, f"unknown_resource:{f.name}", _with_value(base, f, unknown),
                    ExpectedSpec(status_codes=[404]),
                ))
    if is_protected(op) and "401" in op.responses:
        no_auth = base.model_copy(deep=True, update={"use_auth": False})
        cases.append(_case(op, neg, "missing_auth", no_auth, ExpectedSpec(status_codes=[401])))
    return cases


def _string_boundaries(schema: dict[str, Any]) -> list[tuple[str, str, bool]]:
    """``(rule, value, valid)`` for minLength/maxLength boundaries."""
    min_len = schema.get("minLength")
    max_len = schema.get("maxLength")
    shaped = bool(schema.get("pattern") or schema.get("format"))
    out: list[tuple[str, str, bool]] = []
    if min_len is not None and not shaped:
        out.append(("at_min_length", "a" * int(min_len), True))
    if max_len is not None and not shaped:
        out.append(("at_max_length", "a" * int(max_len), True))
    if min_len is not None and int(min_len) >= 1:
        out.append(("below_min_length", "a" * (int(min_len) - 1), False))
        if int(min_len) > 1:
            out.append(("empty_string", "", False))
    if max_len is not None:
        out.append(("above_max_length", "a" * (int(max_len) + 1), False))
    return out


def boundary_cases(op: NormalizedOperation, factory: ValueFactory) -> list[TestCaseSpec]:
    """Numeric and string-length boundaries, capped at :data:`MAX_BOUNDARY_CASES` (FR6.3)."""
    base = positive_request(op, factory)
    ok, error = success_expected(op), client_error_expected(op)
    cases: list[TestCaseSpec] = []
    for f in operation_fields(op):
        if f.schema.get("enum"):
            continue
        t = schema_type(f.schema)
        rows: list[tuple[str, Any, bool]] = []
        if t in ("integer", "number"):
            bounds = numeric_bounds(f.schema)
            rows = [(name, bounds[name], name.startswith("at_"))
                    for name in ("at_min", "at_max", "below_min", "above_max") if name in bounds]
        elif t == "string":
            rows = list(_string_boundaries(f.schema))
        for rule, value, valid in rows:
            cases.append(_case(
                op, TestCategory.BOUNDARY, f"{rule}:{f.name}", _with_value(base, f, value),
                ok if valid else error,
            ))
    return cases[:MAX_BOUNDARY_CASES]


def multi_step_cases(
    operations: dict[str, NormalizedOperation],
    sequences: list[CallSequence],
    factory_for: FactoryFor,
) -> list[TestCaseSpec]:
    """One case per call sequence with more than one step (FR6.3, FR5.3).

    Each step carries its operation's positive request, the sequence bindings (filled from
    the resource pool at run time, FR5.4) and the documented 2xx expectation.
    """
    cases: list[TestCaseSpec] = []
    for seq in sequences:
        if len(seq.steps) < 2:
            continue
        steps: list[TestStep] = []
        partitions: list[str] = []
        for step in seq.steps:
            op = operations[step.operation]
            request = positive_request(op, factory_for(op.key))
            steps.append(TestStep(
                operation=op.key, request=request, bindings=list(step.bindings),
                expected=success_expected(op),
            ))
            partitions.extend(request_partitions(op, request))
        rule = f"sequence:{seq.id}"
        cases.append(TestCaseSpec(
            operation_key=seq.target, category=TestCategory.MULTI_STEP, rule=rule,
            name=f"{seq.target} [multi_step] {rule}"[:255],
            request=steps[-1].request, steps=steps, expected=steps[-1].expected,
            partitions=list(dict.fromkeys(partitions)),
        ))
    return cases


__all__ = [
    "MAX_BOUNDARY_CASES", "boundary_cases", "client_error_expected",
    "multi_step_cases", "negative_cases", "positive_cases", "positive_request",
    "success_expected",
]
