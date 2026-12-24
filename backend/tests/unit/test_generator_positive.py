"""ATC-24 [FR6.3, FR6.4]: positive schema-rule cases are valid against the spec.

For the demo spec and Petstore v3: exactly one positive case per operation; the body
validates against the request schema; every required parameter is present and every
parameter value satisfies its schema (min/max, length, enum); the same seed gives identical
output and another seed still gives valid cases.
"""

from functools import cache
from pathlib import Path

import pytest
from jsonschema import Draft4Validator

from app.models.enums import TestCategory
from app.services.generator.models import TestCaseSpec
from app.services.generator.service import generate
from app.services.parser.normalizer import NormalizedSpec
from app.services.parser.pipeline import parse_specification
from app.services.partitions import operation_fields
from tests.conftest import DEMO_API_DIR, FIXTURES_DIR

SPECS: dict[str, Path] = {
    "demo": DEMO_API_DIR / "openapi.yaml",
    "petstore_v3": FIXTURES_DIR / "petstore_v3.json",
}
_CONTAINERS = {"path": "path_params", "query": "query", "header": "headers"}


@cache
def _spec(name: str) -> NormalizedSpec:
    path = SPECS[name]
    result = parse_specification(path.name, path.read_bytes())
    assert result.normalized is not None
    return result.normalized


def _assert_valid(spec: NormalizedSpec, cases: list[TestCaseSpec]) -> None:
    positives = [c for c in cases if c.category is TestCategory.POSITIVE]
    by_op = {c.operation_key: c for c in positives}
    assert len(positives) == len(by_op) == len(spec.operations), "one positive per operation"
    for op in spec.operations:
        case = by_op[op.key]
        assert case.strategy == "schema_rules"
        assert case.expected.check_schema is True
        assert all(200 <= code < 300 for code in case.expected.status_codes or [])
        assert case.request.use_auth is True
        if op.request_body_schema:
            errors = list(Draft4Validator(op.request_body_schema).iter_errors(case.request.body))
            assert not errors, f"{op.key}: {[e.message for e in errors]}"
        for p in op.parameters:
            container = getattr(case.request, _CONTAINERS[p.location])
            if p.required:
                assert p.name in container, f"{op.key}: required {p.name} missing"
            if p.name in container and p.schema_:
                assert Draft4Validator(p.schema_).is_valid(container[p.name]), (
                    f"{op.key}: {p.name}={container[p.name]!r} violates {p.schema_}"
                )
        if operation_fields(op):
            assert case.partitions, "positive cases are tagged with partitions"
        assert all(k.startswith(f"{op.key}|") for k in case.partitions)
        assert not any(k.endswith(("|missing", "|invalid_type", "|invalid_enum"))
                       for k in case.partitions)


@pytest.mark.fr("FR6.3", "FR6.4")
@pytest.mark.parametrize("spec_name", sorted(SPECS))
def test_ATC_24_positive_cases_are_schema_valid(spec_name: str) -> None:
    spec = _spec(spec_name)
    first = generate(spec, categories=["positive"], strategies={"schema_rules": True}, seed=0)
    _assert_valid(spec, first)

    again = generate(spec, categories=["positive"], strategies={"schema_rules": True}, seed=0)
    assert [c.model_dump() for c in again] == [c.model_dump() for c in first], "deterministic"

    other = generate(spec, categories=["positive"], strategies=["schema_rules"], seed=1)
    _assert_valid(spec, other)
    assert [c.operation_key for c in other] == [c.operation_key for c in first]

    if spec_name == "demo":
        # example/default are preferred: the documented examples are used verbatim.
        books = next(c for c in first if c.operation_key == "POST /books")
        assert books.request.body == {
            "title": "Deep Field", "author": "Ana Diaz", "price": 15.5, "genre": "fiction",
            "stock": 10,
        }
        get_book = next(c for c in first if c.operation_key == "GET /books/{bookId}")
        assert get_book.request.path_params == {"bookId": 1}
