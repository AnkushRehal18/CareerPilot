"""
SQLite engine and session helpers for CareerPilot.
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.utils.config import settings


class Base(DeclarativeBase):
    """Shared SQLAlchemy declarative base."""


engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    """Create tables if they do not exist yet, and apply tiny SQLite column patches."""
    from app.models import discovery as _discovery  # noqa: F401
    from app.models import job as _job  # noqa: F401
    from app.models import job_evaluation as _job_evaluation  # noqa: F401
    from app.models import resume as _resume  # noqa: F401
    from sqlalchemy import text

    Base.metadata.create_all(bind=engine)

    # Tiny additive patches for existing SQLite DBs (never drop data)
    with engine.begin() as conn:
        columns = {
            row[1] for row in conn.execute(text("PRAGMA table_info(jobs)")).fetchall()
        }
        patches = {
            "apply_url": "ALTER TABLE jobs ADD COLUMN apply_url VARCHAR(1000)",
            "is_remote": (
                "ALTER TABLE jobs ADD COLUMN is_remote BOOLEAN NOT NULL DEFAULT 0"
            ),
            "salary_min": "ALTER TABLE jobs ADD COLUMN salary_min FLOAT",
            "salary_max": "ALTER TABLE jobs ADD COLUMN salary_max FLOAT",
            "salary_currency": "ALTER TABLE jobs ADD COLUMN salary_currency VARCHAR(20)",
            "employment_type": "ALTER TABLE jobs ADD COLUMN employment_type VARCHAR(100)",
            "workplace_type": "ALTER TABLE jobs ADD COLUMN workplace_type VARCHAR(50)",
            "skills": "ALTER TABLE jobs ADD COLUMN skills TEXT",
            "qualifications": "ALTER TABLE jobs ADD COLUMN qualifications TEXT",
            "education": "ALTER TABLE jobs ADD COLUMN education VARCHAR(500)",
            "experience_min": "ALTER TABLE jobs ADD COLUMN experience_min FLOAT",
            "experience_max": "ALTER TABLE jobs ADD COLUMN experience_max FLOAT",
            "enrichment_status": (
                "ALTER TABLE jobs ADD COLUMN enrichment_status "
                "VARCHAR(50) NOT NULL DEFAULT 'pending'"
            ),
            "enrichment_attempted": (
                "ALTER TABLE jobs ADD COLUMN enrichment_attempted "
                "BOOLEAN NOT NULL DEFAULT 0"
            ),
            "enriched_at": "ALTER TABLE jobs ADD COLUMN enriched_at DATETIME",
            "enrichment_error": "ALTER TABLE jobs ADD COLUMN enrichment_error TEXT",
            "salary_period": "ALTER TABLE jobs ADD COLUMN salary_period VARCHAR(40)",
            "required_skills": "ALTER TABLE jobs ADD COLUMN required_skills TEXT",
            "preferred_skills": "ALTER TABLE jobs ADD COLUMN preferred_skills TEXT",
            "responsibilities": "ALTER TABLE jobs ADD COLUMN responsibilities TEXT",
            "description_normalized": (
                "ALTER TABLE jobs ADD COLUMN description_normalized TEXT"
            ),
            "enrichment_provenance": (
                "ALTER TABLE jobs ADD COLUMN enrichment_provenance TEXT"
            ),
            "enrichment_tiers_used": (
                "ALTER TABLE jobs ADD COLUMN enrichment_tiers_used TEXT"
            ),
        }
        for name, ddl in patches.items():
            if name not in columns:
                conn.execute(text(ddl))

        # Additive patches for resumes (Gemini metadata)
        resume_columns = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(resumes)")).fetchall()
        }
        if resume_columns:
            resume_patches = {
                "extraction_provider": (
                    "ALTER TABLE resumes ADD COLUMN extraction_provider VARCHAR(80)"
                ),
                "extraction_model": (
                    "ALTER TABLE resumes ADD COLUMN extraction_model VARCHAR(120)"
                ),
                "extracted_at": (
                    "ALTER TABLE resumes ADD COLUMN extracted_at DATETIME"
                ),
            }
            for name, ddl in resume_patches.items():
                if name not in resume_columns:
                    conn.execute(text(ddl))

        # Additive patches for AI job evaluations (retry / claim)
        eval_columns = {
            row[1]
            for row in conn.execute(
                text("PRAGMA table_info(ai_job_evaluations)")
            ).fetchall()
        }
        if eval_columns:
            eval_patches = {
                "retry_count": (
                    "ALTER TABLE ai_job_evaluations ADD COLUMN retry_count "
                    "INTEGER NOT NULL DEFAULT 0"
                ),
                "next_retry_at": (
                    "ALTER TABLE ai_job_evaluations ADD COLUMN next_retry_at DATETIME"
                ),
                "claimed_at": (
                    "ALTER TABLE ai_job_evaluations ADD COLUMN claimed_at DATETIME"
                ),
            }
            for name, ddl in eval_patches.items():
                if name not in eval_columns:
                    conn.execute(text(ddl))



def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
