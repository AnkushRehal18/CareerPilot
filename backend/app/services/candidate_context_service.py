"""
Prepare structured candidate context for Gemini job evaluation.

Does not invent missing fields — unavailable values are omitted or marked.
"""

from __future__ import annotations

from typing import Any

from app.schemas.profile import CandidateProfileData, SkillsBucket
from app.services.context_text import truncate_text
from app.utils.config import settings


def _clean_str(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _clean_list(values: list[str] | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in values or []:
        text = _clean_str(item)
        if not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out


def build_candidate_context(profile: CandidateProfileData) -> dict[str, Any]:
    """Return a JSON-serializable candidate context for matching prompts."""
    skills = profile.skills or SkillsBucket()
    truncated_flag = [False]

    employment: list[dict[str, Any]] = []
    for entry in profile.employment_history or []:
        responsibilities = _clean_list(entry.responsibilities)
        # Bound each responsibility bullet lightly via joined truncation
        joined = "\n".join(responsibilities)
        joined_trunc = truncate_text(
            joined,
            limit=settings.JOB_MATCH_MAX_JOB_SECTION_CHARS,
            truncated_flag=truncated_flag,
        )
        employment.append(
            {
                "job_title": _clean_str(entry.job_title) or "unavailable",
                "company": _clean_str(entry.company) or "unavailable",
                "start_date": _clean_str(entry.start_date) or "unavailable",
                "end_date": _clean_str(entry.end_date) or "unavailable",
                "responsibilities": (
                    joined_trunc.split("\n") if joined_trunc else []
                ),
            }
        )

    projects: list[dict[str, Any]] = []
    for project in profile.projects or []:
        projects.append(
            {
                "name": _clean_str(project.name) or "unavailable",
                "description": truncate_text(
                    _clean_str(project.description),
                    limit=settings.JOB_MATCH_MAX_PROJECT_DESCRIPTION_CHARS,
                    truncated_flag=truncated_flag,
                )
                or "unavailable",
                "technologies": _clean_list(project.technologies),
            }
        )

    education: list[dict[str, Any]] = []
    for edu in profile.education or []:
        education.append(
            {
                "degree": _clean_str(edu.degree) or "unavailable",
                "institution": _clean_str(edu.institution) or "unavailable",
                "field_of_study": _clean_str(edu.field_of_study) or "unavailable",
                "graduation_year": _clean_str(edu.graduation_year) or "unavailable",
                "marks": _clean_str(edu.marks) or "unavailable",
            }
        )

    certifications: list[dict[str, Any]] = []
    for cert in profile.certifications or []:
        certifications.append(
            {
                "name": _clean_str(cert.name) or "unavailable",
                "issuing_organization": _clean_str(cert.issuing_organization)
                or "unavailable",
                "date": _clean_str(cert.date) or "unavailable",
            }
        )

    context: dict[str, Any] = {
        "technical_skills": {
            "programming_languages": _clean_list(skills.programming_languages),
            "frameworks": _clean_list(skills.frameworks),
            "databases": _clean_list(skills.databases),
            "tools_and_platforms": _clean_list(skills.tools_and_platforms),
            "other_technical_skills": _clean_list(skills.technical_skills),
        },
        "soft_skills": _clean_list(skills.soft_skills),
        "current_job_title": _clean_str(profile.current_job_title) or "unavailable",
        "previous_job_titles": _clean_list(profile.previous_job_titles),
        "employment_history": employment or "unavailable",
        "total_experience_years": (
            profile.total_experience_years
            if profile.total_experience_years is not None
            else "unavailable"
        ),
        "projects": projects or "unavailable",
        "education": education or "unavailable",
        "certifications": certifications or "unavailable",
        "location": _clean_str(profile.location) or "unavailable",
        "professional_summary": truncate_text(
            _clean_str(profile.professional_summary),
            limit=settings.JOB_MATCH_MAX_SUMMARY_CHARS,
            truncated_flag=truncated_flag,
        )
        or "unavailable",
        "companies": _clean_list(profile.companies) or "unavailable",
    }
    # Only attach when true so non-truncated contexts keep prior fingerprints.
    if truncated_flag[0]:
        context["context_truncated"] = True
    return context
