"""
Config-driven discovery orchestration for CareerPilot.

JobSpy boards (Indeed/LinkedIn/Glassdoor/Google) keep their existing path.
Workday is a second source that reads employers.yaml and scrapes public CXS
endpoints without changing JobSpy behavior.

All sources share a request-scoped location gate before persistence.
"""

from __future__ import annotations

import asyncio
import json
import logging

from sqlalchemy.orm import Session

from app.connectors.jobspy_connector import (
    NormalizedJob,
    scrape_source,
)
from app.connectors.workday_connector import scrape_workday_employer
from app.models.discovery import DiscoveryRun, DiscoveryRunJob
from app.models.job import Job
from app.schemas.job import (
    DiscoverJobOut,
    DiscoverRequest,
    DiscoverResponse,
    JobOut,
    SourceStat,
)
from app.services.deduplication import normalize_job_url
from app.services.discovery_sources import (
    get_discovery_sources,
    is_jobspy_source,
    is_workday_source,
)
from app.services.location_filter import (
    LocationPolicy,
    build_location_policy,
    evaluate_job_location,
)
from app.utils.employers_config import get_enabled_employers, load_employers_config
from app.utils.search_config import glassdoor_location_for, load_search_config

logger = logging.getLogger(__name__)


class _SourceCounters:
    __slots__ = (
        "fetched",
        "saved",
        "duplicates",
        "filtered",
        "empty",
        "errors",
        "accepted",
        "rejected_wrong_location",
        "rejected_missing_location",
        "rejected_remote",
        "messages",
        "employer_notes",
    )

    def __init__(self) -> None:
        self.fetched = 0
        self.saved = 0
        self.duplicates = 0
        self.filtered = 0
        self.empty = 0
        self.errors = 0
        self.accepted = 0
        self.rejected_wrong_location = 0
        self.rejected_missing_location = 0
        self.rejected_remote = 0
        self.messages: list[str] = []
        self.employer_notes: list[str] = []


async def discover_jobs(db: Session, request: DiscoverRequest) -> DiscoverResponse:
    """
    Run discovery for each selected source.

    Blocking connector work runs in a thread pool so FastAPI's event loop
    stays responsive. Source failures are isolated.
    """
    cfg = load_search_config()
    defaults = cfg.get("defaults") or {}
    glassdoor_map = cfg.get("glassdoor_location_map") or {}
    aliases_config = cfg.get("location_aliases") or {}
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

    policies = [
        build_location_policy(
            entry["location"],
            remote_requested=bool(entry.get("remote", False)),
            aliases_config=aliases_config,
            reject_phrases=reject_locs,
        )
        for entry in location_entries
    ]

    requested_location_labels = [p.requested_location for p in policies]
    remote_any = any(p.remote_requested for p in policies)

    discovery_run = DiscoveryRun(
        requested_locations=json.dumps(requested_location_labels),
        keywords=json.dumps(keywords),
        sources=json.dumps(sources),
        remote_requested=remote_any,
        country=country,
    )
    db.add(discovery_run)
    db.flush()

    logger.info(
        "Discovery started: run_id=%s keywords=%s locations=%s sources=%s "
        "results_per_keyword=%s country=%r",
        discovery_run.id,
        keywords,
        requested_location_labels,
        sources,
        results_per_keyword,
        country,
    )

    stats_by_source: dict[str, SourceStat] = {
        name: SourceStat(source=name, status="pending") for name in sources
    }

    run_jobs: list[DiscoverJobOut] = []
    total_fetched = 0
    total_saved = 0
    total_duplicates = 0
    total_filtered = 0
    total_rejected_wrong = 0
    total_rejected_missing = 0
    total_rejected_remote = 0

    for source in sources:
        counters = _SourceCounters()
        if is_workday_source(source):
            await _run_workday_source(
                db,
                discovery_run=discovery_run,
                keywords=keywords,
                location_entries=location_entries,
                policies=policies,
                results_per_keyword=results_per_keyword,
                counters=counters,
                run_jobs=run_jobs,
            )
        elif is_jobspy_source(source):
            await _run_jobspy_source(
                db,
                discovery_run=discovery_run,
                source=source,
                keywords=keywords,
                location_entries=location_entries,
                policies=policies,
                results_per_keyword=results_per_keyword,
                country=country,
                hours_old=hours_old,
                max_retries=max_retries,
                retry_backoff=retry_backoff,
                glassdoor_map=glassdoor_map,
                counters=counters,
                run_jobs=run_jobs,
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

        total_fetched += counters.fetched
        total_saved += counters.saved
        total_duplicates += counters.duplicates
        total_filtered += counters.filtered
        total_rejected_wrong += counters.rejected_wrong_location
        total_rejected_missing += counters.rejected_missing_location
        total_rejected_remote += counters.rejected_remote

        stat = stats_by_source[source]
        stat.fetched = counters.fetched
        stat.saved = counters.saved
        stat.duplicates = counters.duplicates
        stat.filtered = counters.filtered
        stat.empty = counters.empty
        stat.errors = counters.errors
        stat.accepted = counters.accepted
        stat.rejected_wrong_location = counters.rejected_wrong_location
        stat.rejected_missing_location = counters.rejected_missing_location
        stat.rejected_remote = counters.rejected_remote

        message_parts = list(counters.employer_notes) + list(counters.messages)

        if counters.errors and counters.fetched == 0 and counters.accepted == 0:
            stat.status = "error"
            stat.message = "; ".join(message_parts) if message_parts else "Source error"
        elif counters.errors:
            stat.status = "partial"
            stat.message = "; ".join(message_parts) if message_parts else None
        elif (
            counters.fetched == 0
            and counters.empty
            and not counters.filtered
            and not counters.accepted
        ):
            stat.status = "empty"
            if is_workday_source(source):
                stat.message = "; ".join(message_parts) if message_parts else (
                    "Workday returned 0 jobs"
                )
            else:
                stat.message = "JobSpy returned 0 rows (no attrs error)"
        elif counters.saved == 0 and counters.duplicates > 0 and counters.accepted > 0:
            stat.status = "ok"
            base = (
                f"All {counters.duplicates} accepted jobs were duplicates "
                "(already saved); associated with this discovery run"
            )
            stat.message = (
                f"{base}; " + "; ".join(message_parts) if message_parts else base
            )
        else:
            stat.status = "ok"
            stat.message = "; ".join(message_parts) if message_parts else None

        logger.info(
            "Source complete: source=%s status=%s fetched=%s accepted=%s saved=%s "
            "duplicates=%s filtered=%s wrong=%s missing=%s remote=%s empty=%s "
            "errors=%s message=%s",
            source,
            stat.status,
            counters.fetched,
            counters.accepted,
            counters.saved,
            counters.duplicates,
            counters.filtered,
            counters.rejected_wrong_location,
            counters.rejected_missing_location,
            counters.rejected_remote,
            counters.empty,
            counters.errors,
            stat.message,
        )

    discovery_run.total_fetched = total_fetched
    discovery_run.total_saved = total_saved
    discovery_run.total_duplicates = total_duplicates
    discovery_run.total_filtered = total_filtered
    discovery_run.rejected_wrong_location = total_rejected_wrong
    discovery_run.rejected_missing_location = total_rejected_missing
    discovery_run.rejected_remote = total_rejected_remote
    db.add(discovery_run)
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed to finalize discovery_run id=%s", discovery_run.id)

    logger.info(
        "Discovery finished: run_id=%s fetched=%s saved=%s duplicates=%s "
        "filtered=%s wrong=%s missing=%s remote=%s",
        discovery_run.id,
        total_fetched,
        total_saved,
        total_duplicates,
        total_filtered,
        total_rejected_wrong,
        total_rejected_missing,
        total_rejected_remote,
    )

    return DiscoverResponse(
        jobs=run_jobs,
        stats=list(stats_by_source.values()),
        total_fetched=total_fetched,
        total_saved=total_saved,
        total_duplicates=total_duplicates,
        total_filtered=total_filtered,
        supported_sources=get_discovery_sources(),
        discovery_run_id=discovery_run.id,
        requested_locations=requested_location_labels,
        previously_saved_count=total_duplicates,
        rejected_wrong_location=total_rejected_wrong,
        rejected_missing_location=total_rejected_missing,
        rejected_remote=total_rejected_remote,
    )


async def _run_jobspy_source(
    db: Session,
    *,
    discovery_run: DiscoveryRun,
    source: str,
    keywords: list[str],
    location_entries: list[dict],
    policies: list[LocationPolicy],
    results_per_keyword: int,
    country: str,
    hours_old: int,
    max_retries: int,
    retry_backoff: float,
    glassdoor_map: dict,
    counters: _SourceCounters,
    run_jobs: list[DiscoverJobOut],
) -> None:
    """JobSpy path with request-scoped location gate before save."""
    for location_entry, policy in zip(location_entries, policies, strict=True):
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
                counters.errors += 1
                logger.error(
                    "Source error: source=%s keyword=%r location=%r error=%s raw_count=%s",
                    source,
                    keyword,
                    scrape_location,
                    error,
                    raw_count,
                )
                counters.messages.append(f"{keyword} @ {scrape_location}: {error}")
                continue

            if raw_count == 0 and not jobs:
                counters.empty += 1
                logger.info(
                    "Source empty (no attrs error): source=%s keyword=%r location=%r",
                    source,
                    keyword,
                    scrape_location,
                )
                continue

            counters.fetched += len(jobs)
            for raw in jobs:
                _accept_or_reject_job(
                    db,
                    discovery_run=discovery_run,
                    raw=raw,
                    policy=policy,
                    counters=counters,
                    run_jobs=run_jobs,
                )


async def _run_workday_source(
    db: Session,
    *,
    discovery_run: DiscoveryRun,
    keywords: list[str],
    location_entries: list[dict],
    policies: list[LocationPolicy],
    results_per_keyword: int,
    counters: _SourceCounters,
    run_jobs: list[DiscoverJobOut],
) -> None:
    """Workday path: soft searchText location + hard persist-time gate."""
    employers_cfg = load_employers_config()
    employers = get_enabled_employers()
    defaults = employers_cfg.get("defaults") or {}

    if not employers:
        counters.errors += 1
        counters.messages.append("No enabled employers in employers.yaml")
        return

    employer_totals: dict[str, dict[str, int]] = {
        e["name"]: {
            "fetched": 0,
            "saved": 0,
            "duplicates": 0,
            "filtered": 0,
            "errors": 0,
        }
        for e in employers
    }

    for employer in employers:
        name = employer["name"]
        for location_entry, policy in zip(location_entries, policies, strict=True):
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
                    counters.errors += 1
                    employer_totals[name]["errors"] += 1
                    counters.messages.append(
                        f"{name} / {keyword} @ {location}: {result.error}"
                    )
                    continue

                if result.fetched == 0 and result.status == "empty":
                    counters.empty += 1
                    continue

                counters.fetched += len(result.jobs)
                employer_totals[name]["fetched"] += len(result.jobs)
                before_saved = counters.saved
                before_dupes = counters.duplicates
                before_filtered = counters.filtered

                for raw in result.jobs:
                    _accept_or_reject_job(
                        db,
                        discovery_run=discovery_run,
                        raw=raw,
                        policy=policy,
                        counters=counters,
                        run_jobs=run_jobs,
                    )

                employer_totals[name]["saved"] += counters.saved - before_saved
                employer_totals[name]["duplicates"] += counters.duplicates - before_dupes
                employer_totals[name]["filtered"] += counters.filtered - before_filtered

    for name, totals in employer_totals.items():
        counters.employer_notes.append(
            (
                f"{name}: fetched={totals['fetched']} saved={totals['saved']} "
                f"duplicates={totals['duplicates']} filtered={totals['filtered']} "
                f"errors={totals['errors']}"
            )
        )


def _accept_or_reject_job(
    db: Session,
    *,
    discovery_run: DiscoveryRun,
    raw: NormalizedJob,
    policy: LocationPolicy,
    counters: _SourceCounters,
    run_jobs: list[DiscoverJobOut],
) -> None:
    """Shared persist-time location gate for every connector."""
    decision = evaluate_job_location(
        raw.location,
        policy,
        is_remote_flag=bool(raw.is_remote),
    )
    if not decision.accepted:
        counters.filtered += 1
        if decision.reason == "reject_missing_location":
            counters.rejected_missing_location += 1
        elif decision.reason == "reject_remote":
            counters.rejected_remote += 1
        else:
            # reject_wrong_location and reject_unrecognized
            counters.rejected_wrong_location += 1
        logger.info(
            "Filtered by location: source=%s reason=%s requested=%r location=%r url=%s",
            raw.source,
            decision.reason,
            policy.requested_location,
            raw.location,
            raw.job_url,
        )
        return

    job, is_duplicate = _save_job(db, raw)
    if job is None:
        return

    counters.accepted += 1
    associated = _associate_run_job(
        db,
        discovery_run=discovery_run,
        job=job,
        policy=policy,
        search_keyword=raw.search_keyword,
        source=raw.source,
        is_new=not is_duplicate,
    )
    if not associated:
        # Same job already linked this run (e.g. second keyword hit).
        counters.duplicates += 1
        return

    if is_duplicate:
        counters.duplicates += 1
    else:
        counters.saved += 1

    run_jobs.append(_to_discover_job_out(job, is_new=not is_duplicate, policy=policy))


def _associate_run_job(
    db: Session,
    *,
    discovery_run: DiscoveryRun,
    job: Job,
    policy: LocationPolicy,
    search_keyword: str | None,
    source: str | None,
    is_new: bool,
) -> bool:
    """Link job to discovery run. Returns False if already associated in this run."""
    existing = (
        db.query(DiscoveryRunJob)
        .filter(
            DiscoveryRunJob.discovery_run_id == discovery_run.id,
            DiscoveryRunJob.job_id == job.id,
        )
        .first()
    )
    if existing:
        return False

    link = DiscoveryRunJob(
        discovery_run_id=discovery_run.id,
        job_id=job.id,
        matched_search_location=policy.requested_location,
        search_keyword=search_keyword,
        source=source,
        is_new=is_new,
    )
    db.add(link)
    db.flush()
    return True


def _to_discover_job_out(
    job: Job,
    *,
    is_new: bool,
    policy: LocationPolicy,
) -> DiscoverJobOut:
    base = JobOut.model_validate(job).model_dump()
    return DiscoverJobOut(
        **base,
        is_new_in_run=is_new,
        matched_search_location=policy.requested_location,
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
        return [
            {"location": loc, "remote": "remote" in loc.lower()}
            for loc in request.locations
        ]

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

    Never overwrites an existing job's location with a different city from a
    later discovery run.
    """
    normalized = normalize_job_url(raw.job_url)
    if not normalized:
        return None, False

    existing = db.query(Job).filter(Job.normalized_url == normalized).first()
    if existing:
        if _merge_discovered_into_existing(existing, raw):
            db.add(existing)
            db.flush()
        return existing, True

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
    # Do not overwrite existing.location — historical location stays intact.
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
