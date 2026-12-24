"""Value partitions of operation inputs (FR6.3 test design; reused by coverage, FR10.x).

A *field* is a path/query/header parameter or a top-level request-body property. Each field
has a list of value partitions derived from its schema only:

- enum -> each value + ``invalid_enum``
- boolean -> ``true``, ``false``
- integer/number with minimum/maximum -> ``valid`` + ``below_min`` / ``above_max`` (only the
  ones that exist)
- string with minLength >= 1 / maxLength -> ``valid`` + ``too_short`` / ``too_long`` (only the
  ones that exist)
- any other type -> ``valid``, ``invalid_type``
- required fields also get ``missing``; path parameters never do (a path segment cannot be
  omitted, so the partition could never be exercised; DECISIONS.md, Prompt 09).

Partition keys look like ``"POST /books|body.title|too_short"``. Pure functions, no I/O.
"""

import math
from dataclasses import dataclass
from typing import Any

from app.services.parser.normalizer import NormalizedOperation

PARAM_LOCATIONS: tuple[str, ...] = ("path", "query", "header")
BODY = "body"
MISSING = "missing"
INVALID_TYPE = "invalid_type"
INVALID_ENUM = "invalid_enum"


@dataclass(frozen=True)
class Field:
    """One input of an operation: a parameter or a top-level body property."""

    location: str  # path | query | header | body
    name: str
    schema: dict[str, Any]
    required: bool

    @property
    def label(self) -> str:
        """``body.title`` / ``query.limit`` / ``path.bookId``."""
        return f"{self.location}.{self.name}"


# --- Schema helpers -----------------------------------------------------------------------


def flatten_schema(schema: Any) -> dict[str, Any]:
    """Merge ``allOf`` parts and take the first ``oneOf`` / ``anyOf`` option (shallow)."""
    if not isinstance(schema, dict):
        return {}
    result = {k: v for k, v in schema.items() if k not in ("allOf", "oneOf", "anyOf")}
    for part in schema.get("allOf") or []:
        sub = flatten_schema(part)
        props = {**(result.get("properties") or {}), **(sub.get("properties") or {})}
        required = [*(result.get("required") or []), *(sub.get("required") or [])]
        result = {**sub, **result}
        if props:
            result["properties"] = props
        if required:
            result["required"] = list(dict.fromkeys(required))
    for key in ("oneOf", "anyOf"):
        options = schema.get(key) or []
        if options and "type" not in result and "properties" not in result:
            result = {**flatten_schema(options[0]), **result}
    return result


def schema_type(schema: dict[str, Any]) -> str | None:
    """The schema's JSON type (first non-null of a 3.1 type list), inferred when absent."""
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), None)
    if isinstance(t, str):
        return t
    if "properties" in schema:
        return "object"
    if "items" in schema:
        return "array"
    enum = schema.get("enum")
    if enum:
        first = enum[0]
        if isinstance(first, bool):
            return "boolean"
        if isinstance(first, int):
            return "integer"
        if isinstance(first, float):
            return "number"
        if isinstance(first, str):
            return "string"
    return None


def numeric_limits(schema: dict[str, Any]) -> tuple[float | None, bool, float | None, bool]:
    """``(low, low_exclusive, high, high_exclusive)`` for OAS 3.0 (bool) and 3.1 (number)."""
    low, high = schema.get("minimum"), schema.get("maximum")
    low_ex = high_ex = False
    ex_min, ex_max = schema.get("exclusiveMinimum"), schema.get("exclusiveMaximum")
    if isinstance(ex_min, bool):
        low_ex = ex_min and low is not None
    elif isinstance(ex_min, int | float):
        low, low_ex = ex_min, True
    if isinstance(ex_max, bool):
        high_ex = ex_max and high is not None
    elif isinstance(ex_max, int | float):
        high, high_ex = ex_max, True
    low = low if isinstance(low, int | float) and not isinstance(low, bool) else None
    high = high if isinstance(high, int | float) and not isinstance(high, bool) else None
    return low, bool(low_ex and low is not None), high, bool(high_ex and high is not None)


def is_number(value: Any) -> bool:
    """True for int/float values (bool excluded)."""
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(
        value
    )


def enum_label(value: Any) -> str:
    """Partition name of an enum value (``True`` -> ``true``)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


# --- Fields of an operation ---------------------------------------------------------------


def operation_fields(op: NormalizedOperation) -> list[Field]:
    """Parameters (spec order, path/query/header only) then top-level body properties.

    Body properties come from an object request-body schema; ``readOnly`` ones are skipped.
    """
    fields = [
        Field(p.location, p.name, flatten_schema(p.schema_ or {}), bool(p.required))
        for p in op.parameters
        if p.location in PARAM_LOCATIONS
    ]
    body = flatten_schema(op.request_body_schema or {})
    if schema_type(body) == "object":
        required = set(body.get("required") or [])
        for name, prop in (body.get("properties") or {}).items():
            prop_schema = flatten_schema(prop)
            if prop_schema.get("readOnly"):
                continue
            fields.append(Field(BODY, name, prop_schema, name in required))
    return fields


def field_partitions(field: Field) -> list[str]:
    """The value partitions of one field (see module docstring)."""
    schema = field.schema
    parts: list[str]
    t = schema_type(schema)
    if schema.get("enum"):
        parts = [enum_label(v) for v in schema["enum"]] + [INVALID_ENUM]
    elif t == "boolean":
        parts = ["true", "false"]
    elif t in ("integer", "number") and (
        numeric_limits(schema)[0] is not None or numeric_limits(schema)[2] is not None
    ):
        low, _, high, _ = numeric_limits(schema)
        parts = ["valid"] + (["below_min"] if low is not None else []) + (
            ["above_max"] if high is not None else []
        )
    elif t == "string" and (
        int(schema.get("minLength") or 0) >= 1 or schema.get("maxLength") is not None
    ):
        parts = ["valid"]
        if int(schema.get("minLength") or 0) >= 1:
            parts.append("too_short")
        if schema.get("maxLength") is not None:
            parts.append("too_long")
    else:
        parts = ["valid", INVALID_TYPE]
    if field.required and field.location != "path":
        parts.append(MISSING)
    return parts


def _matches_type(t: str | None, value: Any) -> bool:
    if t is None:
        return True
    return {
        "integer": lambda v: is_number(v) and float(v).is_integer(),
        "number": is_number,
        "string": lambda v: isinstance(v, str),
        "boolean": lambda v: isinstance(v, bool),
        "array": lambda v: isinstance(v, list),
        "object": lambda v: isinstance(v, dict),
    }.get(t, lambda v: True)(value)


def classify(field: Field, value: Any) -> str | None:
    """Partition name that ``value`` falls into, or ``None`` when no partition of the field fits."""
    schema = field.schema
    t = schema_type(schema)
    part: str
    if schema.get("enum"):
        part = enum_label(value) if value in schema["enum"] else INVALID_ENUM
    elif t == "boolean":
        part = enum_label(value) if isinstance(value, bool) else INVALID_TYPE
    elif t in ("integer", "number"):
        if not _matches_type(t, value):
            part = INVALID_TYPE
        else:
            low, low_ex, high, high_ex = numeric_limits(schema)
            if low is not None and (value < low or (low_ex and value == low)):
                part = "below_min"
            elif high is not None and (value > high or (high_ex and value == high)):
                part = "above_max"
            else:
                part = "valid"
    elif t == "string":
        if not isinstance(value, str):
            part = INVALID_TYPE
        elif len(value) < int(schema.get("minLength") or 0):
            part = "too_short"
        elif schema.get("maxLength") is not None and len(value) > int(schema["maxLength"]):
            part = "too_long"
        else:
            part = "valid"
    else:
        part = "valid" if _matches_type(t, value) else INVALID_TYPE
    return part if part in field_partitions(field) else None


# --- Keys ---------------------------------------------------------------------------------


def partition_key(operation_key: str, field: Field, partition: str) -> str:
    """``"POST /books|body.title|too_short"``."""
    return f"{operation_key}|{field.label}|{partition}"


def operation_partitions(op: NormalizedOperation) -> list[str]:
    """Every partition key of an operation, in field order (coverage universe, FR10.x)."""
    return [
        partition_key(op.key, f, part) for f in operation_fields(op) for part in field_partitions(f)
    ]


def request_partitions(op: NormalizedOperation, request: Any) -> list[str]:
    """Partition keys exercised by a concrete request (``RequestSpec``-like object).

    Each present field is classified; each omitted required field counts as ``missing``.
    """
    containers: dict[str, Any] = {
        "path": request.path_params, "query": request.query, "header": request.headers,
        BODY: request.body if isinstance(request.body, dict) else None,
    }
    keys: list[str] = []
    for f in operation_fields(op):
        container = containers[f.location]
        if container is None:
            continue
        if f.name in container:
            part = classify(f, container[f.name])
        else:
            part = MISSING if f.required and f.location != "path" else None
        if part is not None:
            keys.append(partition_key(op.key, f, part))
    return keys
