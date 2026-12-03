"""Unit tests for Workday connector (fixture-based, no live network)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from app.connectors.workday_connector import (
    parse_workday_portal_url,
    scrape_workday_employer,
)
from app.models.database import SessionLocal, init_db
from app.models.job import Job
from app.services.deduplication import normalize_job_url
from app.services.discovery_service import _save_job
from app.connectors.jobspy_connector import NormalizedJob

FIXTURES = Path(__file__).parent / "fixtures" / "workday"


def _load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_parse_portal_url_strips_locale():
    portal = parse_workday_portal_url(
        "https://accenture.wd103.myworkdayjobs.com/en-US/AccentureCareers",
        company="Accenture",
    )
    assert portal.host == "accenture.wd103.myworkdayjobs.com"
    assert portal.tenant == "accenture"
    assert portal.site == "AccentureCareers"
    assert portal.jobs_endpoint.endswith("/wday/cxs/accenture/AccentureCareers/jobs")


def test_parse_portal_url_rejects_non_workday():
    with pytest.raises(ValueError):
        parse_workday_portal_url("https://example.com/careers", company="X")


def test_scrape_parses_fixture_page():
    page = _load("jobs_page.json")

    def fake_post(endpoint, payload, timeout, max_retries, retry_backoff_seconds):
        return page, None

    with (
        patch(
            "app.connectors.workday_connector.robots_allows_workday",
            return_value=(True, None),
        ),
        patch(
            "app.connectors.workday_connector._post_jobs_page",
            side_effect=fake_post,
        ),
        patch("app.connectors.workday_connector.time.sleep", return_value=None),
    ):
        result = scrape_workday_employer(
            company="Accenture",
            career_portal_url="https://accenture.wd103.myworkdayjobs.com/en-US/AccentureCareers",
            keyword="python",
            location="Bangalore, India",
            results_wanted=10,
            fetch_details=False,
        )

    assert result.status == "ok"
    assert result.error is None
    assert result.fetched == 3
    assert result.jobs[0].source == "workday"
    assert result.jobs[0].company == "Accenture"
    assert result.jobs[0].title == "Python Developer"
    assert "Bengaluru" in (result.jobs[0].location or "")
    assert result.jobs[0].job_url.startswith("https://accenture.wd103.myworkdayjobs.com/")
    assert result.jobs[2].is_remote is True


def test_scrape_empty_page():
    page = _load("jobs_page_empty.json")

    with (
        patch(
            "app.connectors.workday_connector.robots_allows_workday",
            return_value=(True, None),
        ),
        patch(
            "app.connectors.workday_connector._post_jobs_page",
            return_value=(page, None),
        ),
        patch("app.connectors.workday_connector.time.sleep", return_value=None),
    ):
        result = scrape_workday_employer(
            company="Accenture",
            career_portal_url="https://accenture.wd103.myworkdayjobs.com/en-US/AccentureCareers",
            keyword="python",
            location="Bangalore, India",
        )

    assert result.status == "empty"
    assert result.fetched == 0
    assert result.jobs == []


def test_scrape_malformed_job_postings():
    page = _load("jobs_page_malformed.json")

    with (
        patch(
            "app.connectors.workday_connector.robots_allows_workday",
            return_value=(True, None),
        ),
        patch(
            "app.connectors.workday_connector._post_jobs_page",
            return_value=(page, None),
        ),
        patch("app.connectors.workday_connector.time.sleep", return_value=None),
    ):
        result = scrape_workday_employer(
            company="Accenture",
            career_portal_url="https://accenture.wd103.myworkdayjobs.com/en-US/AccentureCareers",
            keyword="python",
        )

    assert result.status == "error"
    assert "Malformed" in (result.error or "")


def test_scrape_unavailable_portal_http_error():
    with (
        patch(
            "app.connectors.workday_connector.robots_allows_workday",
            return_value=(True, None),
        ),
        patch(
            "app.connectors.workday_connector._post_jobs_page",
            return_value=(None, "HTTP 503"),
        ),
        patch("app.connectors.workday_connector.time.sleep", return_value=None),
    ):
        result = scrape_workday_employer(
            company="Accenture",
            career_portal_url="https://accenture.wd103.myworkdayjobs.com/en-US/AccentureCareers",
            keyword="python",
        )

    assert result.status == "error"
    assert "503" in (result.error or "")


def test_scrape_bot_challenge_not_bypassed():
    with (
        patch(
            "app.connectors.workday_connector.robots_allows_workday",
            return_value=(True, None),
        ),
        patch(
            "app.connectors.workday_connector._post_jobs_page",
            return_value=(
                None,
                "HTTP 429: bot protection / rate limit (Cloudflare challenge). Not bypassing.",
            ),
        ),
        patch("app.connectors.workday_connector.time.sleep", return_value=None),
    ):
        result = scrape_workday_employer(
            company="NVIDIA",
            career_portal_url="https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite",
            keyword="engineer",
        )

    assert result.status == "error"
    assert "Not bypassing" in (result.error or "")


def test_detail_enrichment_from_fixture():
    page = _load("jobs_page.json")
    # Only first posting
    page = {"total": 1, "jobPostings": page["jobPostings"][:1]}
    detail = _load("job_detail.json")

    with (
        patch(
            "app.connectors.workday_connector.robots_allows_workday",
            return_value=(True, None),
        ),
        patch(
            "app.connectors.workday_connector._post_jobs_page",
            return_value=(page, None),
        ),
        patch(
            "app.connectors.workday_connector._get_job_detail",
            return_value=(detail, None),
        ),
        patch("app.connectors.workday_connector.time.sleep", return_value=None),
    ):
        result = scrape_workday_employer(
            company="Accenture",
            career_portal_url="https://accenture.wd103.myworkdayjobs.com/en-US/AccentureCareers",
            keyword="python",
            results_wanted=1,
            fetch_details=True,
        )

    assert result.fetched == 1
    job = result.jobs[0]
    assert job.description and "FastAPI" in job.description
    assert job.job_type == "Full time"
    assert job.apply_url and "JR1001" in job.apply_url


def test_duplicate_save_by_url():
    init_db()
    db = SessionLocal()
    try:
        # Clean any prior fixture URLs
        url = "https://accenture.wd103.myworkdayjobs.com/AccentureCareers/job/Bengaluru/Python-Developer_JR1001"
        norm = normalize_job_url(url)
        db.query(Job).filter(Job.normalized_url == norm).delete()
        db.commit()

        raw = NormalizedJob(
            title="Python Developer",
            company="Accenture",
            location="Bengaluru, India",
            job_url=url,
            apply_url=url,
            description=None,
            salary=None,
            job_type="Full time",
            source="workday",
            is_remote=False,
            search_keyword="python",
        )
        job1, dup1 = _save_job(db, raw)
        db.commit()
        assert job1 is not None and dup1 is False

        job2, dup2 = _save_job(db, raw)
        db.commit()
        # Duplicate returns the existing row so discovery runs can associate it.
        assert job2 is not None and dup2 is True
        assert job2.id == job1.id
    finally:
        db.close()


def test_pagination_stops_on_repeated_paths():
    page1 = _load("jobs_page.json")
    # Second page repeats the same postings (Workday large-offset quirk)
    calls = {"n": 0}

    def fake_post(endpoint, payload, timeout, max_retries, retry_backoff_seconds):
        calls["n"] += 1
        return page1, None

    with (
        patch(
            "app.connectors.workday_connector.robots_allows_workday",
            return_value=(True, None),
        ),
        patch(
            "app.connectors.workday_connector._post_jobs_page",
            side_effect=fake_post,
        ),
        patch("app.connectors.workday_connector.time.sleep", return_value=None),
    ):
        result = scrape_workday_employer(
            company="Accenture",
            career_portal_url="https://accenture.wd103.myworkdayjobs.com/en-US/AccentureCareers",
            keyword="python",
            results_wanted=50,
            max_pages=3,
            page_limit=20,
        )

    assert result.fetched == 3
    assert calls["n"] == 2  # second page adds nothing new, then stop
