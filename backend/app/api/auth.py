"""Auth endpoints under /api/auth (FR1.1, FR1.2, FR2.1, FR2.2). Routing only, no logic."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import ErrorOut, LockedOut, LoginRequest, RegisterRequest, TokenOut, UserOut
from app.services import auth_service

DbSession = Annotated[Session, Depends(get_db)]

router = APIRouter(prefix="/api/auth", tags=["auth"])

INVALID_CREDENTIALS_DETAIL = "Invalid email or password"


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorOut}},
)
def register(body: RegisterRequest, db: DbSession) -> User:
    """Register a new account (FR2.1, FR2.2)."""
    try:
        return auth_service.register_user(db, body.full_name, body.email, body.password)
    except auth_service.EmailAlreadyRegisteredError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered") from None


@router.post(
    "/login",
    response_model=TokenOut,
    responses={401: {"model": ErrorOut}, 423: {"model": LockedOut}},
)
def login(body: LoginRequest, db: DbSession) -> TokenOut | JSONResponse:
    """Sign in and receive a JWT access token (FR1.1, FR1.2)."""
    try:
        token = auth_service.sign_in(db, body.email, body.password)
    except auth_service.InvalidCredentialsError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID_CREDENTIALS_DETAIL) from None
    except auth_service.AccountLockedError as exc:
        return JSONResponse(
            status_code=status.HTTP_423_LOCKED,
            content=LockedOut(locked_until=exc.locked_until).model_dump(mode="json"),
        )
    return TokenOut(access_token=token, expires_in=get_settings().JWT_EXPIRE_MINUTES * 60)


@router.get("/me", response_model=UserOut, responses={401: {"model": ErrorOut}})
def me(current_user: CurrentUser) -> User:
    """Return the signed-in user (requires a valid Bearer token)."""
    return current_user
