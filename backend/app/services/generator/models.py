"""Pydantic v2 models of generated test cases (FR6.3, FR6.4)."""

from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import TestCategory
from app.services.odg.sequences import SequenceBinding

SCHEMA_RULES = "schema_rules"


class RequestSpec(BaseModel):
    """The concrete request of a test case or step.

    ``use_auth=False`` tells the executor (Prompt 10) not to attach the project credentials
    (only the ``missing_auth`` rule sets it).
    """

    path_params: dict[str, Any] = Field(default_factory=dict)
    query: dict[str, Any] = Field(default_factory=dict)
    headers: dict[str, Any] = Field(default_factory=dict)
    body: Any | None = None
    use_auth: bool = True


class ExpectedSpec(BaseModel):
    """Expected outcome: explicit status codes, or a status class such as ``"4xx"``."""

    status_codes: list[int] | None = None
    status_class: str | None = None
    check_schema: bool = False


class TestStep(BaseModel):
    """One operation of a multi-step case with the pool bindings of its inputs (FR5.3, FR5.4)."""

    __test__ = False  # not a pytest test class

    operation: str
    request: RequestSpec
    bindings: list[SequenceBinding] = Field(default_factory=list)
    expected: ExpectedSpec


class TestCaseSpec(BaseModel):
    """A generated test case (FR6.3) produced by one strategy (FR6.4)."""

    __test__ = False  # not a pytest test class

    operation_key: str
    category: TestCategory
    rule: str
    name: str
    request: RequestSpec
    steps: list[TestStep] | None = None
    expected: ExpectedSpec
    partitions: list[str] = Field(default_factory=list)
    strategy: str = SCHEMA_RULES
