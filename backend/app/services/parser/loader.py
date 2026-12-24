"""Load an uploaded specification file into a dict (FR4.1, CON-5)."""

import json
from pathlib import PurePath
from typing import Any

import yaml

from app.services.parser.issues import LOC_FILE, LOC_ROOT, SpecError, ValidationIssue

#: FR4.1 / CON-5: accepted file extensions.
ALLOWED_EXTENSIONS: tuple[str, ...] = (".yaml", ".yml", ".json")
#: Maximum accepted upload size (5 MB).
MAX_SPEC_BYTES = 5 * 1024 * 1024

NOT_OPENAPI = "Not an OpenAPI/Swagger document"


def _fail(message: str, location: str = LOC_FILE) -> SpecError:
    return SpecError([ValidationIssue(message, location)])


def check_file(filename: str, content: bytes) -> str:
    """Check extension, size and encoding; return the decoded text.

    Raises:
        SpecError: wrong extension, empty, larger than 5 MB or not UTF-8.
    """
    suffix = PurePath(filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise _fail(f"Unsupported file type; accepted: {', '.join(ALLOWED_EXTENSIONS)}")
    if len(content) > MAX_SPEC_BYTES:
        raise _fail(f"File is larger than {MAX_SPEC_BYTES // (1024 * 1024)} MB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise _fail("File is not valid UTF-8 text") from None
    if not text.strip():
        raise _fail("File is empty")
    return text


def load_document(filename: str, content: bytes) -> dict[str, Any]:
    """Parse a .yaml/.yml/.json upload into a dict (FR4.1).

    Syntax errors are reported with a ``"line X, column Y"`` location (1-based).

    Raises:
        SpecError: on any file, syntax or root-type problem.
    """
    text = check_file(filename, content)
    if PurePath(filename).suffix.lower() == ".json":
        try:
            doc = json.loads(text)
        except json.JSONDecodeError as exc:
            raise _fail(f"Invalid JSON: {exc.msg}", f"line {exc.lineno}, column {exc.colno}")
    else:
        try:
            doc = yaml.safe_load(text)
        except yaml.MarkedYAMLError as exc:
            mark = exc.problem_mark or exc.context_mark
            location = f"line {mark.line + 1}, column {mark.column + 1}" if mark else LOC_FILE
            raise _fail(f"Invalid YAML: {exc.problem or exc}", location) from None
        except yaml.YAMLError as exc:
            raise _fail(f"Invalid YAML: {exc}") from None
    if not isinstance(doc, dict):
        raise _fail(NOT_OPENAPI, LOC_ROOT)
    return doc
