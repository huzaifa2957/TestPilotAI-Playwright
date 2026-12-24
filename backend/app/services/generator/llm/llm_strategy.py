"""LLM-assisted test generation strategy ``"llm"`` (FR6.4, SI-1.1).

For every operation in scope a compact prompt (operation key, parameter schemas, request
body schema, documented responses) asks the LLM for up to
:data:`MAX_LLM_CASES_PER_OPERATION` JSON test inputs, each labelled ``positive`` or
``negative`` with an expected status. The answer is parsed **strictly** and validated
against the operation schema before use. An item is dropped when it:

- is not a JSON object, or the whole answer is not valid JSON / has no ``cases`` list;
- has an unknown key, or a category other than positive/negative, or a category the
  session did not select;
- has a non-integer ``expected_status``, or one that contradicts its label
  (positive -> 2xx, negative -> 4xx);
- references an unknown field: a parameter not declared for its location, or a top-level
  body property not in the body schema (or any body when the operation has none);
- is positive but a value violates its schema (JSON Schema draft 4, as ATC-24).

Missing path parameters are filled with schema-valid values (a path segment cannot be
omitted). The expected outcome comes from the **spec**, not the model: positive ->
documented 2xx (response schema checked), negative -> documented 400/404/422 (same as the
schema rules). Only :meth:`LLMProvider.generate` does I/O; :class:`LLMError` propagates.
"""

import json
import random
from collections.abc import Iterable
from typing import Any

from jsonschema import Draft4Validator

from app.models.enums import TestCategory
from app.services.generator.llm.provider import LLMProvider
from app.services.generator.models import RequestSpec, TestCaseSpec
from app.services.generator.rules import client_error_expected, success_expected
from app.services.generator.values import ValueFactory
from app.services.parser.normalizer import NormalizedOperation, NormalizedSpec
from app.services.partitions import (
    BODY,
    flatten_schema,
    operation_fields,
    request_partitions,
    schema_type,
)

LLM = "llm"
MAX_LLM_CASES_PER_OPERATION = 5
LLM_CATEGORIES: tuple[TestCategory, ...] = (TestCategory.POSITIVE, TestCategory.NEGATIVE)

_CONTAINERS: dict[str, str] = {"path_params": "path", "query": "query", "headers": "header"}
_ITEM_KEYS = frozenset({"category", "name", "expected_status", "body", *_CONTAINERS})


# --- Prompt -------------------------------------------------------------------------------


def build_prompt(op: NormalizedOperation, n: int = MAX_LLM_CASES_PER_OPERATION) -> str:
    """Compact generation prompt for one operation (SI-1.1). Contains no credentials."""
    context = {
        "operation": op.key,
        "summary": op.summary,
        "parameters": [
            {"name": p.name, "in": p.location, "required": p.required, "schema": p.schema_}
            for p in op.parameters
        ],
        "request_body_schema": op.request_body_schema,
        "responses": {code: r.description for code, r in op.responses.items()},
    }
    return (
        "You generate REST API test inputs. For the operation below, propose up to "
        f"{n} test cases as JSON only, no prose, in exactly this shape:\n"
        '{"cases": [{"category": "positive" | "negative", "name": "<short name>", '
        '"path_params": {}, "query": {}, "headers": {}, "body": <JSON or null>, '
        '"expected_status": <int>}]}\n'
        "Rules: positive = every value valid against its schema, expected 2xx; negative = "
        "exactly one invalid or missing value, expected 4xx. Use only the parameter names and "
        "body properties defined below. Do not include authentication headers.\n"
        f"Operation:\n{json.dumps(context, separators=(',', ':'), default=str)}"
    )


# --- Parsing / validation -----------------------------------------------------------------


def _valid(schema: dict[str, Any] | None, value: Any) -> bool:
    if not schema:
        return True
    try:
        return bool(Draft4Validator(schema).is_valid(value))
    except Exception:  # noqa: BLE001 - malformed schema keywords: cannot prove validity
        return False


def _request_from_item(
    op: NormalizedOperation, item: dict[str, Any], positive: bool, factory: ValueFactory,
) -> RequestSpec | None:
    """Build the request of one item, or ``None`` when it fails a validation rule."""
    declared = {(p.location, p.name): p for p in op.parameters}
    request = RequestSpec()
    for container, location in _CONTAINERS.items():
        values = item.get(container) or {}
        if not isinstance(values, dict):
            return None
        for name, value in values.items():
            param = declared.get((location, name))
            if param is None:  # unknown field
                return None
            if positive and not _valid(param.schema_, value):
                return None
            getattr(request, container)[name] = value
    for (location, name), param in declared.items():
        if location == "path" and name not in request.path_params:
            request.path_params[name] = factory.value(param.schema_ or {"type": "string"})
        elif (
            positive and param.required and location in ("query", "header")
            and name not in getattr(request, "query" if location == "query" else "headers")
        ):
            return None  # a positive case needs every required parameter

    body = item.get("body")
    if body is not None:
        if not op.request_body_schema:
            return None  # the operation takes no body
        schema = flatten_schema(op.request_body_schema)
        if schema_type(schema) == "object":
            if not isinstance(body, dict):
                if positive:
                    return None
            else:
                known = {f.name for f in operation_fields(op) if f.location == BODY}
                if set(body) - known:
                    return None
        if positive and not _valid(op.request_body_schema, body):
            return None
        request.body = body
    elif positive and op.request_body_schema:
        return None  # a positive case needs a valid body
    return request


def parse_llm_cases(
    op: NormalizedOperation, text: str, categories: Iterable[str | TestCategory],
    factory: ValueFactory,
) -> list[TestCaseSpec]:
    """Strictly parse an LLM answer into at most 5 validated ``llm`` cases (FR6.4)."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return []
    items = data.get("cases") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    allowed = {TestCategory(c) for c in categories} & set(LLM_CATEGORIES)
    cases: list[TestCaseSpec] = []
    for index, item in enumerate(items):
        if len(cases) >= MAX_LLM_CASES_PER_OPERATION:
            break
        if not isinstance(item, dict) or set(item) - _ITEM_KEYS:
            continue
        try:
            category = TestCategory(item.get("category"))
        except ValueError:
            continue
        if category not in allowed:
            continue
        status = item.get("expected_status")
        if isinstance(status, bool) or not isinstance(status, int):
            continue
        positive = category is TestCategory.POSITIVE
        if not (200 <= status < 300 if positive else 400 <= status < 500):
            continue
        request = _request_from_item(op, item, positive, factory)
        if request is None:
            continue
        label = str(item.get("name") or f"case {index + 1}")[:120]
        cases.append(TestCaseSpec(
            operation_key=op.key, category=category, rule=f"llm:{index + 1}",
            name=f"{op.key} [{category.value}] llm: {label}"[:255],
            request=request,
            expected=success_expected(op) if positive else client_error_expected(op),
            partitions=request_partitions(op, request), strategy=LLM,
        ))
    return cases


# --- Entry point --------------------------------------------------------------------------


def generate_llm_cases(
    spec: NormalizedSpec, operations_scope: Iterable[str], categories: Iterable[str | TestCategory],
    provider: LLMProvider, seed: int = 0,
) -> list[TestCaseSpec]:
    """One LLM call per in-scope operation (spec order); validated ``llm`` cases (FR6.4).

    No call is made when neither positive nor negative is selected. ``seed`` only seeds the
    filler values of missing path parameters; LLM answers themselves are not reproducible.
    Raises :class:`~app.services.generator.llm.provider.LLMError` on a provider failure.
    """
    chosen = [TestCategory(c) for c in categories]
    if not set(chosen) & set(LLM_CATEGORIES):
        return []
    scope = set(operations_scope)
    cases: list[TestCaseSpec] = []
    for op in spec.operations:
        if op.key not in scope:
            continue
        text = provider.generate(build_prompt(op))
        factory = ValueFactory(random.Random(f"{seed}:llm:{op.key}"))
        cases.extend(parse_llm_cases(op, text, chosen, factory))
    return cases
