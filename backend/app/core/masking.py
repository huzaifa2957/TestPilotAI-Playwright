"""The single masking utility of TestPilot AI (CON-9, SEC-4, SEC-5).

Every credential or token must pass through this module before it is logged, returned by
the API, stored as evidence or written to the dataset.
"""

from collections.abc import Iterable, Mapping
from typing import Any

MASK = "****"

#: Header names that are always masked (compared lower-case).
SENSITIVE_HEADERS = frozenset(
    {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key"}
)
#: A header is also masked when its name contains one of these fragments.
SENSITIVE_HEADER_FRAGMENTS = ("token", "secret", "key", "auth")
#: Query-parameter / JSON key names that are masked at any depth (compared lower-case).
SENSITIVE_KEYS = frozenset(
    {
        "password",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "api_key",
        "apikey",
        "authorization",
    }
)


def mask_value(value: str) -> str:
    """Mask a secret: ``""`` -> ``""``; up to 8 chars -> ``"****"``; else ``"****"`` + last 4."""
    if not value:
        return ""
    if len(value) <= 8:
        return MASK
    return MASK + value[-4:]


def _mask_any(value: Any) -> Any:
    return mask_value(value) if isinstance(value, str) else MASK


def _lower_set(names: Iterable[str]) -> frozenset[str]:
    return frozenset(n.lower() for n in names)


def _is_sensitive_header(name: str, extra: frozenset[str]) -> bool:
    lower = name.lower()
    return (
        lower in SENSITIVE_HEADERS
        or lower in extra
        or any(fragment in lower for fragment in SENSITIVE_HEADER_FRAGMENTS)
    )


def mask_headers(headers: Mapping[str, Any], extra_names: Iterable[str] = ()) -> dict[str, Any]:
    """Return a copy of ``headers`` with sensitive header values masked (case-insensitive).

    ``extra_names`` adds custom header names to mask, e.g. a project's API-key header.
    """
    extra = _lower_set(extra_names)
    return {
        name: _mask_any(value) if _is_sensitive_header(name, extra) else value
        for name, value in headers.items()
    }


def mask_query(params: Mapping[str, Any], extra_names: Iterable[str] = ()) -> dict[str, Any]:
    """Return a copy of query ``params`` with sensitive keys (plus ``extra_names``) masked."""
    sensitive = SENSITIVE_KEYS | _lower_set(extra_names)
    return {
        name: _mask_any(value) if name.lower() in sensitive else value
        for name, value in params.items()
    }


def mask_mapping(obj: Any) -> Any:
    """Return a deep copy of a JSON-like value with sensitive keys masked at any depth.

    The input is never mutated.
    """
    if isinstance(obj, Mapping):
        return {
            key: _mask_any(value)
            if isinstance(key, str) and key.lower() in SENSITIVE_KEYS
            else mask_mapping(value)
            for key, value in obj.items()
        }
    if isinstance(obj, list | tuple):
        return [mask_mapping(item) for item in obj]
    return obj


def redact_secrets(obj: Any, secrets: Iterable[str]) -> Any:
    """Return a deep copy of ``obj`` with every known plaintext secret replaced by its mask.

    Safety net on top of the key-based masking above: any string that contains one of
    ``secrets`` (e.g. a token echoed in a non-sensitive field or a log message) gets that
    substring replaced by ``mask_value(secret)``. Secrets shorter than 4 characters are
    ignored (too likely to collide with normal text). Keys are left unchanged.
    """
    known = sorted({s for s in secrets if isinstance(s, str) and len(s) >= 4}, key=len,
                   reverse=True)
    if not known:
        return _copy(obj)

    def _walk(value: Any) -> Any:
        if isinstance(value, str):
            for secret in known:
                if secret in value:
                    value = value.replace(secret, mask_value(secret) or MASK)
            return value
        if isinstance(value, Mapping):
            return {key: _walk(item) for key, item in value.items()}
        if isinstance(value, list | tuple):
            return [_walk(item) for item in value]
        return value

    return _walk(obj)


def _copy(obj: Any) -> Any:
    if isinstance(obj, Mapping):
        return {key: _copy(item) for key, item in obj.items()}
    if isinstance(obj, list | tuple):
        return [_copy(item) for item in obj]
    return obj
