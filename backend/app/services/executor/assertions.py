"""Assertions of one executed request: status and response schema (FR7.2, FR7.3, FR17.5).

The response body is validated with jsonschema (Draft 4, like OpenAPI 3.0) against the
documented schema of the *actual* status code. OpenAPI ``nullable`` is converted to JSON
Schema first. Each assertion is a comparison row ``{assertion, expected, actual, passed,
message}`` shown in the result detail (FR7.3). Pure.
"""

from typing import Any

from jsonschema import Draft4Validator

from app.services.executor.verdict import expected_label, status_matches
from app.services.generator.models import ExpectedSpec
from app.services.parser.normalizer import NormalizedOperation

#: Keywords whose values are schemas (or lists / maps of schemas).
_SCHEMA_KEYS = ("items", "additionalProperties", "not")
_SCHEMA_LIST_KEYS = ("allOf", "oneOf", "anyOf")
_SCHEMA_MAP_KEYS = ("properties", "patternProperties")


def to_json_schema(schema: Any) -> Any:
    """Copy of an OpenAPI schema with ``nullable: true`` turned into a ``"null"`` type."""
    if isinstance(schema, list):
        return [to_json_schema(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key in _SCHEMA_KEYS and isinstance(value, dict):
            out[key] = to_json_schema(value)
        elif key in _SCHEMA_LIST_KEYS and isinstance(value, list):
            out[key] = [to_json_schema(v) for v in value]
        elif key in _SCHEMA_MAP_KEYS and isinstance(value, dict):
            out[key] = {k: to_json_schema(v) for k, v in value.items()}
        elif key != "nullable":
            out[key] = value
    if schema.get("nullable") is True:
        t = out.get("type")
        if isinstance(t, str):
            out["type"] = [t, "null"]
        elif isinstance(t, list) and "null" not in t:
            out["type"] = [*t, "null"]
        if isinstance(out.get("enum"), list) and None not in out["enum"]:
            out["enum"] = [*out["enum"], None]
        for key in _SCHEMA_LIST_KEYS:
            if key in out:
                out[key] = [*out[key], {"type": "null"}]
    return out


def response_schema_for(op: NormalizedOperation, status: int) -> dict[str, Any] | None:
    """Documented response schema for ``status``: exact code, then ``NXX``, then ``default``."""
    for code in (str(status), f"{status // 100}XX", f"{status // 100}xx", "default"):
        response = op.responses.get(code)
        if response is not None:
            return response.schema_
    return None


def _row(assertion: str, expected: Any, actual: Any, passed: bool, message: str) -> dict:
    return {
        "assertion": assertion, "expected": expected, "actual": actual,
        "passed": passed, "message": message,
    }


def evaluate(
    expected: ExpectedSpec, op: NormalizedOperation, status: int, body: Any, body_is_json: bool,
) -> tuple[list[dict[str, Any]], bool | None]:
    """Status assertion plus (when ``expected.check_schema``) the response-schema assertion.

    Returns ``(rows, schema_ok)``. ``schema_ok`` is ``None`` when the schema was not checked
    (not requested, or no schema documented for the actual status).
    """
    matched = status_matches(expected, status)
    rows = [_row(
        "status", expected_label(expected), status, matched,
        "status matches the expectation" if matched
        else f"expected {expected_label(expected)}, got {status}",
    )]
    if not expected.check_schema:
        return rows, None
    schema = response_schema_for(op, status)
    if not schema:
        return rows, None
    target = f"schema of {status}"
    if not body_is_json:
        rows.append(_row("response_schema", target, "not JSON", False,
                         "response body is not valid JSON"))
        return rows, False
    validator = Draft4Validator(to_json_schema(schema))
    errors = sorted(validator.iter_errors(body), key=lambda e: list(e.absolute_path))
    if not errors:
        rows.append(_row("response_schema", target, "valid", True,
                         "response body matches the documented schema"))
        return rows, True
    first = errors[0]
    where = "/".join(str(p) for p in first.absolute_path) or "(root)"
    rows.append(_row(
        "response_schema", target, f"{len(errors)} error(s)", False, f"{where}: {first.message}",
    ))
    return rows, False
