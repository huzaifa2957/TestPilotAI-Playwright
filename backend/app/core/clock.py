"""Central clock so that time-dependent logic (lockout, token expiry) is patchable in tests.

Callers must use ``from app.core import clock`` and call ``clock.utcnow()`` (not import the
function directly), so that ``monkeypatch.setattr(clock, "utcnow", ...)`` takes effect.
"""

from datetime import UTC, datetime


def utcnow() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)
