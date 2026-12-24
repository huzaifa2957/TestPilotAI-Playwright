"""Pure business rules for project configuration (FR4.3)."""

from urllib.parse import urlsplit

ALLOWED_SCHEMES = frozenset({"http", "https"})
MAX_BASE_URL_LENGTH = 2048


def normalize_base_url(raw: str) -> str:
    """Validate a target-API base URL and return it without trailing slashes (FR4.3).

    Rule: the base URL must be an absolute HTTP or HTTPS address with a host.

    Raises:
        ValueError: if the URL is empty, too long, contains whitespace, uses another
            scheme, or has no host.
    """
    url = raw.strip()
    if not url:
        raise ValueError("Base URL is required")
    if len(url) > MAX_BASE_URL_LENGTH:
        raise ValueError(f"Base URL must be at most {MAX_BASE_URL_LENGTH} characters")
    if any(ch.isspace() for ch in url):
        raise ValueError("Base URL must not contain whitespace")
    try:
        parts = urlsplit(url)
        _ = parts.port  # raises ValueError for an invalid port
    except ValueError:
        raise ValueError("Base URL is not a valid URL") from None
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise ValueError("Base URL must start with http:// or https://")
    if not parts.hostname:
        raise ValueError("Base URL must include a host")
    return url.rstrip("/")
