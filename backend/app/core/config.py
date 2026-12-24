"""Application settings loaded from environment variables / the repo-root .env file.

This is the only place where configuration and secrets are read (see CLAUDE.md, section 3).
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> parents[3] is the repository root.
REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str
    TEST_DATABASE_URL: str
    JWT_SECRET: str
    JWT_EXPIRE_MINUTES: int = 30  # SEC-7 (simplified to absolute expiry)
    APP_ENCRYPTION_KEY: str  # Fernet key for stored target-API credentials (CON-9, SEC-4)
    CORS_ORIGINS: str = "http://localhost:5173"  # comma-separated list
    TARGET_TIMEOUT_SECONDS: int = 10  # CI-5
    EXECUTOR_MAX_CONCURRENCY: int = Field(default=4, ge=1, le=4)  # FR7.5: parallel requests
    MIN_CONFIDENCE: float = 0.5  # FR5.1: minimum match confidence for an inferred dependency
    # Optional LLM-assisted generation (FR6.4, SI-1.1). The key lives only in .env.
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    LLM_TIMEOUT_SECONDS: int = 30  # CI-4
    # Alternate provider for the FR17.4 fallback chain (Gemini -> Groq -> schema rules).
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    LLM_MAX_RETRIES: int = 2  # CI-4: retries per provider on timeout / 429 / 5xx
    LLM_BACKOFF_SECONDS: float = 1.0  # CI-4: first back-off delay, doubled per retry

    @property
    def cors_origins_list(self) -> list[str]:
        """Return CORS_ORIGINS split into a list of origins."""
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return the cached Settings instance."""
    return Settings()
