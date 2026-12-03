"""
Prepare structured candidate context for Gemini job evaluation.

Does not invent missing fields — unavailable values are omitted or marked.
Distinguishes skills evidenced in employment/projects from resume skill-list-only.
"""

from __future__ import annotations

import re
from typing import Any

from app.schemas.profile import CandidateProfileData, SkillsBucket
from app.services.context_text import truncate_text
from app.services.experience_flexibility import EXPERIENCE_FLEXIBILITY_YEARS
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


def _all_listed_skills(skills: SkillsBucket) -> list[str]:
    return _clean_list(
        list(skills.programming_languages or [])
        + list(skills.frameworks or [])
        + list(skills.databases or [])
        + list(skills.tools_and_platforms or [])
        + list(skills.technical_skills or [])
    )


def _skills_evidenced_in_text(skills: list[str], texts: list[str]) -> list[str]:
    """Return listed skills that appear as whole-phrase matches in employment/project text."""
    blob = "\n".join(t for t in texts if t).casefold()
    if not blob:
        return []
    evidenced: list[str] = []
    for skill in skills:
        token = skill.strip()
        if not token:
            continue
        # Word/phrase boundary style match; allow . + # in names (Node.js, C++).
        escaped = re.escape(token.casefold())
        pattern = r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9])"
        if re.search(pattern, blob, flags=re.IGNORECASE):
            evidenced.append(skill)
    return evidenced


def build_candidate_context(profile: CandidateProfileData) -> dict[str, Any]:
    """Return a JSON-serializable candidate context for matching prompts."""
    skills = profile.skills or SkillsBucket()
    truncated_flag = [False]
    listed_skills = _all_listed_skills(skills)

    employment: list[dict[str, Any]] = []
    employment_texts: list[str] = []
    for entry in profile.employment_history or []:
        responsibilities = _clean_list(entry.responsibilities)
        joined = "\n".join(responsibilities)
        joined_trunc = truncate_text(
            joined,
            limit=settings.JOB_MATCH_MAX_JOB_SECTION_CHARS,
            truncated_flag=truncated_flag,
        )
        title = _clean_str(entry.job_title) or "unavailable"
        company = _clean_str(entry.company) or "unavailable"
        employment_texts.append(title)
        employment_texts.append(joined_trunc or "")
        for bullet in responsibilities:
            employment_texts.append(bullet)
        employment.append(
            {
                "job_title": title,
                "company": company,
                "start_date": _clean_str(entry.start_date) or "unavailable",
                "end_date": _clean_str(entry.end_date) or "unavailable",
                "responsibilities": (
                    joined_trunc.split("\n") if joined_trunc else []
                ),
                "experience_type": "professional_employment",
            }
        )

    projects: list[dict[str, Any]] = []
    project_texts: list[str] = []
    for project in profile.projects or []:
        name = _clean_str(project.name) or "unavailable"
        description = truncate_text(
            _clean_str(project.description),
            limit=settings.JOB_MATCH_MAX_PROJECT_DESCRIPTION_CHARS,
            truncated_flag=truncated_flag,
        ) or "unavailable"
        technologies = _clean_list(project.technologies)
        project_texts.append(name)
        if description != "unavailable":
            project_texts.append(description)
        project_texts.extend(technologies)
        projects.append(
            {
                "name": name,
                "description": description,
                "technologies": technologies,
                "experience_type": "project",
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

    evidenced_professional = _skills_evidenced_in_text(listed_skills, employment_texts)
    evidenced_projects = _skills_evidenced_in_text(listed_skills, project_texts)
    evidenced_keys = {s.casefold() for s in evidenced_professional + evidenced_projects}
    listed_only = [s for s in listed_skills if s.casefold() not in evidenced_keys]

    context: dict[str, Any] = {
        "technical_skills": {
            "programming_languages": _clean_list(skills.programming_languages),
            "frameworks": _clean_list(skills.frameworks),
            "databases": _clean_list(skills.databases),
            "tools_and_platforms": _clean_list(skills.tools_and_platforms),
            "other_technical_skills": _clean_list(skills.technical_skills),
        },
        "soft_skills": _clean_list(skills.soft_skills),
        "skill_evidence": {
            "evidenced_in_professional_employment": evidenced_professional
            or "unavailable",
            "evidenced_in_projects": evidenced_projects or "unavailable",
            "listed_in_skills_section_only": listed_only or "unavailable",
            "note": (
                "Treat evidenced_in_professional_employment as stronger proof than "
                "listed_in_skills_section_only. Do not treat a skill-list entry alone "
                "as proof of professional production experience."
            ),
        },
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
        "matching_policy": {
            "experience_flexibility_years": EXPERIENCE_FLEXIBILITY_YEARS,
            "priority": (
                "professional_employment_responsibilities_and_evidenced_skills"
            ),
            "skill_list_alone_is_not_professional_proof": True,
        },
    }
    if truncated_flag[0]:
        context["context_truncated"] = True
    return context
