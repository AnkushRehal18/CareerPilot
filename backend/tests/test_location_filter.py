"""Offline unit tests for request-scoped discovery location filtering."""

from __future__ import annotations

import json

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.connectors.jobspy_connector import NormalizedJob
from app.models.database import Base
from app.models.discovery import DiscoveryRun, DiscoveryRunJob
from app.models.job import Job
from app.services.discovery_service import _accept_or_reject_job, _SourceCounters
from app.services.location_filter import (
    build_location_policy,
    evaluate_job_location,
)
from app.utils.search_config import load_search_config


def _aliases() -> dict[str, list[str]]:
    load_search_config.cache_clear()
    cfg = load_search_config()
    return cfg.get("location_aliases") or {}


def _mohali_policy(*, remote: bool = False):
    return build_location_policy(
        "Mohali, Punjab, India",
        remote_requested=remote,
        aliases_config=_aliases(),
        reject_phrases=["London, UK"],
    )


def test_mohali_accepts_mohali():
    policy = _mohali_policy()
    decision = evaluate_job_location("Mohali, Punjab", policy)
    assert decision.accepted
    assert decision.reason == "accept"


def test_mohali_accepts_sas_nagar_aliases():
    policy = _mohali_policy()
    for loc in (
        "Sahibzada Ajit Singh Nagar, Punjab",
        "SAS Nagar",
        "sas nagar, india",
    ):
        decision = evaluate_job_location(loc, policy)
        assert decision.accepted, loc
        assert decision.reason == "accept"


def test_mohali_rejects_bengaluru():
    policy = _mohali_policy()
    decision = evaluate_job_location("Bengaluru, Karnataka", policy)
    assert not decision.accepted
    assert decision.reason == "reject_wrong_location"


def test_mohali_rejects_bangalore():
    policy = _mohali_policy()
    decision = evaluate_job_location("Bangalore, India", policy)
    assert not decision.accepted
    assert decision.reason == "reject_wrong_location"


def test_mohali_rejects_nagpur():
    policy = _mohali_policy()
    decision = evaluate_job_location("Nagpur, Maharashtra, India", policy)
    assert not decision.accepted
    assert decision.reason == "reject_wrong_location"


def test_mohali_rejects_arbitrary_indian_cities_and_india_only():
    policy = _mohali_policy()
    for loc in (
        "India",
        "Pune, India",
        "Hyderabad, Telangana, India",
        "Chandigarh, India",  # not in Mohali aliases by policy
    ):
        decision = evaluate_job_location(loc, policy)
        assert not decision.accepted, loc


def test_mohali_rejects_missing_location():
    policy = _mohali_policy()
    for loc in (None, "", "   "):
        decision = evaluate_job_location(loc, policy)
        assert not decision.accepted
        assert decision.reason == "reject_missing_location"


def test_mohali_rejects_remote_unless_selected():
    policy = _mohali_policy(remote=False)
    decision = evaluate_job_location("Remote, India", policy)
    assert not decision.accepted
    assert decision.reason == "reject_remote"

    decision_flag = evaluate_job_location(
        "Anywhere",
        policy,
        is_remote_flag=True,
    )
    assert not decision_flag.accepted
    assert decision_flag.reason == "reject_remote"

    # Hybrid: remote + Mohali is allowed for a city search.
    hybrid = evaluate_job_location("Mohali (Remote)", policy, is_remote_flag=True)
    assert hybrid.accepted


def test_remote_search_accepts_remote_jobs():
    policy = build_location_policy(
        "Remote",
        remote_requested=True,
        aliases_config=_aliases(),
    )
    assert evaluate_job_location("Remote, India", policy).accepted
    assert evaluate_job_location(
        "Work from home",
        policy,
        is_remote_flag=True,
    ).accepted
    # Pure onsite city should not satisfy a remote-only search.
    onsite = evaluate_job_location("Mohali, India", policy, is_remote_flag=False)
    assert not onsite.accepted


def test_phrase_match_is_not_loose_substring():
    policy = _mohali_policy()
    # "mohali" must not match a fictional longer token containing it as substring
    # without word boundaries — normalize splits tokens, so "xmohaliy" is one token.
    decision = evaluate_job_location("xmohaliy, India", policy)
    assert not decision.accepted


def test_workday_wrong_city_rejected_before_save(tmp_path):
    """Workday Bengaluru payload must not persist under a Mohali policy."""
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db: Session = SessionLocal()

    run = DiscoveryRun(
        requested_locations=json.dumps(["Mohali, Punjab, India"]),
        keywords=json.dumps(["python"]),
        sources=json.dumps(["workday"]),
        remote_requested=False,
    )
    db.add(run)
    db.flush()

    counters = _SourceCounters()
    run_jobs: list = []
    raw = NormalizedJob(
        title="Python Developer",
        company="Accenture",
        location="Bengaluru, India",
        job_url="https://accenture.wd103.myworkdayjobs.com/AccentureCareers/job/Bengaluru/Python-Developer_TEST",
        apply_url=None,
        description=None,
        salary=None,
        job_type=None,
        source="workday",
        is_remote=False,
        search_keyword="python",
    )
    _accept_or_reject_job(
        db,
        discovery_run=run,
        raw=raw,
        policy=_mohali_policy(),
        counters=counters,
        run_jobs=run_jobs,
    )
    db.commit()

    assert counters.accepted == 0
    assert counters.rejected_wrong_location == 1
    assert counters.filtered == 1
    assert db.query(Job).count() == 0
    assert db.query(DiscoveryRunJob).count() == 0
    assert run_jobs == []
    db.close()


def test_duplicate_job_associated_with_new_discovery_run(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test2.db'}")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db: Session = SessionLocal()

    existing = Job(
        title="AI Engineer",
        company="Example",
        location="Mohali, India",
        job_url="https://example.com/jobs/ai-1",
        source="indeed",
        is_remote=False,
        search_keyword="AI engineer",
        normalized_url="https://example.com/jobs/ai-1",
    )
    db.add(existing)
    db.commit()
    historical_id = existing.id
    historical_location = existing.location

    run = DiscoveryRun(
        requested_locations=json.dumps(["Mohali, India"]),
        keywords=json.dumps(["AI engineer"]),
        sources=json.dumps(["indeed"]),
        remote_requested=False,
    )
    db.add(run)
    db.flush()

    counters = _SourceCounters()
    run_jobs: list = []
    raw = NormalizedJob(
        title="AI Engineer",
        company="Example",
        location="Mohali, India",
        job_url="https://example.com/jobs/ai-1",
        apply_url=None,
        description="New description should fill if empty",
        salary=None,
        job_type=None,
        source="indeed",
        is_remote=False,
        search_keyword="AI engineer",
    )
    _accept_or_reject_job(
        db,
        discovery_run=run,
        raw=raw,
        policy=build_location_policy(
            "Mohali, India",
            remote_requested=False,
            aliases_config=_aliases(),
        ),
        counters=counters,
        run_jobs=run_jobs,
    )
    db.commit()

    assert db.query(Job).count() == 1
    job = db.query(Job).one()
    assert job.id == historical_id
    assert job.location == historical_location
    assert counters.duplicates == 1
    assert counters.saved == 0
    assert counters.accepted == 1
    assert db.query(DiscoveryRunJob).count() == 1
    link = db.query(DiscoveryRunJob).one()
    assert link.job_id == historical_id
    assert link.is_new is False
    assert len(run_jobs) == 1
    assert run_jobs[0].is_new_in_run is False
    db.close()


def test_historical_jobs_remain_intact_when_wrong_city_seen_again(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test3.db'}")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db: Session = SessionLocal()

    bengaluru = Job(
        title="Python Developer",
        company="Accenture",
        location="Bengaluru, India",
        job_url="https://example.com/jobs/blr-1",
        source="workday",
        is_remote=False,
        search_keyword="python",
        normalized_url="https://example.com/jobs/blr-1",
    )
    db.add(bengaluru)
    db.commit()

    run = DiscoveryRun(
        requested_locations=json.dumps(["Mohali, India"]),
        keywords=json.dumps(["python"]),
        sources=json.dumps(["workday"]),
        remote_requested=False,
    )
    db.add(run)
    db.flush()

    counters = _SourceCounters()
    _accept_or_reject_job(
        db,
        discovery_run=run,
        raw=NormalizedJob(
            title="Python Developer",
            company="Accenture",
            location="Bengaluru, India",
            job_url="https://example.com/jobs/blr-1",
            apply_url=None,
            description=None,
            salary=None,
            job_type=None,
            source="workday",
            is_remote=False,
            search_keyword="python",
        ),
        policy=_mohali_policy(),
        counters=counters,
        run_jobs=[],
    )
    db.commit()

    assert counters.rejected_wrong_location == 1
    assert db.query(Job).count() == 1
    assert db.query(Job).one().location == "Bengaluru, India"
    assert db.query(DiscoveryRunJob).count() == 0
    db.close()
