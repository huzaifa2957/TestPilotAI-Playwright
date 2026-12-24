"""Password policy (FR2.2): at least 8 characters, letters and numbers, both fields match."""

from app.auth.passwords import BCRYPT_MAX_BYTES

MIN_PASSWORD_LENGTH = 8

PASSWORD_TOO_SHORT = "Password must be at least 8 characters long"
PASSWORD_NO_LETTER = "Password must contain at least one letter"
PASSWORD_NO_NUMBER = "Password must contain at least one number"
PASSWORD_TOO_LONG = "Password must be at most 72 bytes long"
PASSWORD_MISMATCH = "Passwords do not match"


def validate_password_policy(password: str, confirm: str) -> list[str]:
    """Return every FR2.2 policy violation for ``password``/``confirm`` (empty list = valid).

    Pure function. Errors are returned in a fixed order: too short, no letter, no number,
    too long (bcrypt 72-byte limit), mismatch.
    """
    errors: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        errors.append(PASSWORD_TOO_SHORT)
    if not any(ch.isalpha() for ch in password):
        errors.append(PASSWORD_NO_LETTER)
    if not any(ch.isdigit() for ch in password):
        errors.append(PASSWORD_NO_NUMBER)
    if len(password.encode("utf-8")) > BCRYPT_MAX_BYTES:
        errors.append(PASSWORD_TOO_LONG)
    if password != confirm:
        errors.append(PASSWORD_MISMATCH)
    return errors
