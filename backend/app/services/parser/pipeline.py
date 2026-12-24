"""The parse pipeline: load -> detect -> check refs -> validate -> normalise (FR4.2, FR17.1)."""

from dataclasses import dataclass, field

from app.models.enums import SpecFormat
from app.services.parser.detector import detect_format
from app.services.parser.issues import LOC_ROOT, SpecError, ValidationIssue
from app.services.parser.loader import NOT_OPENAPI, load_document
from app.services.parser.normalizer import NormalizedSpec, normalize
from app.services.parser.refs import check_refs
from app.services.parser.validator import validate_document


@dataclass
class ParseResult:
    """Outcome of parsing one upload. ``normalized`` is set only when there are no issues."""

    format: SpecFormat = SpecFormat.UNKNOWN
    issues: list[ValidationIssue] = field(default_factory=list)
    normalized: NormalizedSpec | None = None

    @property
    def is_valid(self) -> bool:
        """True when the specification can be used for testing (FR4.2)."""
        return not self.issues and self.normalized is not None


def parse_specification(filename: str, content: bytes) -> ParseResult:
    """Run the full pipeline; it stops at the first stage that reports errors."""
    try:
        doc = load_document(filename, content)
    except SpecError as exc:
        return ParseResult(issues=exc.issues)
    fmt = detect_format(doc)
    if fmt is SpecFormat.UNKNOWN:
        return ParseResult(issues=[ValidationIssue(NOT_OPENAPI, LOC_ROOT)])
    issues = check_refs(doc)
    if issues:
        return ParseResult(format=fmt, issues=issues)
    issues = validate_document(doc, fmt)
    if issues:
        return ParseResult(format=fmt, issues=issues)
    return ParseResult(format=fmt, normalized=normalize(doc, fmt))
