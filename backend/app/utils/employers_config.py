"""
Load Workday employer portals from employers.yaml.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.utils.config import BASE_DIR

logger = logging.getLogger(__name__)


def default_employers_path() -> Path:
    return BASE_DIR / "employers.yaml"


@lru_cache(maxsize=4)
def load_employers_config(path: str | None = None) -> dict[str, Any]:
    """
    Load employers.yaml.

    Returns {"employers": [], "defaults": {...}} when missing/invalid.
    """
    config_path = Path(path) if path else default_employers_path()
    empty_defaults = {
        "page_limit": 20,
        "max_pages": 3,
        "request_timeout_seconds": 20.0,
        "request_gap_seconds": 1.5,
        "fetch_details": True,
        "max_retries": 1,
        "retry_backoff_seconds": 2.0,
    }
    if not config_path.exists():
        logger.warning("Employers config not found at %s", config_path)
        return {"employers": [], "defaults": empty_defaults}

    with config_path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    if not isinstance(raw, dict):
        logger.error("Employers config must be a mapping: %s", config_path)
        return {"employers": [], "defaults": empty_defaults}

    defaults_raw = raw.get("defaults") or {}
    defaults = {
        "page_limit": int(defaults_raw.get("page_limit", 20)),
        "max_pages": int(defaults_raw.get("max_pages", 3)),
        "request_timeout_seconds": float(
            defaults_raw.get("request_timeout_seconds", 20)
        ),
        "request_gap_seconds": float(defaults_raw.get("request_gap_seconds", 1.5)),
        # Prefer true so Workday CXS detail descriptions are captured at discovery.
        "fetch_details": bool(defaults_raw.get("fetch_details", True)),
        "max_retries": int(defaults_raw.get("max_retries", 1)),
        "retry_backoff_seconds": float(
            defaults_raw.get("retry_backoff_seconds", 2.0)
        ),
    }

    employers: list[dict[str, Any]] = []
    for entry in raw.get("employers") or []:
        if not isinstance(entry, dict):
            continue
        url = (entry.get("career_portal_url") or "").strip()
        name = (entry.get("name") or "").strip()
        if not url or not name:
            continue
        employers.append(
            {
                "name": name,
                "career_portal_url": url,
                "enabled": bool(entry.get("enabled", True)),
                "tenant": (entry.get("tenant") or None),
                "site": (entry.get("site") or None),
                "notes": entry.get("notes"),
            }
        )

    logger.info(
        "Loaded employers config from %s (%s employers, %s enabled)",
        config_path,
        len(employers),
        sum(1 for e in employers if e["enabled"]),
    )
    return {"employers": employers, "defaults": defaults}


def get_enabled_employers(path: str | None = None) -> list[dict[str, Any]]:
    cfg = load_employers_config(path)
    return [e for e in cfg.get("employers") or [] if e.get("enabled")]
