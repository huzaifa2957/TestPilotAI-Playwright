"""Sign-in lockout rule (FR1.2, SEC-8): 5 consecutive failures lock the account for 15 min."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

MAX_FAILED_ATTEMPTS = 5
LOCK_DURATION = timedelta(minutes=15)


class SignInOutcome(StrEnum):
    """Result of evaluating one sign-in attempt."""

    SUCCESS = "SUCCESS"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    LOCKED = "LOCKED"


@dataclass(frozen=True)
class SignInDecision:
    """Outcome of an attempt plus the new lockout state to persist."""

    outcome: SignInOutcome
    failed_count: int
    locked_until: datetime | None


def evaluate_sign_in(
    failed_count: int,
    locked_until: datetime | None,
    now: datetime,
    password_ok: bool,
) -> SignInDecision:
    """Apply the FR1.2 / SEC-8 lockout rule to one sign-in attempt (pure function).

    - An expired lock (``locked_until <= now``) is cleared and the counter reset first.
    - While ``locked_until > now`` every attempt is LOCKED and the state is unchanged.
    - A correct password resets the counter and clears the lock.
    - A wrong password increments the counter; the 5th consecutive failure locks the
      account until ``now + 15 min`` and returns LOCKED.
    """
    if locked_until is not None and locked_until <= now:
        failed_count, locked_until = 0, None

    if locked_until is not None:
        return SignInDecision(SignInOutcome.LOCKED, failed_count, locked_until)

    if password_ok:
        return SignInDecision(SignInOutcome.SUCCESS, 0, None)

    failed_count += 1
    if failed_count >= MAX_FAILED_ATTEMPTS:
        return SignInDecision(SignInOutcome.LOCKED, failed_count, now + LOCK_DURATION)
    return SignInDecision(SignInOutcome.INVALID_CREDENTIALS, failed_count, None)
