"""
Load settings from environment variables (.env).
"""

from pathlib import Path

from dotenv import load_dotenv
import os

# backend/ is the project root for this app
BASE_DIR = Path(__file__).resolve().parent.parent.parent

load_dotenv(BASE_DIR / ".env")


class Settings:
    """App settings read from .env (with sensible defaults)."""

    APP_NAME: str = os.getenv("APP_NAME", "CareerPilot")
    APP_VERSION: str = os.getenv("APP_VERSION", "0.1.0")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    FRONTEND_URL: str = os.getenv("FRONTEND_URL", "http://localhost:3000")
    UPLOAD_DIR: Path = BASE_DIR / os.getenv("UPLOAD_DIR", "uploads")
    # Private resume storage (never served as static/public files)
    RESUME_UPLOAD_DIR: Path = UPLOAD_DIR / "resumes"
    RESUME_MAX_BYTES: int = int(os.getenv("RESUME_MAX_BYTES", str(5 * 1024 * 1024)))

    # Gemini resume extraction (primary provider)
    GEMINI_API_KEY: str | None = os.getenv("GEMINI_API_KEY") or None
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    GEMINI_TIMEOUT_MS: int = int(os.getenv("GEMINI_TIMEOUT_MS", "90000"))
    GEMINI_MAX_RETRIES: int = int(os.getenv("GEMINI_MAX_RETRIES", "2"))
    # When Gemini fails, optionally fall back to deterministic parsing
    RESUME_EXTRACTION_FALLBACK: bool = os.getenv(
        "RESUME_EXTRACTION_FALLBACK", "true"
    ).strip().lower() in {"1", "true", "yes", "on"}

    _raw_database_url: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{BASE_DIR / 'careerpilot.db'}",
    )
    if _raw_database_url.startswith("sqlite:///./"):
        DATABASE_URL: str = (
            f"sqlite:///{BASE_DIR / _raw_database_url.removeprefix('sqlite:///./')}"
        )
    else:
        DATABASE_URL: str = _raw_database_url


settings = Settings()
