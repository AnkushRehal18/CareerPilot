"""Enrichment engine configuration (env-driven, safe defaults)."""

from __future__ import annotations

import os


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


class EnrichmentSettings:
    """Runtime flags for optional tiers and HTTP behavior."""

    # HTTP
    http_timeout_seconds: float = _float("ENRICHMENT_HTTP_TIMEOUT", 20.0)
    http_enabled: bool = _bool("ENRICHMENT_HTTP_ENABLED", True)
    per_domain_min_interval_seconds: float = _float(
        "ENRICHMENT_DOMAIN_MIN_INTERVAL", 1.0
    )
    usable_description_min_chars: int = _int(
        "ENRICHMENT_USABLE_DESCRIPTION_MIN", 200
    )

    # Indeed: skip HTML when JobSpy description is usable (GraphQL already has it)
    skip_indeed_http_when_usable: bool = _bool(
        "ENRICHMENT_SKIP_INDEED_HTTP", True
    )

    # Tier 4 — Playwright (optional; not required for discovery)
    playwright_enabled: bool = _bool("ENRICHMENT_PLAYWRIGHT_ENABLED", False)
    playwright_timeout_ms: int = _int("ENRICHMENT_PLAYWRIGHT_TIMEOUT_MS", 20000)
    playwright_max_pages: int = _int("ENRICHMENT_PLAYWRIGHT_MAX_PAGES", 5)

    # Tier 5 — AI (disabled unless explicitly configured)
    ai_enabled: bool = _bool("ENRICHMENT_AI_ENABLED", False)
    ai_provider: str = os.getenv("ENRICHMENT_AI_PROVIDER", "").strip().lower()
    ai_model: str = os.getenv("ENRICHMENT_AI_MODEL", "").strip()
    ai_api_key_env: str = os.getenv(
        "ENRICHMENT_AI_API_KEY_ENV", "ENRICHMENT_AI_API_KEY"
    ).strip()
    # Only run AI when important fields remain missing after HTML tiers
    ai_only_when_gaps: bool = _bool("ENRICHMENT_AI_ONLY_WHEN_GAPS", True)


enrichment_settings = EnrichmentSettings()
