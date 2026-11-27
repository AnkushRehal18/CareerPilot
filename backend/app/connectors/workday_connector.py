"""
Reusable Workday CXS discovery connector for CareerPilot.

Uses each employer's public myworkdayjobs.com career portal.
Does not bypass CAPTCHA, Cloudflare challenges, logins, or rate limits.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from app.connectors.jobspy_connector import NormalizedJob

logger = logging.getLogger(__name__)

SOURCE_NAME = "workday"
USER_AGENT = (
    "CareerPilotBot/0.1 (+https://localhost; Workday discovery; respectful crawler)"
)
PAGE_LIMIT_CAP = 20  # Workday often returns empty lists for larger limits


@dataclass
class WorkdayPortal:
    """Parsed public Workday career portal identity."""

    company: str
    career_portal_url: str
    host: str
    tenant: str
    site: str

    @property
    def jobs_endpoint(self) -> str:
        return f"https://{self.host}/wday/cxs/{self.tenant}/{self.site}/jobs"

    @property
    def cxs_base(self) -> str:
        return f"https://{self.host}/wday/cxs/{self.tenant}/{self.site}"

    def public_job_url(self, external_path: str) -> str:
        path = external_path if external_path.startswith("/") else f"/{external_path}"
        return f"https://{self.host}/{self.site}{path}"


@dataclass
class EmployerScrapeResult:
    employer: str
    jobs: list[NormalizedJob] = field(default_factory=list)
    fetched: int = 0
    raw_count: int = 0
    pages: int = 0
    error: str | None = None
    status: str = "ok"  # ok | empty | error


def parse_workday_portal_url(
    career_portal_url: str,
    *,
    company: str,
    tenant_override: str | None = None,
    site_override: str | None = None,
) -> WorkdayPortal:
    """
    Derive host/tenant/site from a public careers URL.

    Example:
      https://accenture.wd103.myworkdayjobs.com/en-US/AccentureCareers
      -> host=accenture.wd103.myworkdayjobs.com, tenant=accenture, site=AccentureCareers
    """
    url = (career_portal_url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid Workday portal URL: {career_portal_url!r}")

    host = parsed.netloc.lower()
    if "myworkdayjobs.com" not in host:
        raise ValueError(
            f"URL does not look like a myworkdayjobs.com portal: {career_portal_url!r}"
        )

    path_parts = [p for p in parsed.path.split("/") if p]
    # Drop locale segments like en-US / en-GB
    if path_parts and re.fullmatch(r"[a-z]{2}(?:-[A-Za-z]{2})?", path_parts[0]):
        path_parts = path_parts[1:]

    site = site_override or (path_parts[0] if path_parts else None)
    if not site:
        raise ValueError(
            f"Could not determine Workday site name from URL: {career_portal_url!r}"
        )
    # Site path after the site name (e.g. /job/...) should not be treated as site
    if site.lower() == "job" and len(path_parts) > 1:
        raise ValueError(
            f"URL looks like a single job posting, not a careers site: {career_portal_url!r}"
        )

    tenant = tenant_override or host.split(".")[0]
    if not tenant:
        raise ValueError(f"Could not determine Workday tenant from host: {host}")

    return WorkdayPortal(
        company=company,
        career_portal_url=url,
        host=host,
        tenant=tenant,
        site=site,
    )


def robots_allows_workday(url: str, *, timeout: float = 10.0) -> tuple[bool, str | None]:
    """Check robots.txt for the target URL. Returns (allowed, error_message)."""
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    parser = RobotFileParser()
    try:
        with httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            response = client.get(robots_url)
            if response.status_code == 404:
                return True, None
            if response.status_code == 429:
                return False, "robots.txt blocked (HTTP 429 / bot challenge)"
            if response.status_code >= 400:
                logger.warning(
                    "robots.txt unavailable (%s) for %s; proceeding carefully",
                    response.status_code,
                    robots_url,
                )
                return True, None
            # Challenge HTML is not a robots file
            if "text/html" in (response.headers.get("content-type") or "").lower():
                if "cf-mitigated" in {k.lower() for k in response.headers} or "challenge" in response.text.lower()[:500]:
                    return False, "robots.txt blocked by bot challenge page"
            parser.parse(response.text.splitlines())
    except Exception as exc:
        logger.warning("Could not read robots.txt at %s: %s", robots_url, exc)
        return True, None

    if not parser.can_fetch(USER_AGENT, url):
        return False, "Blocked by robots.txt"
    return True, None


def scrape_workday_employer(
    *,
    company: str,
    career_portal_url: str,
    keyword: str,
    location: str | None = None,
    results_wanted: int = 20,
    tenant: str | None = None,
    site: str | None = None,
    page_limit: int = PAGE_LIMIT_CAP,
    max_pages: int = 3,
    request_timeout: float = 20.0,
    request_gap_seconds: float = 1.5,
    fetch_details: bool = False,
    max_retries: int = 1,
    retry_backoff_seconds: float = 2.0,
    check_robots: bool = True,
) -> EmployerScrapeResult:
    """
    Discover jobs for one employer portal × keyword (and optional location text).

    Location is appended to searchText when provided (Workday has no stable
    public location facet without inspecting facets first).
    """
    result = EmployerScrapeResult(employer=company)
    try:
        portal = parse_workday_portal_url(
            career_portal_url,
            company=company,
            tenant_override=tenant,
            site_override=site,
        )
    except ValueError as exc:
        result.status = "error"
        result.error = str(exc)
        return result

    endpoint = portal.jobs_endpoint
    logger.info(
        "Workday scrape start employer=%s keyword=%r location=%r endpoint=%s",
        company,
        keyword,
        location,
        endpoint,
    )

    if check_robots:
        allowed, robots_error = robots_allows_workday(
            endpoint, timeout=min(request_timeout, 10.0)
        )
        if not allowed:
            result.status = "error"
            result.error = robots_error or "Blocked by robots.txt"
            logger.warning(
                "Workday robots block employer=%s error=%s", company, result.error
            )
            return result

    search_text = _build_search_text(keyword, location)
    limit = max(1, min(int(page_limit or PAGE_LIMIT_CAP), PAGE_LIMIT_CAP))
    max_pages = max(1, int(max_pages))
    wanted = max(1, int(results_wanted))

    seen_paths: set[str] = set()
    postings: list[dict[str, Any]] = []
    offset = 0

    for page_idx in range(max_pages):
        if len(postings) >= wanted:
            break
        payload = {
            "appliedFacets": {},
            "limit": limit,
            "offset": offset,
            "searchText": search_text,
        }
        data, error = _post_jobs_page(
            endpoint,
            payload=payload,
            timeout=request_timeout,
            max_retries=max_retries,
            retry_backoff_seconds=retry_backoff_seconds,
        )
        result.pages += 1
        if error:
            result.status = "error"
            result.error = error
            logger.error(
                "Workday page error employer=%s page=%s offset=%s error=%s",
                company,
                page_idx,
                offset,
                error,
            )
            break
        assert data is not None
        page_jobs = data.get("jobPostings") or []
        if not isinstance(page_jobs, list):
            result.status = "error"
            result.error = "Malformed response: jobPostings is not a list"
            break
        if not page_jobs:
            break

        new_on_page = 0
        for item in page_jobs:
            if not isinstance(item, dict):
                continue
            path = str(item.get("externalPath") or "").strip()
            if not path or path in seen_paths:
                continue
            seen_paths.add(path)
            postings.append(item)
            new_on_page += 1
            if len(postings) >= wanted:
                break

        # Workday may repeat the last page for large offsets — stop if no new rows
        if new_on_page == 0:
            break

        total = data.get("total")
        offset += limit
        if isinstance(total, int) and total >= 0 and offset >= total:
            break
        if page_idx + 1 < max_pages and len(postings) < wanted:
            time.sleep(max(0.0, request_gap_seconds))

    result.raw_count = len(postings)
    if result.error and not postings:
        return result

    for item in postings[:wanted]:
        detail: dict[str, Any] | None = None
        if fetch_details:
            path = str(item.get("externalPath") or "")
            detail_url = f"{portal.cxs_base}{path}"
            time.sleep(max(0.0, request_gap_seconds))
            detail, detail_error = _get_job_detail(
                detail_url,
                timeout=request_timeout,
                max_retries=max_retries,
                retry_backoff_seconds=retry_backoff_seconds,
            )
            if detail_error:
                logger.info(
                    "Workday detail skipped employer=%s path=%s error=%s",
                    company,
                    path,
                    detail_error,
                )

        job = _normalize_posting(portal, item, detail=detail, search_keyword=keyword)
        if job:
            result.jobs.append(job)

    result.fetched = len(result.jobs)
    if result.error:
        result.status = "error" if result.fetched == 0 else "ok"
    elif result.fetched == 0:
        result.status = "empty"
        result.error = None
    else:
        result.status = "ok"

    logger.info(
        "Workday scrape done employer=%s status=%s fetched=%s raw=%s pages=%s error=%s",
        company,
        result.status,
        result.fetched,
        result.raw_count,
        result.pages,
        result.error,
    )
    return result


def scrape_workday_employers(
    employers: list[dict[str, Any]],
    *,
    keyword: str,
    location: str | None = None,
    results_wanted: int = 20,
    defaults: dict[str, Any] | None = None,
) -> list[EmployerScrapeResult]:
    """Run discovery for each enabled employer config entry."""
    defaults = defaults or {}
    results: list[EmployerScrapeResult] = []
    for employer in employers:
        if not employer.get("enabled", True):
            continue
        results.append(
            scrape_workday_employer(
                company=employer["name"],
                career_portal_url=employer["career_portal_url"],
                keyword=keyword,
                location=location,
                results_wanted=results_wanted,
                tenant=employer.get("tenant"),
                site=employer.get("site"),
                page_limit=int(defaults.get("page_limit", PAGE_LIMIT_CAP)),
                max_pages=int(defaults.get("max_pages", 3)),
                request_timeout=float(defaults.get("request_timeout_seconds", 20)),
                request_gap_seconds=float(defaults.get("request_gap_seconds", 1.5)),
                fetch_details=bool(defaults.get("fetch_details", False)),
                max_retries=int(defaults.get("max_retries", 1)),
                retry_backoff_seconds=float(defaults.get("retry_backoff_seconds", 2.0)),
            )
        )
        # Gap between employers
        time.sleep(float(defaults.get("request_gap_seconds", 1.5)))
    return results


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------


def _build_search_text(keyword: str, location: str | None) -> str:
    parts = [keyword.strip()] if keyword and keyword.strip() else []
    if location and location.strip() and location.strip().lower() != "remote":
        # Use city portion only to avoid over-narrowing with country suffixes
        city = location.split(",")[0].strip()
        if city:
            parts.append(city)
    return " ".join(parts)


def _classify_http_error(status_code: int, body: str, headers: httpx.Headers) -> str:
    header_names = {k.lower() for k in headers.keys()}
    snippet = (body or "")[:400].lower()
    if status_code == 429 or "cf-mitigated" in header_names:
        return (
            f"HTTP {status_code}: bot protection / rate limit "
            "(Cloudflare challenge). Not bypassing."
        )
    if status_code in (401, 403):
        return f"HTTP {status_code}: access restricted"
    if "captcha" in snippet or "challenge" in snippet and status_code >= 400:
        return f"HTTP {status_code}: challenge page detected. Not bypassing."
    return f"HTTP {status_code}"


def _post_jobs_page(
    endpoint: str,
    *,
    payload: dict[str, Any],
    timeout: float,
    max_retries: int,
    retry_backoff_seconds: float,
) -> tuple[dict[str, Any] | None, str | None]:
    attempt = 0
    while True:
        try:
            with httpx.Client(
                timeout=timeout,
                follow_redirects=True,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
            ) as client:
                response = client.post(endpoint, json=payload)
        except httpx.TimeoutException:
            error = f"Request timed out after {timeout}s"
            if attempt < max_retries:
                attempt += 1
                time.sleep(retry_backoff_seconds * attempt)
                continue
            return None, error
        except httpx.HTTPError as exc:
            error = f"HTTP error: {exc}"
            if attempt < max_retries:
                attempt += 1
                time.sleep(retry_backoff_seconds * attempt)
                continue
            return None, error

        if response.status_code >= 400:
            error = _classify_http_error(
                response.status_code, response.text, response.headers
            )
            # Retry only transient gateway errors — never retry bot challenges
            if response.status_code in (502, 503, 504) and attempt < max_retries:
                attempt += 1
                time.sleep(retry_backoff_seconds * attempt)
                continue
            return None, error

        try:
            data = response.json()
        except ValueError:
            return None, "Malformed response: body is not JSON"
        if not isinstance(data, dict):
            return None, "Malformed response: JSON root is not an object"
        return data, None


def _get_job_detail(
    url: str,
    *,
    timeout: float,
    max_retries: int,
    retry_backoff_seconds: float,
) -> tuple[dict[str, Any] | None, str | None]:
    attempt = 0
    while True:
        try:
            with httpx.Client(
                timeout=timeout,
                follow_redirects=True,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                },
            ) as client:
                response = client.get(url)
        except httpx.TimeoutException:
            if attempt < max_retries:
                attempt += 1
                time.sleep(retry_backoff_seconds * attempt)
                continue
            return None, f"Detail timed out after {timeout}s"
        except httpx.HTTPError as exc:
            return None, f"Detail HTTP error: {exc}"

        if response.status_code >= 400:
            return None, _classify_http_error(
                response.status_code, response.text, response.headers
            )
        try:
            data = response.json()
        except ValueError:
            return None, "Detail body is not JSON"
        if not isinstance(data, dict):
            return None, "Detail JSON root is not an object"
        return data, None


def _normalize_posting(
    portal: WorkdayPortal,
    item: dict[str, Any],
    *,
    detail: dict[str, Any] | None,
    search_keyword: str | None,
) -> NormalizedJob | None:
    title = str(item.get("title") or "").strip()
    external_path = str(item.get("externalPath") or "").strip()
    if not title or not external_path:
        return None

    info = {}
    if detail and isinstance(detail.get("jobPostingInfo"), dict):
        info = detail["jobPostingInfo"]

    location = (
        _clean_text(info.get("location"))
        or _clean_text(item.get("locationsText"))
        or None
    )
    description_html = info.get("jobDescription")
    description = _html_to_text(description_html) if description_html else None

    employment = (
        _clean_text(info.get("timeType"))
        or _clean_text(item.get("timeType"))
        or None
    )
    job_id = (
        _clean_text(info.get("jobReqId"))
        or _first_bullet_id(item.get("bulletFields"))
        or None
    )
    posted = _clean_text(info.get("startDate")) or _clean_text(item.get("postedOn"))

    apply_url = _clean_text(info.get("externalUrl")) or portal.public_job_url(
        external_path
    )
    job_url = portal.public_job_url(external_path)

    # Keep posted/job id discoverable without schema changes
    if description and posted:
        description = f"Posted: {posted}\n\n{description}"
    elif not description and (posted or job_id):
        bits = []
        if job_id:
            bits.append(f"Job ID: {job_id}")
        if posted:
            bits.append(f"Posted: {posted}")
        description = "\n".join(bits) if bits else None

    is_remote = bool(location and "remote" in location.lower())

    return NormalizedJob(
        title=title[:500],
        company=portal.company[:300],
        location=location[:300] if location else None,
        job_url=job_url[:1000],
        apply_url=apply_url[:1000] if apply_url else None,
        description=description,
        salary=None,
        job_type=employment[:100] if employment else None,
        source=SOURCE_NAME,
        is_remote=is_remote,
        search_keyword=search_keyword,
    )


def _first_bullet_id(value: Any) -> str | None:
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item.strip():
                return item.strip()
    return None


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _html_to_text(value: str) -> str | None:
    text = BeautifulSoup(value, "html.parser").get_text("\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text or None
