"""The single verdict rule of the executor (FR7.2, FR17.5, REL-6).

FR7.2 rule: the verdict is decided by the assertion, not by the HTTP status class; an
expected 4xx rejection counts as passed. A timeout is never recorded as a fault (REL-6).
Pure functions only; every verdict in the system comes from :func:`decide_verdict`.
"""

from app.models.enums import Verdict
from app.services.generator.models import ExpectedSpec

OK = "ok"
NO_RESPONSE = "no_response"
SERVER_ERROR = "server_error"
SCHEMA_VIOLATION = "schema_violation"
ACCEPTED_INVALID_INPUT = "accepted_invalid_input"
UNEXPECTED_STATUS = "unexpected_status"
PREREQUISITE_FAILED = "prerequisite_failed"


def status_class(status: int) -> str:
    """``201`` -> ``"2xx"``."""
    return f"{status // 100}xx"


def status_matches(expected: ExpectedSpec, status: int) -> bool:
    """True when ``status`` is one of the expected codes or in the expected class.

    With neither codes nor a class, any 2xx matches.
    """
    if expected.status_codes:
        return status in expected.status_codes
    if expected.status_class:
        return status_class(status) == expected.status_class.lower()
    return 200 <= status < 300


def expects_client_error(expected: ExpectedSpec) -> bool:
    """True when the expectation is a 4xx rejection (all codes 4xx, or class ``4xx``)."""
    if expected.status_codes:
        return all(400 <= c < 500 for c in expected.status_codes)
    return (expected.status_class or "").lower() == "4xx"


def expected_label(expected: ExpectedSpec) -> str:
    """Human-readable expectation: ``"201"``, ``"400|422"`` or ``"4xx"``."""
    if expected.status_codes:
        return "|".join(str(c) for c in expected.status_codes)
    return (expected.status_class or "2xx").lower()


def decide_verdict(
    expected: ExpectedSpec, actual_status: int | None, schema_ok: bool | None, timed_out: bool,
) -> tuple[Verdict, str]:
    """Return ``(verdict, reason)`` for one executed request (FR7.2).

    - timed out (or no status at all) -> NO_RESPONSE / no_response (REL-6)
    - actual 5xx -> FAIL / server_error
    - actual matches the expectation: schema_ok False -> FAIL / schema_violation,
      otherwise (True or not checked = None) -> PASS / ok
    - 4xx expected but 2xx returned -> FAIL / accepted_invalid_input
    - any other mismatch -> FAIL / unexpected_status
    """
    if timed_out or actual_status is None:
        return Verdict.NO_RESPONSE, NO_RESPONSE
    if 500 <= actual_status < 600:
        return Verdict.FAIL, SERVER_ERROR
    if status_matches(expected, actual_status):
        if schema_ok is False:
            return Verdict.FAIL, SCHEMA_VIOLATION
        return Verdict.PASS, OK
    if expects_client_error(expected) and 200 <= actual_status < 300:
        return Verdict.FAIL, ACCEPTED_INVALID_INPUT
    return Verdict.FAIL, UNEXPECTED_STATUS
