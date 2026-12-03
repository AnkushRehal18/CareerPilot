"""
Load CareerPilot JobSpy search settings from searches.yaml.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.utils.config import BASE_DIR

logger = logging.getLogger(__name__)


def default_searches_path() -> Path:
    """backend/searches.yaml next to the project root for this app."""
    return BASE_DIR / "searches.yaml"


@lru_cache(maxsize=4)
def load_search_config(path: str | None = None) -> dict[str, Any]:
    """
    Load and normalize searches.yaml.

    Returns an empty dict if the file is missing (caller can fall back).
    """
    config_path = Path(path) if path else default_searches_path()
    if not config_path.exists():
        logger.warning("Search config not found at %s", config_path)
        return {}

    with config_path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    if not isinstance(raw, dict):
        logger.error("Search config must be a mapping: %s", config_path)
        return {}

    defaults = raw.get("defaults") or {}
    locations = raw.get("locations") or []
    queries = raw.get("queries") or []

    normalized = {
        "queries": [
            {"query": q["query"], "tier": q.get("tier", 0)}
            for q in queries
            if isinstance(q, dict) and q.get("query")
        ],
        "locations": [
            {
                "location": loc["location"],
                "remote": bool(loc.get("remote", False)),
            }
            for loc in locations
            if isinstance(loc, dict) and loc.get("location")
        ],
        "sites": [str(s).strip().lower() for s in (raw.get("sites") or [])],
        "defaults": {
            "results_per_site": int(defaults.get("results_per_site", 10)),
            "hours_old": int(defaults.get("hours_old", 72)),
            "country_indeed": str(defaults.get("country_indeed", "India")),
            "max_retries": int(defaults.get("max_retries", 2)),
            "retry_backoff_seconds": float(defaults.get("retry_backoff_seconds", 2.0)),
        },
        "glassdoor_location_map": {
            str(k): str(v) for k, v in (raw.get("glassdoor_location_map") or {}).items()
        },
        # Legacy global allowlist (unused by discovery persist gate; kept for
        # backward-compatible config readers / older helpers).
        "location_accept": [str(x) for x in (raw.get("location_accept") or [])],
        "location_reject_non_remote": [
            str(x) for x in (raw.get("location_reject_non_remote") or [])
        ],
        # Request-scoped aliases: { "mohali": ["Mohali", "SAS Nagar", ...], ... }
        "location_aliases": {
            str(k).strip().lower(): [str(a) for a in (v or []) if str(a).strip()]
            for k, v in (raw.get("location_aliases") or {}).items()
            if str(k).strip()
        },
    }

    logger.info(
        "Loaded search config from %s (%s queries, %s locations, sites=%s)",
        config_path,
        len(normalized["queries"]),
        len(normalized["locations"]),
        normalized["sites"],
    )
    return normalized


def glassdoor_location_for(
    location: str,
    glassdoor_map: dict[str, str] | None = None,
) -> str:
    """
    Simplify a location for Glassdoor (ApplyPilot behavior).

    Prefer an explicit map entry; otherwise use the segment before the first comma.
    """
    mapping = glassdoor_map or {}
    if location in mapping:
        return mapping[location]
    return location.split(",")[0].strip() or location
