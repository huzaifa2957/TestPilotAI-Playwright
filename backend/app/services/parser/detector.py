"""Detect the specification format (FR4.1, SI-4.1)."""

from typing import Any

from app.models.enums import SpecFormat


def detect_format(doc: dict[str, Any]) -> SpecFormat:
    """Return OPENAPI3 (openapi 3.0.x/3.1.x), SWAGGER2 (swagger "2.0") or UNKNOWN."""
    openapi = doc.get("openapi")
    if isinstance(openapi, str) and openapi.startswith(("3.0", "3.1")):
        return SpecFormat.OPENAPI3
    if str(doc.get("swagger")) == "2.0":
        return SpecFormat.SWAGGER2
    return SpecFormat.UNKNOWN


def is_openapi31(doc: dict[str, Any]) -> bool:
    """True when the document declares OpenAPI 3.1.x."""
    return str(doc.get("openapi", "")).startswith("3.1")
