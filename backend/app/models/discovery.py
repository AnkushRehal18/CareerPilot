"""
Discovery run tracking: which request found which jobs, without duplicating jobs.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base


class DiscoveryRun(Base):
    """One discovery API request (may search multiple cities/sources/keywords)."""

    __tablename__ = "discovery_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    requested_locations: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    keywords: Mapped[str | None] = mapped_column(Text, nullable=True)
    sources: Mapped[str | None] = mapped_column(Text, nullable=True)
    remote_requested: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)

    total_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_saved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_duplicates: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_filtered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_wrong_location: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    rejected_missing_location: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    rejected_remote: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class DiscoveryRunJob(Base):
    """
    Association between a discovery run and a persisted job.

    The same job URL can appear in multiple runs without creating duplicate
    job rows. ``is_new`` marks whether the job row was inserted in this run.
    ``matched_search_location`` records which requested city accepted it.
    """

    __tablename__ = "discovery_run_jobs"
    __table_args__ = (
        UniqueConstraint(
            "discovery_run_id",
            "job_id",
            name="uq_discovery_run_job",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    discovery_run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("discovery_runs.id"), nullable=False, index=True
    )
    job_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("jobs.id"), nullable=False, index=True
    )
    matched_search_location: Mapped[str | None] = mapped_column(
        String(300), nullable=True
    )
    search_keyword: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    is_new: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
