"""Authentication domain service: registration and sign-in (FR1.1, FR1.2, FR2.1)."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.lockout import SignInOutcome, evaluate_sign_in
from app.auth.passwords import DUMMY_HASH, hash_password, verify_password
from app.auth.tokens import create_access_token
from app.core import clock
from app.models.user import User


class EmailAlreadyRegisteredError(Exception):
    """FR2.1: the e-mail address is already registered."""


class InvalidCredentialsError(Exception):
    """FR1.2: unknown e-mail or wrong password (deliberately indistinguishable)."""


class AccountLockedError(Exception):
    """FR1.2 / SEC-8: the account is temporarily locked."""

    def __init__(self, locked_until: datetime) -> None:
        super().__init__("Account locked")
        self.locked_until = locked_until


def normalize_email(email: str) -> str:
    """Return the e-mail trimmed and lower-cased, as stored in ``users.email``."""
    return email.strip().lower()


def register_user(db: Session, full_name: str, email: str, password: str) -> User:
    """Create a user with a bcrypt-hashed password (FR2.1, FR1.2).

    The password must already satisfy the FR2.2 policy (checked by the request schema).

    Raises:
        EmailAlreadyRegisteredError: if the e-mail exists (case-insensitive).
    """
    email = normalize_email(email)
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise EmailAlreadyRegisteredError(email)
    user = User(full_name=full_name, email=email, password_hash=hash_password(password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:  # concurrent registration of the same e-mail
        db.rollback()
        raise EmailAlreadyRegisteredError(email) from exc
    db.refresh(user)
    return user


def sign_in(db: Session, email: str, password: str) -> str:
    """Validate credentials, apply the lockout rule and return a JWT access token (FR1.2).

    Raises:
        InvalidCredentialsError: unknown e-mail or wrong password.
        AccountLockedError: the account is (or has just become) locked (SEC-8).
    """
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None:
        verify_password(password, DUMMY_HASH)  # equalise timing with the known-user path
        raise InvalidCredentialsError

    decision = evaluate_sign_in(
        failed_count=user.failed_login_count,
        locked_until=user.locked_until,
        now=clock.utcnow(),
        password_ok=verify_password(password, user.password_hash),
    )
    user.failed_login_count = decision.failed_count
    user.locked_until = decision.locked_until
    db.commit()

    if decision.outcome is SignInOutcome.LOCKED:
        assert decision.locked_until is not None
        raise AccountLockedError(decision.locked_until)
    if decision.outcome is SignInOutcome.INVALID_CREDENTIALS:
        raise InvalidCredentialsError
    return create_access_token(user.id)
