"""ATC-27 [FR7.2]: verdict decision table for ``decide_verdict`` (the single verdict rule)."""

import pytest

from app.models.enums import Verdict
from app.services.executor.verdict import decide_verdict
from app.services.generator.models import ExpectedSpec


def _codes(*codes: int) -> ExpectedSpec:
    return ExpectedSpec(status_codes=list(codes), check_schema=True)


@pytest.mark.fr("FR7.2")
@pytest.mark.parametrize(
    ("expected", "actual", "schema_ok", "timed_out", "verdict", "reason"),
    [
        (_codes(201), 201, True, False, Verdict.PASS, "ok"),
        (_codes(201), 200, None, False, Verdict.FAIL, "unexpected_status"),       # BUG-03 shape
        (_codes(200), 200, False, False, Verdict.FAIL, "schema_violation"),       # BUG-04
        (_codes(400, 422), 422, None, False, Verdict.PASS, "ok"),                 # expected 4xx
        (_codes(404), 404, None, False, Verdict.PASS, "ok"),
        (_codes(422), 201, True, False, Verdict.FAIL, "accepted_invalid_input"),
        (_codes(404), 200, True, False, Verdict.FAIL, "accepted_invalid_input"),  # BUG-02
        (_codes(422), 500, None, False, Verdict.FAIL, "server_error"),            # BUG-01
        (_codes(201), 500, None, False, Verdict.FAIL, "server_error"),            # BUG-05
        (_codes(200), None, None, True, Verdict.NO_RESPONSE, "no_response"),      # REL-6
        (ExpectedSpec(status_class="4xx"), 409, None, False, Verdict.PASS, "ok"),
    ],
    ids=[
        "201_ok", "201_got_200", "schema_invalid", "4xx_expected_422", "404_ok",
        "422_got_201", "404_got_200", "422_got_500", "201_got_500", "timeout", "class_4xx_409",
    ],
)
def test_ATC_27_verdict_decision_table(
    expected: ExpectedSpec, actual: int | None, schema_ok: bool | None, timed_out: bool,
    verdict: Verdict, reason: str,
) -> None:
    """The verdict comes from the assertion, not the status class (FR7.2)."""
    assert decide_verdict(expected, actual, schema_ok, timed_out) == (verdict, reason)
