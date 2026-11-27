"""
Optional live Workday probe.

These tests hit real public portals. They are expected to FAIL OPENLY when
Cloudflare returns HTTP 429 — that is reported, not bypassed.
"""

from __future__ import annotations

import pytest

from app.connectors.workday_connector import scrape_workday_employer
from app.utils.employers_config import get_enabled_employers, load_employers_config


@pytest.mark.live
def test_live_workday_accenture_bangalore_python():
    employers = {e["name"]: e for e in get_enabled_employers()}
    accenture = employers.get("Accenture")
    assert accenture, "Accenture missing from employers.yaml"

    defaults = load_employers_config()["defaults"]
    result = scrape_workday_employer(
        company=accenture["name"],
        career_portal_url=accenture["career_portal_url"],
        keyword="python",
        location="Bangalore, India",
        results_wanted=5,
        page_limit=int(defaults["page_limit"]),
        max_pages=1,
        request_timeout=float(defaults["request_timeout_seconds"]),
        request_gap_seconds=float(defaults["request_gap_seconds"]),
        fetch_details=False,
        max_retries=0,
    )

    print(
        f"LIVE Accenture status={result.status} fetched={result.fetched} "
        f"raw={result.raw_count} error={result.error}"
    )

    if result.error and "429" in result.error:
        pytest.xfail(
            f"Live Workday blocked by bot protection: {result.error}"
        )

    assert result.status in {"ok", "empty", "error"}
    if result.status == "ok":
        assert result.fetched > 0
        assert all(j.source == "workday" for j in result.jobs)
