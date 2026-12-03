"""
Job discovery, enrichment, and listing API routes.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.models.database import get_db
from app.models.job import Job
from app.schemas.job import (
    DiscoverRequest,
    DiscoverResponse,
    EnrichOneRequest,
    EnrichRequest,
    EnrichResponse,
    JobListResponse,
    JobMatchListResponse,
    JobOut,
    MatchedJobOut,
)
from app.services import discovery_service, job_enrichment_service, job_recommendation_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/jobs", tags=["Jobs"])


@router.post("/discover", response_model=DiscoverResponse)
async def discover_jobs(
    request: DiscoverRequest,
    db: Session = Depends(get_db),
) -> DiscoverResponse:
    """
    Discover jobs with JobSpy and save new listings to SQLite.

    Searches each keyword × source independently. Blocking JobSpy work runs
    in a thread pool so the API event loop is not blocked.
    """
    logger.info(
        "POST /api/jobs/discover keywords=%s location=%r locations=%s sources=%s",
        request.keywords,
        request.location,
        request.locations,
        request.sources,
    )
    result = await discovery_service.discover_jobs(db, request)
    logger.info(
        "POST /api/jobs/discover done: fetched=%s saved=%s duplicates=%s filtered=%s",
        result.total_fetched,
        result.total_saved,
        result.total_duplicates,
        result.total_filtered,
    )
    return result


@router.post("/enrich", response_model=EnrichResponse)
async def enrich_jobs(
    request: EnrichRequest = EnrichRequest(),
    db: Session = Depends(get_db),
) -> EnrichResponse:
    """
    Enrich multiple pending/failed jobs by visiting their job URLs.

    Declared before `/{job_id}/enrich` so `/enrich` is not captured as an id.
    """
    logger.info(
        "POST /api/jobs/enrich limit=%s force=%s",
        request.limit,
        request.force,
    )
    jobs = await job_enrichment_service.enrich_pending_jobs_async(
        db,
        limit=request.limit,
        force=request.force,
    )
    succeeded = sum(1 for j in jobs if (j.enrichment_status or "") in ("success", "partial"))
    failed = sum(1 for j in jobs if (j.enrichment_status or "") == "failed")
    skipped = len(jobs) - succeeded - failed
    logger.info(
        "POST /api/jobs/enrich done: total=%s succeeded=%s failed=%s skipped=%s",
        len(jobs),
        succeeded,
        failed,
        skipped,
    )
    return EnrichResponse(
        jobs=[JobOut.model_validate(j) for j in jobs],
        total=len(jobs),
        succeeded=succeeded,
        failed=failed,
        skipped=skipped,
    )


@router.post("/{job_id}/enrich", response_model=JobOut)
async def enrich_one_job(
    job_id: int,
    request: EnrichOneRequest = EnrichOneRequest(),
    db: Session = Depends(get_db),
) -> JobOut:
    """Enrich a single saved job by id."""
    logger.info("POST /api/jobs/%s/enrich force=%s", job_id, request.force)
    job = db.query(Job).filter(Job.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    before_status = job.enrichment_status
    enriched = await job_enrichment_service.enrich_job_async(
        db, job, force=request.force
    )
    logger.info(
        "POST /api/jobs/%s/enrich done: status %s -> %s error=%s",
        job_id,
        before_status,
        enriched.enrichment_status,
        enriched.enrichment_error,
    )
    return JobOut.model_validate(enriched)


@router.get("/matches", response_model=JobMatchListResponse)
def list_job_matches(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    min_score: float | None = Query(
        None,
        ge=0,
        le=100,
        description="Minimum match score (0–100). Null-score jobs are excluded when set.",
    ),
    db: Session = Depends(get_db),
) -> JobMatchListResponse:
    """
    Rank saved jobs against the current CandidateProfile.

    Declared before path params so `/matches` is not captured as an id.
    """
    logger.info(
        "GET /api/jobs/matches page=%s page_size=%s min_score=%s",
        page,
        page_size,
        min_score,
    )
    results, total, profile, profile_id = job_recommendation_service.recommend_jobs(
        db,
        page=page,
        page_size=page_size,
        min_score=min_score,
    )
    if profile is None:
        return JobMatchListResponse(
            items=[],
            total=0,
            page=page,
            page_size=page_size,
            profile_id=None,
            message="No candidate profile found. Upload a resume or create a profile first.",
            evaluation_engine="gemini",
        )

    items: list[MatchedJobOut] = []
    for result in results:
        base = JobOut.model_validate(result.job).model_dump()
        items.append(
            MatchedJobOut(
                **base,
                match_score=result.match_score,
                match_level=result.match_level,
                recommendation=result.recommendation,
                matched_skills=result.matched_skills,
                missing_skills=result.missing_skills,
                missing_required_skills=result.missing_required_skills,
                missing_preferred_skills=result.missing_preferred_skills,
                transferable_skills=result.transferable_skills,
                relevant_experience=result.relevant_experience,
                strengths=result.strengths,
                concerns=result.concerns,
                score_breakdown=job_recommendation_service.factor_breakdown_models(
                    result.score_breakdown
                ),
                match_reasons=result.match_reasons,
                improvement_suggestions=result.improvement_suggestions,
                match_explanation=result.match_explanation,
                skill_compatibility=result.skill_compatibility,
                experience_compatibility=result.experience_compatibility,
                role_relevance=result.role_relevance,
                application_advice=result.application_advice,
                experience_flexibility_assessment=result.experience_flexibility_assessment,
                evaluation_status=result.evaluation_status,
                evaluation_cached=result.evaluation_cached,
                sufficient_information=result.sufficient_information,
                evaluation_error=result.evaluation_error,
            )
        )

    logger.info(
        "GET /api/jobs/matches returned %s of %s (profile_id=%s engine=gemini)",
        len(items),
        total,
        profile_id,
    )
    return JobMatchListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        profile_id=profile_id,
        message=None,
        evaluation_engine="gemini",
    )


@router.get("", response_model=JobListResponse)
def list_jobs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    source: str | None = Query(None, description="Filter by JobSpy source name"),
    db: Session = Depends(get_db),
) -> JobListResponse:
    """Return saved jobs with pagination and optional source filter."""
    logger.info(
        "GET /api/jobs page=%s page_size=%s source=%s",
        page,
        page_size,
        source,
    )
    items, total = discovery_service.list_jobs(
        db,
        page=page,
        page_size=page_size,
        source=source,
    )
    logger.info("GET /api/jobs returned %s of %s jobs", len(items), total)
    return JobListResponse(
        items=[JobOut.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )
