"""Structural validation with openapi-spec-validator (FR4.2, FR17.1)."""

from typing import Any

from openapi_spec_validator import (
    OpenAPIV2SpecValidator,
    OpenAPIV30SpecValidator,
    OpenAPIV31SpecValidator,
)

from app.models.enums import SpecFormat
from app.services.parser.detector import is_openapi31
from app.services.parser.issues import LOC_ROOT, ValidationIssue, json_path


def validate_document(doc: dict[str, Any], fmt: SpecFormat) -> list[ValidationIssue]:
    """Return ALL validation errors of ``doc`` (empty list = valid).

    Each error's location is the dotted JSON path of the failing node, e.g.
    ``paths./books.post.responses``; ``(root)`` for the document root.
    """
    if fmt is SpecFormat.SWAGGER2:
        validator_cls: type = OpenAPIV2SpecValidator
    elif is_openapi31(doc):
        validator_cls = OpenAPIV31SpecValidator
    else:
        validator_cls = OpenAPIV30SpecValidator
    issues: list[ValidationIssue] = []
    try:
        for error in validator_cls(doc).iter_errors():
            path = list(getattr(error, "absolute_path", []) or [])
            issues.append(ValidationIssue(str(error.message), json_path(path)))
    except Exception as exc:  # noqa: BLE001 - a library failure must never become a 500
        # Some validators raise on deeply malformed input after yielding the real errors;
        # keep those and add a generic issue only when nothing was collected.
        if not issues:
            issues.append(
                ValidationIssue(f"Specification could not be validated: {exc}", LOC_ROOT)
            )
    return issues
