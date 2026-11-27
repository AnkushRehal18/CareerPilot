"""
Job detail enrichment service.

Independent of JobSpy: works with any saved Job that has a job_url
(JobSpy discoveries today, company career-page scrapers later).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.job import Job
from app.services.job_detail_extractor import ExtractedJobDetails, extract_job_details
from app.services.page_fetcher import fetch_job_page

logger = logging.getLogger(__name__)

# Jobs that finished successfully are skipped unless force=True
SUCCESS_STATUSES = frozenset({"success", "partial"})
DEFAULT_BATCH_LIMIT = 10
MAX_BATCH_LIMIT = 50


def enrich_job(
    db: Session,
    job: Job,
    *,
    force: bool = False,
    timeout: float = 20.0,
) -> Job:
    """
    Enrich a single job in-place and persist.

    Does not overwrite existing non-empty values with null/empty extraction results.
    Skips already-successful enrichment unless force=True.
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

    url = (job.job_url or "").strip()
    logger.info(
        "Enriching job_id=%s source=%s url=%s force=%s",
        job.id,
        job.source,
        url,
        force,
    )

    job.enrichment_attempted = True
    job.enrichment_error = None

    fetch = fetch_job_page(url, timeout=timeout)
    if fetch.error or not fetch.html:
        job.enrichment_status = "failed"
        job.enrichment_error = fetch.error or "No HTML returned"
        job.enriched_at = datetime.now(timezone.utc)
        db.add(job)
        db.commit()
        db.refresh(job)
        logger.warning(
            "Enrichment failed job_id=%s error=%s status_code=%s",
            job.id,
            job.enrichment_error,
            fetch.status_code,
        )
        return job

    try:
        details = extract_job_details(fetch.html, fetch.final_url or url)
    except Exception as exc:
        logger.exception("Extractor crashed for job_id=%s", job.id)
        job.enrichment_status = "failed"
        job.enrichment_error = f"Extraction error: {exc}"
        job.enriched_at = datetime.now(timezone.utc)
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    filled = _apply_details(job, details)
    if filled == 0 and not details.has_any_data():
        job.enrichment_status = "failed"
        job.enrichment_error = "No structured or HTML job details found on page"
    elif filled == 0:
        # Extractor found something but every field already had a value
        job.enrichment_status = "success"
        job.enrichment_error = None
    else:
        # partial if core description still missing after enrichment
        if not job.description:
            job.enrichment_status = "partial"
        else:
            job.enrichment_status = "success"
        job.enrichment_error = None

    job.enriched_at = datetime.now(timezone.utc)
    db.add(job)
    db.commit()
    db.refresh(job)

    logger.info(
        "Enrichment done job_id=%s status=%s filled=%s sources=%s error=%s",
        job.id,
        job.enrichment_status,
        filled,
        details.extraction_sources,
        job.enrichment_error,
    )
    return job


async def enrich_job_async(
    db: Session,
    job: Job,
    *,
    force: bool = False,
    timeout: float = 20.0,
) -> Job:
    """Run blocking enrichment off the event loop."""
    return await asyncio.to_thread(enrich_job, db, job, force=force, timeout=timeout)


def enrich_job_by_id(
    db: Session,
    job_id: int,
    *,
    force: bool = False,
) -> Job | None:
    job = db.query(Job).filter(Job.id == job_id).first()
    if job is None:
        return None
    return enrich_job(db, job, force=force)


async def enrich_job_by_id_async(
    db: Session,
    job_id: int,
    *,
    force: bool = False,
) -> Job | None:
    job = db.query(Job).filter(Job.id == job_id).first()
    if job is None:
        return None
    return await enrich_job_async(db, job, force=force)


def enrich_pending_jobs(
    db: Session,
    *,
    limit: int = DEFAULT_BATCH_LIMIT,
    force: bool = False,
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
    jobs = query.order_by(Job.id.asc()).limit(limit).all()
    logger.info(
        "Batch enrichment starting: candidates=%s limit=%s force=%s",
        len(jobs),
        limit,
        force,
    )

    results: list[Job] = []
    for job in jobs:
        try:
            results.append(enrich_job(db, job, force=force))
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
) -> list[Job]:
    return await asyncio.to_thread(
        enrich_pending_jobs, db, limit=limit, force=force
    )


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

    set_if_empty("description", details.description)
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
