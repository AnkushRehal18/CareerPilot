"""
Job detail enrichment service.

Delegates to the multi-tier enrichment engine (JobSpy description → JSON-LD →
HTML → optional Playwright → optional AI). HTTP failures do not wipe successful
local enrichment. Discovery behavior is unchanged.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import case
from sqlalchemy.orm import Session

from app.models.job import Job
from app.services.enrichment.config import enrichment_settings
from app.services.enrichment.orchestrator import (
    apply_bundle_to_job,
    enrich_job_record,
)
from app.services.enrichment.types import IMPORTANT_FIELDS as ENGINE_IMPORTANT_FIELDS
from app.services.job_detail_extractor import (
    ExtractedJobDetails,
    extract_from_description,
)
from app.services.page_fetcher import fetch_job_page

logger = logging.getLogger(__name__)

# Jobs that finished successfully are skipped unless force=True
SUCCESS_STATUSES = frozenset({"success", "partial"})
DEFAULT_BATCH_LIMIT = 10
MAX_BATCH_LIMIT = 50

IMPORTANT_FIELDS = ENGINE_IMPORTANT_FIELDS

HTTP_BLOCK_STATUSES = frozenset({401, 403, 429})

# Re-exported for tests / backfill compatibility
USABLE_DESCRIPTION_MIN_CHARS = enrichment_settings.usable_description_min_chars
INDEED_HOST_MARKERS = ("indeed.com",)


def enrich_job(
    db: Session,
    job: Job,
    *,
    force: bool = False,
    timeout: float = 20.0,
    allow_http_fallback: bool = True,
) -> Job:
    """
    Enrich a single job in-place and persist via the tiered orchestrator.

    1. Tier 1 — stored JobSpy description / discovery fields
    2. Optional HTTP → JSON-LD → generic HTML
    3. Optional Playwright / AI when configured
    4. Merge with provenance; never clobber trustworthy values
    """
    if (
        not force
        and job.enrichment_attempted
        and (job.enrichment_status or "").lower() in SUCCESS_STATUSES
    ):
        logger.info(
            "Skipping enrichment for job_id=%s status=%s (already enriched)",
            job.id,
            job.enrichment_status,
        )
        return job

    original_description = job.description
    # Allow caller timeout to override settings for this call
    previous_timeout = enrichment_settings.http_timeout_seconds
    enrichment_settings.http_timeout_seconds = timeout

    logger.info(
        "Enriching job_id=%s source=%s url=%s force=%s allow_http=%s",
        job.id,
        job.source,
        (job.job_url or "").strip(),
        force,
        allow_http_fallback,
    )

    job.enrichment_attempted = True
    job.enrichment_error = None
    filled = 0
    tiers_used: list[str] = []
    fetch_error: str | None = None

    try:
        try:
            bundle = enrich_job_record(job, allow_http=allow_http_fallback)
            filled = apply_bundle_to_job(job, bundle)
            tiers_used = list(bundle.tiers_used)
            fetch_error = bundle.fetch_error
        except Exception as exc:
            logger.exception("Enrichment engine crashed for job_id=%s", job.id)
            job.enrichment_status = "failed"
            job.enrichment_error = f"Unexpected error: {exc}"
            job.enriched_at = datetime.now(timezone.utc)
            job.description = original_description
            db.add(job)
            db.commit()
            db.refresh(job)
            return job
    finally:
        enrichment_settings.http_timeout_seconds = previous_timeout
        # Never replace the original source description
        job.description = original_description

    still_missing = _missing_important_fields(job)
    has_description = bool((job.description or "").strip())

    if filled > 0:
        job.enrichment_status = "partial" if still_missing else "success"
        if fetch_error:
            job.enrichment_error = f"external_fetch: {fetch_error}"
        else:
            job.enrichment_error = None
    elif fetch_error:
        job.enrichment_status = "failed"
        job.enrichment_error = fetch_error
    elif not has_description:
        job.enrichment_status = "failed"
        job.enrichment_error = "No description available for local enrichment"
    else:
        job.enrichment_status = "failed"
        job.enrichment_error = "No structured details found in description"

    job.enriched_at = datetime.now(timezone.utc)
    db.add(job)
    db.commit()
    db.refresh(job)

    logger.info(
        "Enrichment done job_id=%s status=%s filled=%s tiers=%s error=%s",
        job.id,
        job.enrichment_status,
        filled,
        tiers_used,
        job.enrichment_error,
    )
    return job


async def enrich_job_async(
    db: Session,
    job: Job,
    *,
    force: bool = False,
    timeout: float = 20.0,
    allow_http_fallback: bool = True,
) -> Job:
    """Run blocking enrichment off the event loop."""
    return await asyncio.to_thread(
        enrich_job,
        db,
        job,
        force=force,
        timeout=timeout,
        allow_http_fallback=allow_http_fallback,
    )


def enrich_job_by_id(
    db: Session,
    job_id: int,
    *,
    force: bool = False,
    allow_http_fallback: bool = True,
) -> Job | None:
    job = db.query(Job).filter(Job.id == job_id).first()
    if job is None:
        return None
    return enrich_job(
        db, job, force=force, allow_http_fallback=allow_http_fallback
    )


async def enrich_job_by_id_async(
    db: Session,
    job_id: int,
    *,
    force: bool = False,
    allow_http_fallback: bool = True,
) -> Job | None:
    job = db.query(Job).filter(Job.id == job_id).first()
    if job is None:
        return None
    return await enrich_job_async(
        db, job, force=force, allow_http_fallback=allow_http_fallback
    )


def enrich_pending_jobs(
    db: Session,
    *,
    limit: int = DEFAULT_BATCH_LIMIT,
    force: bool = False,
    allow_http_fallback: bool = True,
) -> list[Job]:
    """
    Enrich up to `limit` jobs that still need enrichment.

    One failure does not stop the batch. Each job commits independently.
    """
    limit = max(1, min(limit, MAX_BATCH_LIMIT))
    query = db.query(Job)
    if not force:
        query = query.filter(
            (Job.enrichment_attempted.is_(False))
            | (Job.enrichment_status.is_(None))
            | (Job.enrichment_status == "pending")
            | (Job.enrichment_status == "failed")
        )
    # Prefer never-attempted / pending over previously failed so batch
    # enrichment can progress instead of endlessly retrying early failures.
    jobs = query.order_by(
        case((Job.enrichment_status == "failed", 1), else_=0),
        Job.id.asc(),
    ).limit(limit).all()
    logger.info(
        "Batch enrichment starting: candidates=%s limit=%s force=%s http=%s",
        len(jobs),
        limit,
        force,
        allow_http_fallback,
    )

    results: list[Job] = []
    for job in jobs:
        try:
            results.append(
                enrich_job(
                    db,
                    job,
                    force=force,
                    allow_http_fallback=allow_http_fallback,
                )
            )
        except Exception as exc:
            logger.exception("Unexpected enrichment failure job_id=%s", job.id)
            try:
                job.enrichment_attempted = True
                job.enrichment_status = "failed"
                job.enrichment_error = f"Unexpected error: {exc}"
                job.enriched_at = datetime.now(timezone.utc)
                db.add(job)
                db.commit()
                db.refresh(job)
            except Exception:
                db.rollback()
            results.append(job)
    return results


async def enrich_pending_jobs_async(
    db: Session,
    *,
    limit: int = DEFAULT_BATCH_LIMIT,
    force: bool = False,
    allow_http_fallback: bool = True,
) -> list[Job]:
    return await asyncio.to_thread(
        enrich_pending_jobs,
        db,
        limit=limit,
        force=force,
        allow_http_fallback=allow_http_fallback,
    )


def preview_local_backfill(job: Job) -> dict[str, Any]:
    """
    Dry-run local enrichment for one job: which empty fields would be filled.
    Does not mutate the job or touch the network.
    """
    details = extract_from_description(job.description)
    would_update: dict[str, Any] = {}
    for attr in (
        "salary",
        "salary_min",
        "salary_max",
        "salary_currency",
        "skills",
        "qualifications",
        "education",
        "experience_min",
        "experience_max",
        "employment_type",
        "workplace_type",
        "job_type",
        "is_remote",
        "apply_url",
    ):
        new_val = getattr(details, attr, None) if hasattr(details, attr) else None
        if attr == "job_type":
            new_val = details.employment_type if not job.job_type else None
        if attr == "is_remote":
            if details.workplace_type == "remote" and not job.is_remote:
                would_update[attr] = True
            continue
        if new_val is None or new_val == "":
            continue
        current = getattr(job, attr, None)
        if current is None or current == "":
            would_update[attr] = new_val
    return {
        "job_id": job.id,
        "source": job.source,
        "title": job.title,
        "has_description": bool((job.description or "").strip()),
        "fields_to_update": would_update,
        "extraction_sources": details.extraction_sources,
    }


def backfill_local_enrichment(
    db: Session,
    *,
    dry_run: bool = True,
    limit: int | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    """
    Process existing jobs with local description extraction only (no HTTP).

    Safe to re-run: only fills empty fields. dry_run=True never writes.
    """
    query = db.query(Job).order_by(Job.id.asc())
    if source:
        query = query.filter(Job.source == source.strip().lower())
    if limit is not None:
        query = query.limit(max(1, limit))
    jobs = query.all()

    reports: list[dict[str, Any]] = []
    updated = 0
    skipped = 0

    for job in jobs:
        preview = preview_local_backfill(job)
        reports.append(preview)
        if not preview["fields_to_update"]:
            skipped += 1
            continue
        if dry_run:
            continue

        original_description = job.description
        details = extract_from_description(job.description)
        filled = _apply_details(job, details)
        job.description = original_description
        if filled:
            job.enrichment_attempted = True
            still_missing = _missing_important_fields(job)
            job.enrichment_status = "partial" if still_missing else "success"
            job.enrichment_error = None
            job.enriched_at = datetime.now(timezone.utc)
            db.add(job)
            updated += 1
        else:
            skipped += 1

    if not dry_run:
        db.commit()

    return {
        "dry_run": dry_run,
        "processed": len(jobs),
        "would_update" if dry_run else "updated": (
            sum(1 for r in reports if r["fields_to_update"]) if dry_run else updated
        ),
        "skipped_no_changes": skipped if not dry_run else sum(
            1 for r in reports if not r["fields_to_update"]
        ),
        "jobs": reports,
    }


def _missing_important_fields(job: Job) -> list[str]:
    return [name for name in IMPORTANT_FIELDS if _is_empty(getattr(job, name, None))]


def _is_empty(value: Any) -> bool:
    return value is None or value == ""


def _has_usable_description(text: str | None) -> bool:
    """True when stored text is long enough to extract structured fields from."""
    if not text:
        return False
    return len(text.strip()) >= USABLE_DESCRIPTION_MIN_CHARS


def _is_indeed_job_url(url: str) -> bool:
    host = (urlparse(url).netloc or "").lower()
    if not host:
        return False
    return any(host == marker or host.endswith("." + marker) for marker in INDEED_HOST_MARKERS)


def _should_skip_http_fallback(job: Job, url: str) -> bool:
    """
    Skip external HTML fetch for Indeed when JobSpy already stored a usable
    description. Anonymous viewjob requests reliably return HTTP 401.
    """
    if not _is_indeed_job_url(url):
        return False
    return _has_usable_description(job.description)


def _prefer_description(existing: str | None, candidate: str | None) -> str | None:
    """Never replace a better/longer description with empty or shorter text."""
    old = (existing or "").strip()
    new = (candidate or "").strip()
    if not new:
        return existing
    if not old:
        return candidate
    if len(new) < len(old):
        return existing
    return candidate if len(new) > len(old) else existing


def _apply_details(job: Job, details: ExtractedJobDetails) -> int:
    """
    Fill empty job fields from extracted details. Never clobber good values.
    Returns count of fields updated.
    """
    filled = 0

    def set_if_empty(attr: str, value) -> None:
        nonlocal filled
        if value is None or value == "":
            return
        current = getattr(job, attr)
        if current is None or current == "":
            setattr(job, attr, value)
            filled += 1

    # Description: only fill when empty; never shrink an existing value
    if details.description and not (job.description or "").strip():
        job.description = details.description
        filled += 1

    set_if_empty("apply_url", details.apply_url)
    set_if_empty("salary", details.salary)
    set_if_empty("salary_min", details.salary_min)
    set_if_empty("salary_max", details.salary_max)
    set_if_empty("salary_currency", details.salary_currency)
    set_if_empty("skills", details.skills)
    set_if_empty("qualifications", details.qualifications)
    set_if_empty("education", details.education)
    set_if_empty("experience_min", details.experience_min)
    set_if_empty("experience_max", details.experience_max)
    set_if_empty("employment_type", details.employment_type)
    set_if_empty("workplace_type", details.workplace_type)

    # Keep legacy job_type in sync when empty
    if details.employment_type and (not job.job_type):
        job.job_type = details.employment_type
        filled += 1

    if details.workplace_type == "remote" and not job.is_remote:
        job.is_remote = True
        filled += 1

    return filled
