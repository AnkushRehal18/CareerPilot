"""
Pydantic schemas for JobSpy discovery, enrichment, and job listing endpoints.
"""

from datetime import datetime

from pydantic import BaseModel, Field

from app.services.discovery_sources import get_discovery_sources


class DiscoverRequest(BaseModel):
    """
    Discovery request.

    Keywords/locations default from searches.yaml when omitted.
    Pass `locations` as separate city strings — never combine cities.
    """

    keywords: list[str] | None = Field(
        default=None,
        description="Search terms. Defaults to queries from searches.yaml.",
    )
    location: str | None = Field(
        default=None,
        description="Single location override (searched alone).",
    )
    locations: list[str] | None = Field(
        default=None,
        description="Multiple locations; each city is searched separately.",
    )
    country: str | None = Field(
        default=None,
        description="Country for Indeed/Glassdoor (defaults from searches.yaml).",
    )
    sources: list[str] | None = Field(
        default=None,
        description=(
            "Discovery sources (JobSpy boards and/or workday). "
            "Defaults to sites from searches.yaml."
        ),
    )
    results_per_keyword: int | None = Field(
        default=None,
        ge=1,
        le=50,
        description="Max results per keyword per source. Defaults from searches.yaml.",
    )


class SourceStat(BaseModel):
    source: str
    status: str
    fetched: int = 0
    saved: int = 0
    duplicates: int = 0
    filtered: int = 0
    empty: int = 0
    errors: int = 0
    message: str | None = None
    # Additive breakdown (request-scoped location gate)
    accepted: int = 0
    rejected_wrong_location: int = 0
    rejected_missing_location: int = 0
    rejected_remote: int = 0


class JobOut(BaseModel):
    id: int
    title: str
    company: str
    location: str | None = None
    job_url: str
    apply_url: str | None = None
    description: str | None = None
    salary: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    job_type: str | None = None
    employment_type: str | None = None
    workplace_type: str | None = None
    skills: str | None = None
    required_skills: str | None = None
    preferred_skills: str | None = None
    qualifications: str | None = None
    education: str | None = None
    experience_min: float | None = None
    experience_max: float | None = None
    responsibilities: str | None = None
    description_normalized: str | None = None
    source: str
    is_remote: bool = False
    search_keyword: str | None = None
    enrichment_status: str = "pending"
    enrichment_attempted: bool = False
    enriched_at: datetime | None = None
    enrichment_error: str | None = None
    enrichment_provenance: str | None = None
    enrichment_tiers_used: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DiscoverJobOut(JobOut):
    """Job included in a discovery run response (new or previously saved)."""

    is_new_in_run: bool = True
    matched_search_location: str | None = None


class DiscoverResponse(BaseModel):
    jobs: list[DiscoverJobOut]
    stats: list[SourceStat]
    total_fetched: int
    total_saved: int
    total_duplicates: int
    total_filtered: int = 0
    supported_sources: list[str] = Field(default_factory=get_discovery_sources)
    # Additive discovery-run metadata
    discovery_run_id: int | None = None
    requested_locations: list[str] = Field(default_factory=list)
    previously_saved_count: int = 0
    rejected_wrong_location: int = 0
    rejected_missing_location: int = 0
    rejected_remote: int = 0


class JobListResponse(BaseModel):
    items: list[JobOut]
    total: int
    page: int
    page_size: int


class EnrichRequest(BaseModel):
    """Batch enrichment of pending/failed jobs."""

    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Max number of jobs to enrich in this request.",
    )
    force: bool = Field(
        default=False,
        description="Re-enrich even jobs that already succeeded.",
    )


class EnrichOneRequest(BaseModel):
    force: bool = Field(
        default=False,
        description="Re-enrich even if this job already succeeded.",
    )


class EnrichResponse(BaseModel):
    jobs: list[JobOut]
    total: int
    succeeded: int
    failed: int
    skipped: int = 0


class FactorBreakdown(BaseModel):
    factor: str
    score: float | None = None
    configured_weight: float
    effective_weight: float | None = None
    included: bool
    unavailable_reason: str | None = None
    details: dict | None = None


class MatchedJobOut(JobOut):
    """
    Job listing fields plus AI match metadata.

    Legacy fields (match_reasons, missing_skills, score_breakdown) remain for
    existing frontend consumers; newer AI fields are additive.
    """

    match_score: float | None = None
    match_level: str | None = None
    recommendation: str | None = None
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    missing_required_skills: list[str] = Field(default_factory=list)
    missing_preferred_skills: list[str] = Field(default_factory=list)
    transferable_skills: list[str] = Field(default_factory=list)
    relevant_experience: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    concerns: list[str] = Field(default_factory=list)
    score_breakdown: list[FactorBreakdown] = Field(default_factory=list)
    match_reasons: list[str] = Field(default_factory=list)
    improvement_suggestions: list[str] = Field(default_factory=list)
    match_explanation: str | None = None
    skill_compatibility: str | None = None
    experience_compatibility: str | None = None
    role_relevance: str | None = None
    application_advice: str | None = None
    experience_flexibility_assessment: str | None = None
    evaluation_status: str | None = None
    evaluation_cached: bool = False
    sufficient_information: bool | None = None
    evaluation_error: str | None = None


class JobMatchListResponse(BaseModel):
    items: list[MatchedJobOut]
    total: int
    page: int
    page_size: int
    profile_id: int | None = None
    message: str | None = None
    evaluation_engine: str = "gemini"
