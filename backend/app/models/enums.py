"""Domain enumerations, stored as VARCHAR + CHECK constraint (non-native enums)."""

from enum import StrEnum

import sqlalchemy as sa


class AuthType(StrEnum):
    """Target-API authentication type (FR4.4)."""

    NONE = "none"
    BEARER = "bearer"
    API_KEY = "api_key"
    BASIC = "basic"


class AuthLocation(StrEnum):
    """Where an API key is sent (FR4.4)."""

    HEADER = "header"
    QUERY = "query"


class SpecFormat(StrEnum):
    """Detected specification format (FR4.1, SI-4.1)."""

    OPENAPI3 = "openapi3"
    SWAGGER2 = "swagger2"
    UNKNOWN = "unknown"


class ParamLocation(StrEnum):
    """Parameter location; also used for a dependency's consumer location."""

    PATH = "path"
    QUERY = "query"
    HEADER = "header"
    COOKIE = "cookie"
    BODY = "body"


class DependencyKind(StrEnum):
    """Kind of producer-consumer dependency (FR5.1)."""

    DATA = "data"
    AUTH = "auth"


class SessionStatus(StrEnum):
    """Lifecycle status of a test session (FR6.x)."""

    READY = "ready"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TestCategory(StrEnum):
    """Test-case category (FR6.3)."""

    __test__ = False  # not a pytest test class

    POSITIVE = "positive"
    NEGATIVE = "negative"
    BOUNDARY = "boundary"
    MULTI_STEP = "multi_step"


class Verdict(StrEnum):
    """Execution verdict (FR7.2)."""

    PASS = "PASS"
    FAIL = "FAIL"
    NO_RESPONSE = "NO_RESPONSE"


class OutcomeLabel(StrEnum):
    """Dataset label: response status class (FR17.5, Module 10)."""

    S2XX = "2xx"
    S4XX = "4xx"
    S5XX = "5xx"


def enum_column_type(enum_cls: type[StrEnum], name: str) -> sa.Enum:
    """Return a non-native SQLAlchemy Enum (VARCHAR + named CHECK) storing the enum values."""
    return sa.Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )
