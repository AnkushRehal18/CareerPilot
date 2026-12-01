"""
Persisted Gemini job ↔ candidate evaluations (cache + audit trail).
"""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base


class AiJobEvaluation(Base):
    """One Gemini evaluation for a (profile, job, fingerprint) input set."""

    __tablename__ = "ai_job_evaluations"
    __table_args__ = (
        UniqueConstraint(
            "candidate_profile_id",
            "job_id",
            "input_fingerprint",
            name="uq_ai_eval_profile_job_fingerprint",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("jobs.id"), nullable=False, index=True
    )
    candidate_profile_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("candidate_profiles.id"), nullable=False, index=True
    )

    match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    match_level: Mapped[str | None] = mapped_column(String(40), nullable=True)
    recommendation: Mapped[str | None] = mapped_column(String(40), nullable=True)

    # Full structured Gemini payload (JSON text)
    evaluation_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    gemini_model: Mapped[str] = mapped_column(String(120), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(80), nullable=False)
    input_fingerprint: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )

    # success | failed | insufficient_information | in_progress
    status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="pending",
        server_default="pending",
        index=True,
    )
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    claimed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
