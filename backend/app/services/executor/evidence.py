"""Masked evidence of executed requests (FR7.3, FR17.5, CON-9, SEC-4, SEC-5).

Rule (FR7.3 / FR17.5): credentials are masked before evidence is stored. Everything goes
through :mod:`app.core.masking`: headers with ``mask_headers``, query parameters with
``mask_query``, JSON bodies with ``mask_mapping``, and finally ``redact_secrets`` for any
known plaintext secret left in a string.
"""

import json
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import urlencode

from app.core import masking

#: Maximum stored response body size (64 KB).
MAX_BODY_BYTES = 64 * 1024


def masked_url(url: str, query: Mapping[str, Any], secret_names: Iterable[str] = ()) -> str:
    """``url`` (without query) plus the masked query string."""
    if not query:
        return url
    masked = masking.mask_query(query, extra_names=secret_names)
    return f"{url}?{urlencode({k: str(v) for k, v in masked.items()})}"


def request_evidence(
    method: str, url: str, query: Mapping[str, Any], headers: Mapping[str, Any], body: Any,
    secret_names: Iterable[str], secrets: Iterable[str],
) -> dict[str, Any]:
    """``{method, url (query masked), headers (masked), body (mask_mapping)}``."""
    names = list(secret_names)
    evidence = {
        "method": method,
        "url": masked_url(url, query, names),
        "headers": masking.mask_headers(headers, extra_names=names),
        "body": masking.mask_mapping(body),
    }
    return masking.redact_secrets(evidence, secrets)


def response_evidence(
    status: int, headers: Mapping[str, Any], text: str, body_json: Any, body_is_json: bool,
    secrets: Iterable[str],
) -> dict[str, Any]:
    """``{status, headers (masked), body}``; the body is truncated to 64 KB and masked."""
    if body_is_json and len(json.dumps(body_json, default=str)) <= MAX_BODY_BYTES:
        body: Any = masking.mask_mapping(body_json)
    elif not text:
        body = None
    else:
        raw = text.encode("utf-8", errors="replace")
        body = {
            "truncated": len(raw) > MAX_BODY_BYTES,
            "text": raw[:MAX_BODY_BYTES].decode("utf-8", errors="ignore"),
        }
    evidence = {"status": status, "headers": masking.mask_headers(dict(headers)), "body": body}
    return masking.redact_secrets(evidence, secrets)
