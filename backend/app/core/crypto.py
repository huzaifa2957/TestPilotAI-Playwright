"""Symmetric encryption of stored target-API credentials (FR4.4, CON-9, SEC-4).

Fernet (AES-128-CBC + HMAC-SHA256) keyed by ``settings.APP_ENCRYPTION_KEY``.
"""

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class DecryptionError(Exception):
    """The ciphertext is invalid or was encrypted with another key."""


def _fernet() -> Fernet:
    return Fernet(get_settings().APP_ENCRYPTION_KEY.encode())


def encrypt_secret(plain: str) -> str:
    """Encrypt ``plain`` and return the Fernet token as text."""
    return _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str:
    """Decrypt a Fernet token produced by :func:`encrypt_secret`.

    Raises:
        DecryptionError: if the token is tampered with or the key does not match.
    """
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        raise DecryptionError("Stored secret could not be decrypted") from None
