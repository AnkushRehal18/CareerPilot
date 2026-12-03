"""
Offline tests for job_match_v3 experience-flexibility matching rules.

No live Gemini API calls.
"""

from __future__ import annotations

from app.schemas.job_evaluation import GeminiJobEvaluationSchema
from app.schemas.profile import (
    CandidateProfileData,
    EmploymentEntry,
    ProjectEntry,
    SkillsBucket,
)
from app.services.ai_job_evaluation_service import (
    SYSTEM_INSTRUCTION,
    USER_PROMPT_TEMPLATE,
    _normalize_evaluation,
    application_advice_for_score,
    fingerprint_inputs,
    recommendation_for_score,
)
from app.services.candidate_context_service import build_candidate_context
from app.services.experience_flexibility import (
    EXPERIENCE_FLEXIBILITY_YEARS,
    classify_experience_flexibility,
    extract_experience_hint_from_text,
)
from app.services.job_context_service import attach_experience_flexibility
from app.utils.config import settings


def _candidate(*, years: float = 2.0, with_laravel_evidence: bool = True) -> dict:
    responsibilities = [
        "Built REST APIs and database schemas in production",
        "Developed React and Node.js features for customers",
    ]
    if with_laravel_evidence:
        responsibilities.append(
            "Maintained Laravel Blade admin portal and MySQL reporting"
        )
    profile = CandidateProfileData(
        current_job_title="Full Stack Developer",
        total_experience_years=years,
        skills=SkillsBucket(
            programming_languages=["Python", "JavaScript", "PHP"],
            frameworks=["React.js", "Laravel", "Next.js", "Django"],
            databases=["MySQL", "PostgreSQL"],
            tools_and_platforms=["Docker", "Git"],
            technical_skills=["REST APIs", "Kubernetes"],  # Kubernetes list-only
            soft_skills=["Communication"],
        ),
        employment_history=[
            EmploymentEntry(
                job_title="Full Stack Developer",
                company="Acme",
                start_date="2024-01",
                end_date="Present",
                responsibilities=responsibilities,
            )
        ],
        projects=[
            ProjectEntry(
                name="Side chatbot",
                description="Personal weekend project using Ollama",
                technologies=["Ollama"],
            )
        ],
    )
    return build_candidate_context(profile)


def _job_context(
    *,
    title: str,
    minimum_years: float | None,
    description: str,
    required: list[str] | str = "unavailable",
    preferred: list[str] | str = "unavailable",
) -> dict:
    exp = (
        {
            "minimum_years": minimum_years,
            "maximum_years": "unavailable",
            "source": "test",
        }
        if minimum_years is not None
        else "unavailable"
    )
    return {
        "title": title,
        "company": "Example Co",
        "description": description,
        "required_skills": required,
        "preferred_skills": preferred,
        "other_listed_skills": "unavailable",
        "responsibilities": "unavailable",
        "qualifications": "unavailable",
        "experience_range": exp,
        "location": "Mohali, India",
        "workplace_type": "onsite",
        "is_remote": False,
        "employment_type": "fulltime",
        "salary": "unavailable",
        "education_requirement": "unavailable",
        "source": "indeed",
    }


def test_prompt_version_default_is_v3():
    assert settings.JOB_MATCH_PROMPT_VERSION == "job_match_v3"
    assert EXPERIENCE_FLEXIBILITY_YEARS == 2
    assert "job_match_v3" in (
        settings.JOB_MATCH_PROMPT_VERSION,
    )


def test_system_prompt_encodes_flexibility_and_professional_priority():
    text = SYSTEM_INSTRUCTION
    assert f"+{EXPERIENCE_FLEXIBILITY_YEARS} YEARS" in text or "FLEXIBILITY" in text
    assert "listed_in_skills_section_only" in text
    assert "Do not auto-reject a 4-year role" in text
    assert "Never invent" in text
    assert "preferred" in text.lower()
    assert "responsibilities" in text.lower()
    assert "{candidate_json}" in USER_PROMPT_TEMPLATE
    assert "{job_json}" in USER_PROMPT_TEMPLATE


def test_fingerprint_includes_prompt_version_so_v1_cache_is_not_reused():
    candidate = _candidate()
    job = attach_experience_flexibility(
        _job_context(
            title="Developer",
            minimum_years=3,
            description="Looking for 3 years of experience with React and APIs.",
        ),
        candidate,
    )
    fp_v3 = fingerprint_inputs(
        candidate_context=candidate,
        job_context=job,
        model_name="gemini-3.5-flash-lite",
        prompt_version="job_match_v3",
    )
    fp_v1 = fingerprint_inputs(
        candidate_context=candidate,
        job_context=job,
        model_name="gemini-3.5-flash-lite",
        prompt_version="job_match_v1",
    )
    assert fp_v3 != fp_v1


def test_experience_flexibility_2_years_relevant_is_within_window():
    result = classify_experience_flexibility(
        candidate_years=2.0,
        job_minimum_years=2.0,
    )
    assert result["status"] == "meets_or_exceeds_minimum"
    assert result["within_flexibility"] is True


def test_experience_flexibility_3_years_still_within_window():
    result = classify_experience_flexibility(
        candidate_years=2.0,
        job_minimum_years=3.0,
    )
    assert result["status"] == "within_flexibility"
    assert result["within_flexibility"] is True
    assert result["years_short"] == 1.0


def test_experience_flexibility_4_years_eligible_not_automatic():
    result = classify_experience_flexibility(
        candidate_years=2.0,
        job_minimum_years=4.0,
    )
    assert result["status"] == "within_flexibility"
    assert result["within_flexibility"] is True
    assert result["years_short"] == 2.0
    assert "Not an automatic match" in result["guidance"]


def test_experience_flexibility_5_to_6_years_lower_priority():
    result = classify_experience_flexibility(
        candidate_years=2.0,
        job_minimum_years=5.0,
    )
    assert result["within_flexibility"] is False
    assert result["status"] in {
        "slightly_beyond_flexibility",
        "well_beyond_flexibility",
    }
    assert "lower priority" in result["guidance"].lower() or "beyond" in result[
        "guidance"
    ].lower()


def test_experience_flexibility_8_years_leadership_generally_skip():
    result = classify_experience_flexibility(
        candidate_years=2.0,
        job_minimum_years=8.0,
    )
    assert result["status"] == "well_beyond_flexibility"
    assert result["within_flexibility"] is False
    assert "Skip" in result["guidance"] or "Weak" in result["guidance"]


def test_unrelated_4_year_role_still_eligible_on_years_only():
    """Years alone stay within window; role fit is Gemini's job, not auto-reject."""
    candidate = _candidate()
    job = attach_experience_flexibility(
        _job_context(
            title="Civil Site Engineer",
            minimum_years=4.0,
            description="4 years civil construction site supervision required.",
            required=["AutoCAD", "Site supervision"],
        ),
        candidate,
    )
    flex = job["experience_flexibility"]
    assert flex["within_flexibility"] is True
    # Context still exposes that this is not an automatic recommend
    assert "Not an automatic match" in flex["guidance"]


def test_job_without_experience_requirement_does_not_invent_one():
    result = classify_experience_flexibility(
        candidate_years=2.0,
        job_minimum_years=None,
    )
    assert result["status"] == "job_experience_not_stated"
    assert "Do not invent" in result["guidance"]
    assert extract_experience_hint_from_text(
        "We are hiring a developer. Competitive salary. Great culture."
    ) is None


def test_extract_experience_hint_from_clear_jd_text():
    hint = extract_experience_hint_from_text(
        "**Experience:** 1-3 Years\nLooking for a Data Scientist."
    )
    assert hint is not None
    assert hint["minimum_years"] == 1.0
    assert hint["maximum_years"] == 3.0


def test_skill_list_alone_not_marked_as_professional_evidence():
    candidate = _candidate(with_laravel_evidence=True)
    evidence = candidate["skill_evidence"]
    evidenced = evidence["evidenced_in_professional_employment"]
    listed_only = evidence["listed_in_skills_section_only"]
    assert isinstance(evidenced, list)
    assert any("Laravel" in s or "React" in s or "REST" in s for s in evidenced)
    assert isinstance(listed_only, list)
    assert any("Kubernetes" in s for s in listed_only)
    assert "Ollama" not in evidenced  # project-only tech should not be employment evidence


def test_transferable_and_preferred_skill_policy_in_prompt():
    assert "Missing preferred skills: small impact" in SYSTEM_INSTRUCTION
    assert "transferable" in SYSTEM_INSTRUCTION.lower()
    assert "equivalent" in SYSTEM_INSTRUCTION.lower()


def test_normalize_keeps_gemini_score_without_weighted_formula():
    parsed = GeminiJobEvaluationSchema(
        match_score=72,
        match_level="Low",  # intentionally wrong; must be corrected from score
        recommendation="Weak Match",
        application_advice="Skip",
        skill_compatibility="Good",
        experience_compatibility="Good",
        role_relevance="Good",
        matched_skills=["React.js"],
        missing_required_skills=[],
        missing_preferred_skills=["GraphQL"],
        explanation="Evidence-based fit with one preferred gap.",
        experience_flexibility_assessment="Within +2 year window.",
        sufficient_information=True,
    )
    normalized = _normalize_evaluation(parsed)
    assert normalized.match_score == 72.0
    assert normalized.match_level == "Good"
    assert normalized.recommendation == recommendation_for_score(72.0)
    assert normalized.application_advice == application_advice_for_score(72.0)
    # Preferred gap must not be turned into a Python re-score
    assert normalized.missing_preferred_skills == ["GraphQL"]


def test_attach_experience_flexibility_uses_candidate_years():
    candidate = _candidate(years=2.0)
    job = attach_experience_flexibility(
        _job_context(
            title="Backend Developer",
            minimum_years=4.0,
            description="Need 4 years backend experience with APIs.",
            required=["REST APIs", "MySQL"],
        ),
        candidate,
    )
    assert job["experience_flexibility"]["candidate_years"] == 2.0
    assert job["experience_flexibility"]["job_minimum_years"] == 4.0
    assert job["experience_flexibility"]["within_flexibility"] is True
