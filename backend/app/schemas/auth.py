"""Request/response schemas for /api/auth (FR1.1, FR1.2, FR2.1, FR2.2)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, model_validator
from pydantic_core import PydanticCustomError

from app.auth.policy import MIN_PASSWORD_LENGTH, validate_password_policy


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


TrimmedEmail = Annotated[EmailStr, BeforeValidator(_strip)]


class RegisterRequest(BaseModel):
    """Body of POST /api/auth/register (FR2.1, FR2.2)."""

    full_name: Annotated[str, BeforeValidator(_strip), Field(min_length=1, max_length=120)]
    email: TrimmedEmail
    password: str
    password_confirm: str

    @model_validator(mode="after")
    def _check_password_policy(self) -> "RegisterRequest":
        """Apply the FR2.2 policy; report every violation in one 422 error (ctx.errors)."""
        errors = validate_password_policy(self.password, self.password_confirm)
        if errors:
            raise PydanticCustomError(
                "password_policy",
                "Password policy violated: {summary}",
                {"summary": "; ".join(errors), "errors": errors},
            )
        return self


class LoginRequest(BaseModel):
    """Body of POST /api/auth/login (FR1.1: valid e-mail format, password >= 8 chars)."""

    email: TrimmedEmail
    password: str = Field(min_length=MIN_PASSWORD_LENGTH)


class UserOut(BaseModel):
    """Public view of a user (never contains the password hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str


class TokenOut(BaseModel):
    """Successful sign-in response (FR1.2)."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class ErrorOut(BaseModel):
    """Generic error body."""

    detail: str


class LockedOut(BaseModel):
    """423 body when the account is temporarily locked (FR1.2, SEC-8)."""

    detail: Literal["Account locked"] = "Account locked"
    locked_until: datetime
