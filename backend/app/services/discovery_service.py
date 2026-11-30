"""
Config-driven discovery orchestration for CareerPilot.

JobSpy boards (Indeed/LinkedIn/Glassdoor/Google) keep their existing path.
Workday is a second source that reads employers.yaml and scrapes public CXS
endpoints without changing JobSpy behavior.
"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy.orm import Session

from app.connectors.jobspy_connector import (
    NormalizedJob,
    scrape_source,
)
from app.connectors.workday_connector import scrape_workday_employer
from app.models.job import Job
from app.schemas.job import DiscoverRequest, DiscoverResponse, JobOut, SourceStat
from app.services.deduplication import normalize_job_url
from app.services.discovery_sources import (
    get_discovery_sources,
    is_jobspy_source,
    is_workday_source,
)
from app.services.location_filter import location_ok
from app.utils.employers_config import get_enabled_employers, load_employers_config
from app.utils.search_config import glassdoor_location_for, load_search_config

logger = logging.getLogger(__name__)


async def discover_jobs(db: Session, request: DiscoverRequest) -> DiscoverResponse:
    """
    Run discovery for each selected source.

    Blocking connector work runs in a thread pool so FastAPI's event loop
    stays responsive. Source failures are isolated.
    """
    cfg = load_search_config()
    defaults = cfg.get("defaults") or {}
    glassdoor_map = cfg.get("glassdoor_location_map") or {}
    accept_locs = cfg.get("location_accept") or []
    reject_locs = cfg.get("location_reject_non_remote") or []

    keywords = _resolve_keywords(request, cfg)
    location_entries = _resolve_locations(request, cfg)
    sources = _resolve_sources(request, cfg)

    results_per_keyword = (
        request.results_per_keyword
        if request.results_per_keyword is not None
        else int(defaults.get("results_per_site", 10))
    )
    country = request.country or defaults.get("country_indeed") or "India"
    hours_old = int(defaults.get("hours_old", 72))
    max_retries = int(defaults.get("max_retries", 2))
    retry_backoff = float(defaults.get("retry_backoff_seconds", 2.0))

    logger.info(
        "Discovery started: keywords=%s locations=%s sources=%s "
        "results_per_keyword=%s country=%r",
        keywords,
        [loc["location"] for loc in location_entries],
        sources,
        results_per_keyword,
        country,
    )

    stats_by_source: dict[str, SourceStat] = {
        name: SourceStat(source=name, status="pending") for name in sources
    }

    saved_jobs: list[Job] = []
    total_fetched = 0
    total_saved = 0
    total_duplicates = 0
    total_filtered = 0

    for source in sources:
        if is_workday_source(source):
            (
                source_fetched,
                source_saved,
                source_duplicates,
                source_filtered,
                source_empty,
                source_error_count,
                errors,
                employer_notes,
            ) = await _run_workday_source(
                db,
                keywords=keywords,
                location_entries=location_entries,
                results_per_keyword=results_per_keyword,
                accept_locs=accept_locs,
                reject_locs=reject_locs,
                saved_jobs=saved_jobs,
            )
        elif is_jobspy_source(source):
            (
                source_fetched,
                source_saved,
                source_duplicates,
                source_filtered,
                source_empty,
                source_error_count,
                errors,
                employer_notes,
            ) = await _run_jobspy_source(
                db,
                source=source,
                keywords=keywords,
                location_entries=location_entries,
                results_per_keyword=results_per_keyword,
                country=country,
                hours_old=hours_old,
                max_retries=max_retries,
                retry_backoff=retry_backoff,
                glassdoor_map=glassdoor_map,
                accept_locs=accept_locs,
                reject_locs=reject_locs,
                saved_jobs=saved_jobs,
            )
        else:
            logger.warning("Skipping unknown source: %s", source)
            continue

        try:
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.exception("Database commit failed for source=%s", source)
            stats_by_source[source].status = "error"
            stats_by_source[source].message = f"Database commit failed: {exc}"
            continue

        total_fetched += source_fetched
        total_saved += source_saved
        total_duplicates += source_duplicates
        total_filtered += source_filtered

        stat = stats_by_source[source]
        stat.fetched = source_fetched
        stat.saved = source_saved
        stat.duplicates = source_duplicates
        stat.filtered = source_filtered
        stat.empty = source_empty
        stat.errors = source_error_count

        message_parts = list(employer_notes)
        if errors:
            message_parts.extend(errors)

        if source_error_count and source_fetched == 0:
            stat.status = "error"
            stat.message = "; ".join(message_parts) if message_parts else "Source error"
        elif source_error_count:
            stat.status = "partial"
            stat.message = "; ".join(message_parts) if message_parts else None
        elif source_fetched == 0 and source_empty and not source_filtered:
            stat.status = "empty"
            if is_workday_source(source):
                stat.message = "; ".join(message_parts) if message_parts else (
                    "Workday returned 0 jobs"
                )
            else:
                stat.message = "JobSpy returned 0 rows (no attrs error)"
        elif source_saved == 0 and source_duplicates > 0 and source_fetched > 0:
            stat.status = "ok"
            base = (
                f"All {source_duplicates} jobs were duplicates "
                "(already saved); no new rows inserted"
            )
            stat.message = (
                f"{base}; " + "; ".join(message_parts) if message_parts else base
            )
        else:
            stat.status = "ok"
            stat.message = "; ".join(message_parts) if message_parts else None

        logger.info(
            "Source complete: source=%s status=%s fetched=%s saved=%s "
            "duplicates=%s filtered=%s empty=%s errors=%s message=%s",
            source,
            stat.status,
            source_fetched,
            source_saved,
            source_duplicates,
            source_filtered,
            source_empty,
            source_error_count,
            stat.message,
        )

    logger.info(
        "Discovery finished: fetched=%s saved=%s duplicates=%s filtered=%s",
        total_fetched,
        total_saved,
        total_duplicates,
        total_filtered,
    )

    return DiscoverResponse(
        jobs=[JobOut.model_validate(job) for job in saved_jobs],
        stats=list(stats_by_source.values()),
        total_fetched=total_fetched,
        total_saved=total_saved,
        total_duplicates=total_duplicates,
        total_filtered=total_filtered,
        supported_sources=get_discovery_sources(),
    )


async def _run_jobspy_source(
    db: Session,
    *,
    source: str,
    keywords: list[str],
    location_entries: list[dict],
    results_per_keyword: int,
    country: str,
    hours_old: int,
    max_retries: int,
    retry_backoff: float,
    glassdoor_map: dict,
    accept_locs: list[str],
    reject_locs: list[str],
    saved_jobs: list[Job],
) -> tuple[int, int, int, int, int, int, list[str], list[str]]:
    """Existing JobSpy path — behavior preserved."""
    source_fetched = 0
    source_saved = 0
    source_duplicates = 0
    source_filtered = 0
    source_empty = 0
    source_error_count = 0
    errors: list[str] = []

    for location_entry in location_entries:
        location = location_entry["location"]
        remote_flag = bool(location_entry.get("remote", False))
        scrape_location = location
        if source == "glassdoor":
            scrape_location = glassdoor_location_for(location, glassdoor_map)
            logger.info(
                "Glassdoor location simplified: %r -> %r",
                location,
                scrape_location,
            )
        elif source == "naukri":
            # Naukri is India-focused; reuse city-first map (no country_indeed).
            scrape_location = glassdoor_location_for(location, glassdoor_map)
            logger.info(
                "Naukri location simplified: %r -> %r",
                location,
                scrape_location,
            )

        for keyword in keywords:
            jobs, error, raw_count = await asyncio.to_thread(
                scrape_source,
                site=source,
                keyword=keyword,
                location=scrape_location,
                results_wanted=results_per_keyword,
                country=country,
                hours_old=hours_old,
                is_remote=remote_flag,
                max_retries=max_retries,
                retry_backoff_seconds=retry_backoff,
            )

            if error:
                source_error_count += 1
                logger.error(
                    "Source error: source=%s keyword=%r location=%r error=%s raw_count=%s",
                    source,
                    keyword,
                    scrape_location,
                    error,
                    raw_count,
                )
                errors.append(f"{keyword} @ {scrape_location}: {error}")
                continue

            if raw_count == 0 and not jobs:
                source_empty += 1
                logger.info(
                    "Source empty (no attrs error): source=%s keyword=%r location=%r",
                    source,
                    keyword,
                    scrape_location,
                )
                continue

            kept: list[NormalizedJob] = []
            for raw in jobs:
                if location_ok(raw.location, accept_locs, reject_locs):
                    kept.append(raw)
                else:
                    source_filtered += 1
                    logger.debug(
                        "Filtered by location: source=%s location=%r url=%s",
                        source,
                        raw.location,
                        raw.job_url,
                    )

            source_fetched += len(kept)
            for raw in kept:
                job, is_duplicate = _save_job(db, raw)
                if is_duplicate:
                    source_duplicates += 1
                elif job is not None:
                    source_saved += 1
                    saved_jobs.append(job)

    return (
        source_fetched,
        source_saved,
        source_duplicates,
        source_filtered,
        source_empty,
        source_error_count,
        errors,
        [],
    )


async def _run_workday_source(
    db: Session,
    *,
    keywords: list[str],
    location_entries: list[dict],
    results_per_keyword: int,
    accept_locs: list[str],
    reject_locs: list[str],
    saved_jobs: list[Job],
) -> tuple[int, int, int, int, int, int, list[str], list[str]]:
    """Workday path: each enabled employer × location × keyword."""
    employers_cfg = load_employers_config()
    employers = get_enabled_employers()
    defaults = employers_cfg.get("defaults") or {}

    source_fetched = 0
    source_saved = 0
    source_duplicates = 0
    source_filtered = 0
    source_empty = 0
    source_error_count = 0
    errors: list[str] = []
    employer_notes: list[str] = []

    if not employers:
        source_error_count += 1
        errors.append("No enabled employers in employers.yaml")
        return (
            source_fetched,
            source_saved,
            source_duplicates,
            source_filtered,
            source_empty,
            source_error_count,
            errors,
            employer_notes,
        )

    employer_totals: dict[str, dict[str, int]] = {
        e["name"]: {"fetched": 0, "saved": 0, "duplicates": 0, "filtered": 0, "errors": 0}
        for e in employers
    }

    for employer in employers:
        name = employer["name"]
        for location_entry in location_entries:
            location = location_entry["location"]
            for keyword in keywords:
                result = await asyncio.to_thread(
                    scrape_workday_employer,
                    company=name,
                    career_portal_url=employer["career_portal_url"],
                    keyword=keyword,
                    location=location,
                    results_wanted=results_per_keyword,
                    tenant=employer.get("tenant"),
                    site=employer.get("site"),
                    page_limit=int(defaults.get("page_limit", 20)),
                    max_pages=int(defaults.get("max_pages", 3)),
                    request_timeout=float(defaults.get("request_timeout_seconds", 20)),
                    request_gap_seconds=float(defaults.get("request_gap_seconds", 1.5)),
                    fetch_details=bool(defaults.get("fetch_details", True)),
                    max_retries=int(defaults.get("max_retries", 1)),
                    retry_backoff_seconds=float(
                        defaults.get("retry_backoff_seconds", 2.0)
                    ),
                )

                if result.error and result.status == "error" and result.fetched == 0:
                    source_error_count += 1
                    employer_totals[name]["errors"] += 1
                    errors.append(
                        f"{name} / {keyword} @ {location}: {result.error}"
                    )
                    continue

                if result.fetched == 0 and result.status == "empty":
                    source_empty += 1
                    continue

                kept: list[NormalizedJob] = []
                for raw in result.jobs:
                    if location_ok(raw.location, accept_locs, reject_locs):
                        kept.append(raw)
                    else:
                        source_filtered += 1
                        employer_totals[name]["filtered"] += 1

                source_fetched += len(kept)
                employer_totals[name]["fetched"] += len(kept)
                for raw in kept:
                    job, is_duplicate = _save_job(db, raw)
                    if is_duplicate:
                        source_duplicates += 1
                        employer_totals[name]["duplicates"] += 1
                    elif job is not None:
                        source_saved += 1
                        employer_totals[name]["saved"] += 1
                        saved_jobs.append(job)

    for name, totals in employer_totals.items():
        employer_notes.append(
            (
                f"{name}: fetched={totals['fetched']} saved={totals['saved']} "
                f"duplicates={totals['duplicates']} filtered={totals['filtered']} "
                f"errors={totals['errors']}"
            )
        )

    return (
        source_fetched,
        source_saved,
        source_duplicates,
        source_filtered,
        source_empty,
        source_error_count,
        errors,
        employer_notes,
    )


def _resolve_keywords(request: DiscoverRequest, cfg: dict) -> list[str]:
    if request.keywords:
        return list(request.keywords)
    queries = cfg.get("queries") or []
    keywords = [q["query"] for q in queries if q.get("query")]
    if not keywords:
        raise ValueError(
            "No keywords provided and searches.yaml has no queries configured"
        )
    return keywords


def _resolve_locations(request: DiscoverRequest, cfg: dict) -> list[dict]:
    """
    Build per-city location entries. Never combine cities into one string.
    """
    if request.locations:
        return [{"location": loc, "remote": "remote" in loc.lower()} for loc in request.locations]

    if request.location:
        return [
            {
                "location": request.location,
                "remote": "remote" in request.location.lower(),
            }
        ]

    configured = cfg.get("locations") or []
    if configured:
        return configured

    return [{"location": "India", "remote": False}]


def _resolve_sources(request: DiscoverRequest, cfg: dict) -> list[str]:
    supported = set(get_discovery_sources())
    selected = request.sources or cfg.get("sites") or get_discovery_sources()
    sources = [s.strip().lower() for s in selected if s.strip().lower() in supported]
    unknown = [s for s in selected if s.strip().lower() not in supported]
    for name in unknown:
        logger.warning("Skipping unsupported source: %s", name)
    if not sources:
        sources = [s for s in get_discovery_sources() if is_jobspy_source(s)]
    return sources


def _save_job(db: Session, raw: NormalizedJob) -> tuple[Job | None, bool]:
    """Insert a job if its normalized URL is new. Returns (job, is_duplicate).

    On duplicate: never replace a better/longer description with empty or
    shorter text. May fill an empty description and empty structured fields
    from the new JobSpy payload (additive merge only).
    """
    normalized = normalize_job_url(raw.job_url)
    if not normalized:
        return None, False

    existing = db.query(Job).filter(Job.normalized_url == normalized).first()
    if existing:
        if _merge_discovered_into_existing(existing, raw):
            db.add(existing)
            db.flush()
        return None, True

    job = Job(
        title=raw.title,
        company=raw.company,
        location=raw.location,
        job_url=raw.job_url,
        apply_url=raw.apply_url,
        description=raw.description,
        salary=raw.salary,
        salary_min=raw.salary_min,
        salary_max=raw.salary_max,
        salary_currency=raw.salary_currency,
        job_type=raw.job_type,
        source=raw.source,
        is_remote=raw.is_remote,
        search_keyword=raw.search_keyword,
        normalized_url=normalized,
    )
    db.add(job)
    db.flush()
    return job, False


def _merge_discovered_into_existing(existing: Job, raw: NormalizedJob) -> bool:
    """Fill gaps on a duplicate URL. Never clobber better existing values."""
    changed = False

    new_desc = (raw.description or "").strip()
    old_desc = (existing.description or "").strip()
    if new_desc and not old_desc:
        existing.description = raw.description
        changed = True
    # Never overwrite a non-empty description with empty or shorter text.

    def fill_empty(attr: str, value) -> None:
        nonlocal changed
        if value is None or value == "":
            return
        current = getattr(existing, attr, None)
        if current is None or current == "":
            setattr(existing, attr, value)
            changed = True

    fill_empty("apply_url", raw.apply_url)
    fill_empty("salary", raw.salary)
    fill_empty("salary_min", raw.salary_min)
    fill_empty("salary_max", raw.salary_max)
    fill_empty("salary_currency", raw.salary_currency)
    fill_empty("job_type", raw.job_type)
    if raw.is_remote and not existing.is_remote:
        existing.is_remote = True
        changed = True
    fill_empty("search_keyword", raw.search_keyword)
    return changed


def list_jobs(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    source: str | None = None,
) -> tuple[list[Job], int]:
    """Return paginated saved jobs with optional source filter."""
    query = db.query(Job)
    if source:
        query = query.filter(Job.source == source.strip().lower())

    total = query.count()
    items = (
        query.order_by(Job.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return items, total
