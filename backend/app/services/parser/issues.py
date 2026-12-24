"""Validation issue type shared by the parser pipeline (FR4.2, FR17.1)."""

from dataclasses import asdict, dataclass

#: Location used for problems that concern the uploaded file itself.
LOC_FILE = "file"
#: Location used for problems at the root of the document.
LOC_ROOT = "(root)"


@dataclass(frozen=True)
class ValidationIssue:
    """One validation error: a human-readable message and where it happened."""

    message: str
    location: str

    def to_dict(self) -> dict[str, str]:
        """Return the issue as a plain dict (stored in ``specifications.errors``)."""
        return asdict(self)


class SpecError(Exception):
    """Raised by a pipeline stage when the specification cannot be used (FR4.2)."""

    def __init__(self, issues: list[ValidationIssue]) -> None:
        super().__init__("; ".join(f"{i.location}: {i.message}" for i in issues))
        self.issues = issues


def json_path(parts: list[str | int] | tuple[str | int, ...]) -> str:
    """Join path parts into a dotted JSON path, e.g. ``paths./books.post.responses``."""
    return ".".join(str(p) for p in parts) if parts else LOC_ROOT
