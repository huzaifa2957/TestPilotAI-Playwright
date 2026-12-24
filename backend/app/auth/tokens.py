"""JWT access tokens (FR1.2: JWT-based session; SEC-7: 30-minute expiry)."""

from datetime import timedelta

import jwt

from app.core import clock
from app.core.config import get_settings

ALGORITHM = "HS256"


class InvalidTokenError(Exception):
    """Raised when a token is malformed, wrongly signed, expired or has an invalid subject."""


def create_access_token(user_id: int) -> str:
    """Create an HS256 access token for ``user_id`` that expires after JWT_EXPIRE_MINUTES."""
    settings = get_settings()
    now = clock.utcnow()
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=ALGORITHM)


def decode_token(token: str) -> int:
    """Validate ``token`` and return the user id it was issued for.

    Raises:
        InvalidTokenError: for any malformed, wrongly signed or expired token.
    """
    try:
        payload = jwt.decode(
            token,
            get_settings().JWT_SECRET,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "iat", "sub"]},
        )
        return int(payload["sub"])
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise InvalidTokenError("Invalid or expired token") from exc
