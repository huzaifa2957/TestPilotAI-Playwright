"""FastAPI application factory for TestPilot AI."""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.api import auth, coverage, odg, projects, results, sessions, specifications
from app.api.errors import validation_exception_handler
from app.core.config import get_settings

APP_VERSION = "0.1.0"


class HealthResponse(BaseModel):
    """Response body of GET /health."""

    status: str
    version: str


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(title="TestPilot AI", version=APP_VERSION)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health", response_model=HealthResponse, tags=["infra"])
    def health() -> HealthResponse:
        """Liveness check."""
        return HealthResponse(status="ok", version=APP_VERSION)

    application.add_exception_handler(RequestValidationError, validation_exception_handler)
    application.include_router(auth.router)
    application.include_router(projects.router)
    application.include_router(specifications.router)
    application.include_router(odg.router)
    application.include_router(results.router)
    application.include_router(sessions.router)
    application.include_router(coverage.router)

    return application


app = create_app()
