"""Password hashing with bcrypt (FR1.2: passwords are stored only in hashed form)."""

import bcrypt

# bcrypt only considers the first 72 bytes; bcrypt>=5 raises for longer input.
BCRYPT_MAX_BYTES = 72


def hash_password(plain: str) -> str:
    """Return a salted bcrypt hash of ``plain`` (FR1.2)."""
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(plain: str, hashed: str) -> bool:
    """Return True if ``plain`` matches the bcrypt ``hashed`` value; never raises on bad input."""
    encoded = plain.encode("utf-8")
    if len(encoded) > BCRYPT_MAX_BYTES:
        return False
    try:
        return bcrypt.checkpw(encoded, hashed.encode("ascii"))
    except ValueError:
        return False


# Checked against when the e-mail is unknown, so response timing does not reveal
# whether an account exists (FR1.2, anti-enumeration).
DUMMY_HASH = hash_password("dummy-password-for-timing-1")
