"""ATC-25 [FR6.3, FR6.4]: negative and boundary schema rules (decision table).

Rows cover POST /books and POST /orders of the demo spec (missing required, wrong type,
string and numeric boundaries), unknown_resource on GET /books/{bookId}, partition tags,
the 12-case boundary cap and the FR6.4 rule "at least one generation strategy must be
enabled" (schema_rules and/or llm; mutation and prioritisation are not available).
"""

from collections.abc import Callable
from functools import cache

import pytest

from app.services.generator.models import ExpectedSpec, TestCaseSpec
from app.services.generator.rules import MAX_BOUNDARY_CASES
from app.services.generator.service import generate
from app.services.parser.normalizer import NormalizedSpec
from app.services.parser.pipeline import parse_specification
from tests.conftest import DEMO_API_DIR

DEMO_SPEC = DEMO_API_DIR / "openapi.yaml"


@cache
def _spec() -> NormalizedSpec:
    result = parse_specification(DEMO_SPEC.name, DEMO_SPEC.read_bytes())
    assert result.normalized is not None
    return result.normalized


@cache
def _cases() -> tuple[TestCaseSpec, ...]:
    return tuple(generate(_spec(), strategies={"schema_rules": True}, seed=0))


def _case(op: str, rule: str) -> TestCaseSpec:
    matches = [c for c in _cases() if c.operation_key == op and c.rule == rule]
    assert len(matches) == 1, f"{op} {rule}: {len(matches)} cases"
    return matches[0]


def _is_2xx(e: ExpectedSpec) -> bool:
    return e.status_class == "2xx" or bool(e.status_codes) and all(
        200 <= c < 300 for c in e.status_codes or []
    )


def _is_4xx(e: ExpectedSpec) -> bool:
    return e.status_class == "4xx" or bool(e.status_codes) and all(
        400 <= c < 500 for c in e.status_codes or []
    )


def _missing_title() -> None:
    case = _case("POST /books", "missing_required:title")
    assert case.category.value == "negative"
    assert "title" not in case.request.body and "author" in case.request.body
    assert _is_4xx(case.expected) and case.expected.status_codes == [422]


def _wrong_type_price() -> None:
    case = _case("POST /books", "wrong_type:price")
    assert isinstance(case.request.body["price"], str)
    assert _is_4xx(case.expected)


def _title_below_min_length() -> None:
    case = _case("POST /books", "below_min_length:title")  # BUG-01 trigger
    assert case.category.value == "boundary"
    assert case.request.body["title"] == ""
    assert _is_4xx(case.expected)


def _quantity(rule: str, value: int, valid: bool) -> Callable[[], None]:
    def check() -> None:
        case = _case("POST /orders", f"{rule}:quantity")
        assert case.category.value == "boundary"
        assert case.request.body["quantity"] == value
        assert case.request.body["bookId"] == 1  # other fields stay valid
        assert (_is_2xx if valid else _is_4xx)(case.expected)
        if valid:
            assert case.expected.status_codes == [201] and case.expected.check_schema
    return check


def _unknown_book() -> None:
    case = _case("GET /books/{bookId}", "unknown_resource:bookId")  # BUG-02 trigger
    assert case.request.path_params["bookId"] == 999999
    assert case.expected.status_codes == [404]


def _partitions_tagged() -> None:
    assert "POST /books|body.title|too_short" in _case(
        "POST /books", "below_min_length:title").partitions
    assert "POST /books|body.title|missing" in _case(
        "POST /books", "missing_required:title").partitions
    assert "POST /orders|body.quantity|above_max" in _case(
        "POST /orders", "above_max:quantity").partitions
    assert "POST /orders|body.quantity|valid" in _case(
        "POST /orders", "at_max:quantity").partitions
    assert "GET /books|query.genre|invalid_enum" in _case(
        "GET /books", "invalid_enum:genre").partitions
    # A wrong-typed value has no partition when the schema defines none (e.g. bounded ints).
    assert all(c.partitions for c in _cases() if not c.rule.startswith("wrong_type"))


def _boundary_cap() -> None:
    per_op: dict[str, int] = {}
    for c in _cases():
        if c.category.value == "boundary":
            per_op[c.operation_key] = per_op.get(c.operation_key, 0) + 1
    assert max(per_op.values()) <= MAX_BOUNDARY_CASES
    assert per_op["POST /books"] == MAX_BOUNDARY_CASES  # 16 candidates, capped


def _missing_auth_and_skips() -> None:
    case = _case("POST /orders", "missing_auth")
    assert case.request.use_auth is False and case.expected.status_codes == [401]
    rules = {(c.operation_key, c.rule) for c in _cases()}
    assert ("POST /auth/login", "missing_auth") not in rules  # not protected
    assert ("POST /books", "unknown_resource:bookId") not in rules  # no path param
    assert not any(r.startswith("missing_required:bookId") for op, r in rules
                   if op == "GET /books/{bookId}")  # path params cannot be omitted


def _strategy_rule() -> None:
    for strategies in ({"schema_rules": False}, {}, [], ["prioritisation"],
                       {"schema_rules": False, "llm": False}, ["llm_assisted"],
                       {"schema_rules": True, "mutation": True}, {"magic": True}):
        with pytest.raises(ValueError):
            generate(_spec(), strategies=strategies)
    # Prompt 18: "llm" alone is a valid selection; the schema-rule generator then adds nothing
    # (the LLM cases come from generator.llm, see ATC-38).
    assert generate(_spec(), strategies={"schema_rules": False, "llm": True}) == []
    with pytest.raises(ValueError):
        generate(_spec(), categories=["fuzzing"])
    with pytest.raises(ValueError):
        generate(_spec(), operations_scope=["GET /nope"])


ROWS: dict[str, Callable[[], None]] = {
    "books_missing_required_title": _missing_title,
    "books_wrong_type_price": _wrong_type_price,
    "books_title_below_min_length_empty": _title_below_min_length,
    "orders_quantity_at_min_1": _quantity("at_min", 1, True),
    "orders_quantity_at_max_100": _quantity("at_max", 100, True),
    "orders_quantity_below_min_0": _quantity("below_min", 0, False),
    "orders_quantity_above_max_101": _quantity("above_max", 101, False),
    "get_book_unknown_resource_404": _unknown_book,
    "partitions_tagged": _partitions_tagged,
    "boundary_cap_12": _boundary_cap,
    "missing_auth_and_skips": _missing_auth_and_skips,
    "strategies_rule_at_least_one": _strategy_rule,
}


@pytest.mark.fr("FR6.3", "FR6.4")
@pytest.mark.parametrize("row", sorted(ROWS))
def test_ATC_25_negative_and_boundary_rules(row: str) -> None:
    ROWS[row]()
