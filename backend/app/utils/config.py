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
    GEMINI_CONNECT_TIMEOUT_MS: int = int(
        os.getenv("GEMINI_CONNECT_TIMEOUT_MS", "10000")
    )
    # Prefer IPv4 for Gemini HTTP to avoid hung IPv6 SYN-SENT on some networks
    GEMINI_FORCE_IPV4: bool = os.getenv(
        "GEMINI_FORCE_IPV4", "true"
    ).strip().lower() in {"1", "true", "yes", "on"}
    GEMINI_MAX_RETRIES: int = int(os.getenv("GEMINI_MAX_RETRIES", "2"))
    # When Gemini fails, optionally fall back to deterministic parsing
    RESUME_EXTRACTION_FALLBACK: bool = os.getenv(
        "RESUME_EXTRACTION_FALLBACK", "true"
    ).strip().lower() in {"1", "true", "yes", "on"}

    # Gemini AI job matching
    JOB_MATCH_PROMPT_VERSION: str = os.getenv(
        "JOB_MATCH_PROMPT_VERSION", "job_match_v1"
    )
    # Max jobs to evaluate with Gemini per matches request (beyond cache hits)
    JOB_MATCH_EVAL_BATCH_SIZE: int = int(os.getenv("JOB_MATCH_EVAL_BATCH_SIZE", "8"))
    # Max concurrent Gemini evaluation calls
    JOB_MATCH_EVAL_CONCURRENCY: int = int(
        os.getenv("JOB_MATCH_EVAL_CONCURRENCY", "2")
    )
    # Max unevaluated/retryable jobs considered for selection per request
    # (not a permanent exclusion of older jobs — backlog advances across requests)
    JOB_MATCH_SHORTLIST_LIMIT: int = int(
        os.getenv("JOB_MATCH_SHORTLIST_LIMIT", "40")
    )
    # Failed evaluation retry policy
    JOB_MATCH_MAX_FAILURE_RETRIES: int = int(
        os.getenv("JOB_MATCH_MAX_FAILURE_RETRIES", "5")
    )
    JOB_MATCH_RETRY_BASE_DELAY_SEC: int = int(
        os.getenv("JOB_MATCH_RETRY_BASE_DELAY_SEC", "30")
    )
    JOB_MATCH_RETRY_MAX_DELAY_SEC: int = int(
        os.getenv("JOB_MATCH_RETRY_MAX_DELAY_SEC", "900")
    )
    # Stale in_progress claims can be reclaimed after this many seconds
    JOB_MATCH_CLAIM_TIMEOUT_SEC: int = int(
        os.getenv("JOB_MATCH_CLAIM_TIMEOUT_SEC", "180")
    )
    # Bound large free-text fields sent to Gemini
    JOB_MATCH_MAX_JOB_DESCRIPTION_CHARS: int = int(
        os.getenv("JOB_MATCH_MAX_JOB_DESCRIPTION_CHARS", "8000")
    )
    JOB_MATCH_MAX_JOB_SECTION_CHARS: int = int(
        os.getenv("JOB_MATCH_MAX_JOB_SECTION_CHARS", "4000")
    )
    JOB_MATCH_MAX_PROJECT_DESCRIPTION_CHARS: int = int(
        os.getenv("JOB_MATCH_MAX_PROJECT_DESCRIPTION_CHARS", "1500")
    )
    JOB_MATCH_MAX_SUMMARY_CHARS: int = int(
        os.getenv("JOB_MATCH_MAX_SUMMARY_CHARS", "2000")
    )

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
