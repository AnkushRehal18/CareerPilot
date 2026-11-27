"""
HTTP page fetching for job enrichment.

Respects robots.txt, uses timeouts, and never bypasses CAPTCHAs or logins.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 20.0
USER_AGENT = (
    "CareerPilotBot/0.1 (+https://localhost; job enrichment; respectful crawler)"
)


@dataclass
class FetchResult:
    url: str
    final_url: str
    status_code: int | None
    html: str | None
    error: str | None = None
    robots_blocked: bool = False


def robots_allows(url: str, *, user_agent: str = USER_AGENT, timeout: float = 10.0) -> bool:
    """
    Return True if robots.txt allows fetching `url` for our user-agent.

    On robots.txt fetch failure, allow the request but log a warning — many
    sites omit robots.txt; we still honor explicit Disallow when readable.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False

    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    parser = RobotFileParser()
    try:
        with httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": user_agent},
        ) as client:
            response = client.get(robots_url)
            if response.status_code == 404:
                return True
            if response.status_code >= 400:
                logger.warning(
                    "robots.txt unavailable (%s) for %s; proceeding carefully",
                    response.status_code,
                    robots_url,
                )
                return True
            parser.parse(response.text.splitlines())
    except Exception as exc:
        logger.warning("Could not read robots.txt at %s: %s", robots_url, exc)
        return True

    allowed = parser.can_fetch(user_agent, url)
    if not allowed:
        logger.info("robots.txt disallows fetch: %s", url)
    return allowed


def fetch_job_page(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    check_robots: bool = True,
) -> FetchResult:
    """Fetch a job detail page. Returns structured result; never raises for HTTP errors."""
    if not url or not url.strip():
        return FetchResult(
            url=url or "",
            final_url=url or "",
            status_code=None,
            html=None,
            error="Missing job URL",
        )

    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return FetchResult(
            url=url,
            final_url=url,
            status_code=None,
            html=None,
            error=f"Invalid URL: {url}",
        )

    if check_robots and not robots_allows(url, timeout=min(timeout, 10.0)):
        return FetchResult(
            url=url,
            final_url=url,
            status_code=None,
            html=None,
            error="Blocked by robots.txt",
            robots_blocked=True,
        )

    try:
        with httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        ) as client:
            response = client.get(url)
    except httpx.TimeoutException:
        return FetchResult(
            url=url,
            final_url=url,
            status_code=None,
            html=None,
            error=f"Request timed out after {timeout}s",
        )
    except httpx.HTTPError as exc:
        return FetchResult(
            url=url,
            final_url=url,
            status_code=None,
            html=None,
            error=f"HTTP error: {exc}",
        )

    final_url = str(response.url)
    if response.status_code >= 400:
        return FetchResult(
            url=url,
            final_url=final_url,
            status_code=response.status_code,
            html=None,
            error=f"HTTP {response.status_code}",
        )

    content_type = response.headers.get("content-type", "")
    if "text/html" not in content_type and "application/xhtml" not in content_type:
        # Still try if body looks like HTML
        body = response.text or ""
        if "<html" not in body.lower() and "<body" not in body.lower():
            return FetchResult(
                url=url,
                final_url=final_url,
                status_code=response.status_code,
                html=None,
                error=f"Unsupported content-type: {content_type or 'unknown'}",
            )

    html = response.text or ""
    if not html.strip():
        return FetchResult(
            url=url,
            final_url=final_url,
            status_code=response.status_code,
            html=None,
            error="Empty HTML response",
        )

    # Detect common challenge / login walls without trying to bypass them
    lower = html.lower()
    if any(
        marker in lower
        for marker in (
            "cf-challenge",
            "captcha-delivery",
            "g-recaptcha",
            "hcaptcha",
            "verify you are human",
            "access denied",
        )
    ) and len(html) < 8000 and "jobposting" not in lower:
        return FetchResult(
            url=url,
            final_url=final_url,
            status_code=response.status_code,
            html=None,
            error="Page appears protected (CAPTCHA/login/challenge); not bypassing",
        )

    return FetchResult(
        url=url,
        final_url=final_url,
        status_code=response.status_code,
        html=html,
        error=None,
    )
