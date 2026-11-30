"""
Multi-tier enrichment orchestration.

Sequence:
1. Seed from existing Job fields
2. Tier 1 — JobSpy stored description / discovery fields
3. Fetch page HTML only when useful
4. Tier 2 — JSON-LD
5. Tier 3 — generic HTML
6. Tier 4 — Playwright (optional)
7. Tier 5 — AI (optional, disabled by default)
8. Merge with confidence / provenance
"""

from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import urlparse

from app.models.job import Job
from app.services.enrichment.config import enrichment_settings
from app.services.enrichment.merge import (
    bundle_values,
    merge_tier,
    missing_important,
    seed_from_existing,
)
from app.services.enrichment.rate_limit import wait_for_domain
from app.services.enrichment.tier1_stored import run_tier1_stored
from app.services.enrichment.tier2_jsonld import run_tier2_jsonld
from app.services.enrichment.tier3_html import run_tier3_html
from app.services.enrichment.tier4_playwright import (
    close_playwright,
    playwright_available,
    run_tier4_playwright,
)
from app.services.enrichment.tier5_ai import run_tier5_ai
from app.services.enrichment.types import (
    IMPORTANT_FIELDS,
    EnrichmentBundle,
)
from app.services.page_fetcher import fetch_job_page

logger = logging.getLogger(__name__)


def enrich_job_record(
    job: Job,
    *,
    allow_http: bool | None = None,
    allow_playwright: bool | None = None,
    allow_ai: bool | None = None,
) -> EnrichmentBundle:
    """Run the full tiered pipeline for one Job (does not persist)."""
    allow_http = (
        enrichment_settings.http_enabled if allow_http is None else allow_http
    )
    allow_playwright = (
        enrichment_settings.playwright_enabled
        if allow_playwright is None
        else allow_playwright
    )
    allow_ai = enrichment_settings.ai_enabled if allow_ai is None else allow_ai

    url = (job.job_url or "").strip()
    existing = {
        "salary": job.salary,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "salary_currency": job.salary_currency,
        "salary_period": getattr(job, "salary_period", None),
        "experience_min": job.experience_min,
        "experience_max": job.experience_max,
        "skills": job.skills,
        "required_skills": getattr(job, "required_skills", None),
        "preferred_skills": getattr(job, "preferred_skills", None),
        "education": job.education,
        "qualifications": job.qualifications,
        "employment_type": job.employment_type,
        "job_type": job.job_type,
        "workplace_type": job.workplace_type,
        "responsibilities": getattr(job, "responsibilities", None),
        "apply_url": job.apply_url,
        "is_remote": job.is_remote,
    }
    bundle = seed_from_existing(existing)

    # Tier 1 — stored JobSpy description + discovery-shaped fields
    jobspy_fields = {
        "salary": job.salary,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "salary_currency": job.salary_currency,
        "job_type": job.job_type,
        "employment_type": job.employment_type,
        "apply_url": job.apply_url,
        "is_remote": job.is_remote,
    }
    tier1 = run_tier1_stored(
        description=job.description,
        jobspy_fields=jobspy_fields,
    )
    merge_tier(bundle, tier1)
    logger.info(
        "enrich job_id=%s tier1 fields=%s",
        job.id,
        list(tier1.fields.keys()),
    )

    gaps = missing_important(bundle, IMPORTANT_FIELDS)
    html: str | None = None
    fetch_error: str | None = None

    # Decide whether HTTP is useful
    should_fetch = (
        allow_http
        and bool(gaps)
        and bool(url)
        and not _should_skip_http(job, url)
    )
    if allow_http and gaps and url and not should_fetch:
        logger.info(
            "enrich job_id=%s skip HTTP: usable Indeed/JobSpy description",
            job.id,
        )

    if should_fetch:
        wait_for_domain(url, enrichment_settings.per_domain_min_interval_seconds)
        fetch = fetch_job_page(
            url, timeout=enrichment_settings.http_timeout_seconds
        )
        if fetch.error or not fetch.html:
            fetch_error = fetch.error or "No HTML returned"
            bundle.fetch_error = fetch_error
            logger.info(
                "enrich job_id=%s HTTP failed: %s", job.id, fetch_error
            )
        else:
            html = fetch.html

    # Tier 2 + 3 on HTTP HTML
    if html:
        t2 = run_tier2_jsonld(html, url)
        merge_tier(bundle, t2)
        _capture_normalized(bundle, t2)
        gaps = missing_important(bundle, IMPORTANT_FIELDS)
        if gaps:
            t3 = run_tier3_html(html, url)
            merge_tier(bundle, t3)
            _capture_normalized(bundle, t3)

    gaps = missing_important(bundle, IMPORTANT_FIELDS)

    # Tier 4 — Playwright when still useful and enabled
    if (
        allow_playwright
        and gaps
        and url
        and playwright_available()
        and not _should_skip_http(job, url)
    ):
        wait_for_domain(url, enrichment_settings.per_domain_min_interval_seconds)
        t4 = run_tier4_playwright(url)
        if t4.error:
            bundle.tier_errors["tier4_playwright"] = t4.error
        if t4.html:
            merge_tier(bundle, t4)  # mostly empty fields; html set
            t2p = run_tier2_jsonld(t4.html, url)
            t2p.tier = "tier4_playwright_jsonld"
            merge_tier(bundle, t2p)
            _capture_normalized(bundle, t2p)
            gaps = missing_important(bundle, IMPORTANT_FIELDS)
            if gaps:
                t3p = run_tier3_html(t4.html, url)
                t3p.tier = "tier4_playwright_html"
                merge_tier(bundle, t3p)
                _capture_normalized(bundle, t3p)
        elif not t4.skipped and t4.tier not in bundle.tiers_used:
            bundle.tiers_used.append(t4.tier)

    gaps = missing_important(bundle, IMPORTANT_FIELDS)

    # Tier 5 — AI only when configured and gaps remain
    if allow_ai and (
        gaps if enrichment_settings.ai_only_when_gaps else True
    ):
        t5 = run_tier5_ai(
            title=job.title,
            company=job.company,
            location=job.location,
            description=job.description,
            existing_fields=bundle_values(bundle),
        )
        merge_tier(bundle, t5)

    logger.info(
        "enrich job_id=%s tiers=%s gaps_remaining=%s fetch_error=%s",
        job.id,
        bundle.tiers_used,
        missing_important(bundle, IMPORTANT_FIELDS),
        bundle.fetch_error,
    )
    return bundle


def apply_bundle_to_job(job: Job, bundle: EnrichmentBundle) -> int:
    """
    Persist merged fields onto the Job. Only fills empty fields or replaces
    when incoming provenance confidence is higher (handled pre-merge).
    Returns count of fields written.
    """
    filled = 0
    for name, prov in bundle.fields.items():
        if name.startswith("_"):
            continue
        if prov.value is None or prov.value == "":
            continue
        if not hasattr(job, name):
            continue
        current = getattr(job, name)
        if name == "is_remote":
            if prov.value and not current:
                job.is_remote = True
                filled += 1
            continue
        if current is None or current == "":
            setattr(job, name, prov.value)
            filled += 1

    # Normalized description is additive; never replace original description
    if bundle.description_normalized and hasattr(job, "description_normalized"):
        if not (job.description_normalized or "").strip():
            job.description_normalized = bundle.description_normalized
            filled += 1

    if hasattr(job, "enrichment_provenance"):
        job.enrichment_provenance = json.dumps(
            bundle.provenance_dict(), default=str
        )
    if hasattr(job, "enrichment_tiers_used"):
        job.enrichment_tiers_used = json.dumps(bundle.tiers_used)

    return filled


def shutdown_enrichment_resources() -> None:
    close_playwright()


def _capture_normalized(bundle: EnrichmentBundle, tier_result) -> None:
    prov = tier_result.fields.get("_description_normalized")
    if prov and prov.value and not bundle.description_normalized:
        bundle.description_normalized = str(prov.value)


def _has_usable_description(text: str | None) -> bool:
    if not text:
        return False
    return len(text.strip()) >= enrichment_settings.usable_description_min_chars


def _is_indeed_url(url: str) -> bool:
    host = (urlparse(url).netloc or "").lower()
    return bool(host) and (host == "indeed.com" or host.endswith(".indeed.com"))


def _should_skip_http(job: Job, url: str) -> bool:
    if not enrichment_settings.skip_indeed_http_when_usable:
        return False
    if not _is_indeed_url(url):
        return False
    return _has_usable_description(job.description)
