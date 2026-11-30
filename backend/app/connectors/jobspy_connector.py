"""
Reusable JobSpy connector for CareerPilot:
- retries with backoff for temporary failures
- Glassdoor uses a simplified location (caller supplies it)
- DataFrame.attrs["errors"] treated as real source errors
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

import pandas as pd
from jobspy import scrape_jobs
from jobspy.model import Site

logger = logging.getLogger(__name__)

REQUESTED_SOURCES = ["indeed", "linkedin", "glassdoor", "google", "naukri"]

# JobSpy's Google scraper uses plain HTTP. Google Jobs now returns a JS
# bootstrap shell ("Please click here if you are not redirected…") without the
# markers JobSpy parses (data-async-fc / 520084652). Argument tweaks cannot fix
# this. Paid browser APIs (e.g. Apify) would work but are out of scope without
# explicit approval. Keep Google registered so callers get a clear error.
GOOGLE_JOBS_STATUS = "unavailable"
GOOGLE_UNAVAILABLE_MESSAGE = (
    "Google Jobs is currently unavailable via JobSpy: Google serves a "
    "JavaScript-only results shell, so the HTTP scraper receives no job data "
    "(no data-async-fc / 520084652 markers). This is not an empty search. "
    "A browser-rendered or paid Jobs API would be required; none is configured."
)

RETRYABLE_ERROR_MARKERS = (
    "timeout",
    "timed out",
    "connection",
    "temporarily",
    "503",
    "502",
    "504",
    "429",
    "reset",
    "unavailable",
    "refused",
)

# JobSpy 1.5.0: Indeed returns description.html with the GraphQL search.
# LinkedIn / Glassdoor / Naukri only populate description when
# fetch_description=True (extra per-job or batched detail requests).
# ZipRecruiter/BDJobs also honor the flag but are not CareerPilot sources.
SITES_NEEDING_DESCRIPTION_FETCH = frozenset({"linkedin", "glassdoor", "naukri"})


@dataclass
class NormalizedJob:
    """Consistent job payload used by the discovery service."""

    title: str
    company: str
    location: str | None
    job_url: str
    apply_url: str | None
    description: str | None
    salary: str | None
    job_type: str | None
    source: str
    is_remote: bool = False
    search_keyword: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None


def get_supported_sources() -> list[str]:
    """Return CareerPilot sources that exist in the installed JobSpy version."""
    available = {site.value for site in Site}
    return [name for name in REQUESTED_SOURCES if name in available]


def resolve_country(location: str | None, country: str | None = None) -> str:
    """Resolve JobSpy country_indeed (Indeed/Glassdoor)."""
    if country:
        return country
    if location and "india" in location.lower():
        return "India"
    return "USA"


def scrape_source(
    *,
    site: str,
    keyword: str,
    location: str | None,
    results_wanted: int,
    country: str | None = None,
    hours_old: int | None = None,
    is_remote: bool = False,
    max_retries: int = 2,
    retry_backoff_seconds: float = 2.0,
) -> tuple[list[NormalizedJob], str | None, int]:
    """
    Scrape one JobSpy source for one keyword/location.

    Returns (jobs, error_message, raw_count).
    On failure: jobs=[], error_message set, raw_count=0.
    Blocking — call via asyncio.to_thread from FastAPI.
    """
    site = site.strip().lower()
    supported = set(get_supported_sources())
    if site not in supported:
        message = f"Unsupported source for this JobSpy version: {site}"
        logger.warning(message)
        return [], message, 0

    country_indeed = resolve_country(location, country)
    last_error: str | None = None
    attempts = max_retries + 1

    for attempt in range(1, attempts + 1):
        kwargs = _build_kwargs(
            site=site,
            keyword=keyword,
            location=location,
            results_wanted=results_wanted,
            country_indeed=country_indeed,
            hours_old=hours_old,
            is_remote=is_remote,
        )

        logger.info(
            "JobSpy params: site=%s keyword=%r location=%r country_indeed=%s "
            "results_wanted=%s hours_old=%s is_remote=%s attempt=%s/%s kwargs=%s",
            site,
            keyword,
            location,
            country_indeed,
            results_wanted,
            hours_old,
            is_remote,
            attempt,
            attempts,
            {k: v for k, v in kwargs.items() if k != "verbose"},
        )

        try:
            dataframe = scrape_jobs(**kwargs)
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            logger.exception(
                "JobSpy exception: site=%s keyword=%r location=%r attempt=%s error=%s",
                site,
                keyword,
                location,
                attempt,
                last_error,
            )
            if attempt < attempts and _is_retryable(last_error):
                _sleep_backoff(attempt, retry_backoff_seconds)
                continue
            return [], last_error, 0

        raw_count = 0 if dataframe is None else len(dataframe)
        attrs_errors = _extract_attrs_errors(dataframe, site)
        attrs_warnings = _extract_attrs_warnings(dataframe, site)

        logger.info(
            "JobSpy raw results: site=%s keyword=%r location=%r raw_count=%s "
            "attrs_errors=%s attrs_warnings=%s",
            site,
            keyword,
            location,
            raw_count,
            attrs_errors,
            attrs_warnings,
        )

        if attrs_errors:
            last_error = _clarify_google_error(site, attrs_errors)
            logger.error(
                "JobSpy attrs error: site=%s keyword=%r location=%r error=%s",
                site,
                keyword,
                location,
                last_error,
            )
            if attempt < attempts and _is_retryable(attrs_errors):
                _sleep_backoff(attempt, retry_backoff_seconds)
                continue
            # Never report this as a clean empty search
            return [], last_error, raw_count

        if dataframe is None or raw_count == 0:
            logger.info(
                "JobSpy empty DataFrame with no attrs error: site=%s keyword=%r location=%r",
                site,
                keyword,
                location,
            )
            return [], None, 0

        jobs, dropped = _normalize_dataframe(dataframe, keyword)
        logger.info(
            "JobSpy normalized: site=%s keyword=%r location=%r raw_count=%s "
            "kept=%s dropped=%s",
            site,
            keyword,
            location,
            raw_count,
            len(jobs),
            dropped,
        )
        return jobs, None, raw_count

    return [], last_error or "JobSpy failed after retries", 0


def _build_kwargs(
    *,
    site: str,
    keyword: str,
    location: str | None,
    results_wanted: int,
    country_indeed: str,
    hours_old: int | None,
    is_remote: bool,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "site_name": [site],
        "search_term": keyword,
        "results_wanted": results_wanted,
        "description_format": "markdown",
        "verbose": 0,
        # Indeed already embeds descriptions in search GraphQL — avoid an
        # extra blocked HTML round-trip. Other boards need detail fetches.
        "fetch_description": site in SITES_NEEDING_DESCRIPTION_FETCH,
    }

    if location:
        kwargs["location"] = location

    # country_indeed mainly matters for Indeed/Glassdoor — never for Naukri
    if site in {"indeed", "glassdoor"}:
        kwargs["country_indeed"] = country_indeed

    if hours_old is not None:
        kwargs["hours_old"] = hours_old

    if is_remote:
        kwargs["is_remote"] = True

    if site == "google":
        # Prefer JobSpy's native query shape ("… jobs near …"). When
        # google_search_term is set it fully replaces search_term/location
        # composition inside JobSpy's Google scraper. Live probes show Google
        # still returns a JS shell either way — kept for correctness if JobSpy
        # or Google HTML parsing recovers.
        place = location or country_indeed
        kwargs["google_search_term"] = f"{keyword} jobs near {place}"
        # Google search cards do not carry usable descriptions via JobSpy.
        kwargs["fetch_description"] = False

    # Naukri is India-specific; do not inject unrelated country configuration.
    if site == "naukri":
        kwargs.pop("country_indeed", None)

    return kwargs


def _clarify_google_error(site: str, message: str) -> str:
    """Rewrite known Google scraper failures into an actionable unavailable reason."""
    if site != "google":
        return message
    lower = (message or "").lower()
    if (
        "no job data returned" in lower
        or "initial cursor not found" in lower
        or "enable javascript" in lower
        or "enablejs" in lower
    ):
        return GOOGLE_UNAVAILABLE_MESSAGE
    return message


def is_google_jobs_unavailable() -> bool:
    """CareerPilot treats JobSpy Google Jobs as unavailable until JS rendering works."""
    return GOOGLE_JOBS_STATUS == "unavailable"


def _normalize_dataframe(
    dataframe: pd.DataFrame,
    keyword: str,
) -> tuple[list[NormalizedJob], int]:
    jobs: list[NormalizedJob] = []
    dropped = 0
    for _, row in dataframe.iterrows():
        job = _row_to_job(row, keyword)
        if job is None:
            dropped += 1
            logger.warning(
                "Dropped JobSpy row missing required fields: title=%r company=%r job_url=%r",
                row.get("title"),
                row.get("company"),
                row.get("job_url"),
            )
            continue
        jobs.append(job)
    return jobs, dropped


def _row_to_job(row: pd.Series, keyword: str) -> NormalizedJob | None:
    title = _clean(row.get("title"))
    job_url = _clean(row.get("job_url"))
    if not title or not job_url:
        return None

    company = _clean(row.get("company")) or "Unknown"
    apply_url = _clean(row.get("job_url_direct")) or job_url
    source = _clean(row.get("site")) or "unknown"
    location = _clean(row.get("location"))
    is_remote = _as_bool(row.get("is_remote"))

    if is_remote and location and "(remote)" not in location.lower():
        location = f"{location} (Remote)"
    elif is_remote and not location:
        location = "Remote"

    salary_min, salary_max, salary_currency = _structured_salary(row)
    return NormalizedJob(
        title=title,
        company=company,
        location=location,
        job_url=job_url,
        apply_url=apply_url,
        # Keep JobSpy's full description (GraphQL HTML→markdown for Indeed).
        description=_description_from_value(row.get("description")),
        salary=_format_salary(row),
        job_type=_format_job_type(row.get("job_type")),
        source=source,
        is_remote=is_remote or ("remote" in (location or "").lower()),
        search_keyword=keyword,
        salary_min=salary_min,
        salary_max=salary_max,
        salary_currency=salary_currency,
    )


def _extract_attrs_errors(dataframe: pd.DataFrame | None, site: str) -> str | None:
    if dataframe is None:
        return None
    errors = (getattr(dataframe, "attrs", None) or {}).get("errors") or {}
    if not errors:
        return None
    if site in errors and errors[site]:
        return str(errors[site])
    parts = [f"{name}: {message}" for name, message in errors.items() if message]
    return "; ".join(parts) if parts else None


def _extract_attrs_warnings(dataframe: pd.DataFrame | None, site: str) -> str | None:
    if dataframe is None:
        return None
    warnings_map = (getattr(dataframe, "attrs", None) or {}).get("warnings") or {}
    if not warnings_map:
        return None
    if site in warnings_map and warnings_map[site]:
        return str(warnings_map[site])
    parts = [f"{name}: {message}" for name, message in warnings_map.items() if message]
    return "; ".join(parts) if parts else None


def _is_retryable(message: str) -> bool:
    lower = message.lower()
    return any(marker in lower for marker in RETRYABLE_ERROR_MARKERS)


def _sleep_backoff(attempt: int, base_seconds: float) -> None:
    delay = base_seconds * attempt
    logger.info("Retrying after %.1fs (temporary failure)", delay)
    time.sleep(delay)


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    return text


def _description_from_value(value: Any) -> str | None:
    """
    Preserve the full JobSpy description.

    Only drops None/NaN/empty; does not truncate. Internal newlines and
    markdown formatting from description_format=markdown are kept.
    """
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    text = str(value)
    stripped = text.strip()
    if not stripped or stripped.lower() == "nan":
        return None
    return stripped


def _as_bool(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, float) and pd.isna(value):
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes"}


def _format_job_type(value: Any) -> str | None:
    return _clean(value)


def _format_salary(row: pd.Series) -> str | None:
    minimum = row.get("min_amount")
    maximum = row.get("max_amount")
    currency = _clean(row.get("currency")) or ""
    # Interval is folded into the human-readable string; Job has no interval column.
    interval = _clean(row.get("interval")) or ""

    min_text = _clean(minimum)
    max_text = _clean(maximum)
    if min_text is None and max_text is None:
        return None

    try:
        if min_text and max_text:
            amount = f"{int(float(min_text)):,}-{int(float(max_text)):,}"
        elif min_text:
            amount = f"{int(float(min_text)):,}"
        else:
            amount = f"{int(float(max_text)):,}"
    except ValueError:
        if min_text and max_text:
            amount = f"{min_text} - {max_text}"
        else:
            amount = min_text or max_text or ""

    salary = f"{currency}{amount}" if currency else amount
    if interval:
        salary = f"{salary}/{interval}"
    return salary


def _structured_salary(
    row: pd.Series,
) -> tuple[float | None, float | None, str | None]:
    """Map JobSpy min_amount / max_amount / currency; ignore NaN safely."""
    salary_min = _as_float(row.get("min_amount"))
    salary_max = _as_float(row.get("max_amount"))
    salary_currency = _clean(row.get("currency"))
    return salary_min, salary_max, salary_currency


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
