"""
Serialize / deserialize CandidateProfile rows (JSON text columns).
"""

from __future__ import annotations

import json
from typing import Any

from app.models.resume import CandidateProfile
from app.schemas.profile import (
    CandidateProfileData,
    CandidateProfileOut,
    CertificationEntry,
    EducationEntry,
    EmploymentEntry,
    ProjectEntry,
    SkillsBucket,
)


def _dumps(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def _loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


def _as_dict(item: Any) -> Any:
    """Serialize a nested profile item whether it is a model or already a dict."""
    if item is None:
        return None
    if hasattr(item, "model_dump"):
        return item.model_dump()
    if isinstance(item, dict):
        return item
    return item


def apply_profile_data(row: CandidateProfile, data: CandidateProfileData) -> None:
    """Copy structured profile data onto an ORM row."""
    row.full_name = data.full_name
    row.email = data.email
    row.phone = data.phone
    row.location = data.location
    row.linkedin_url = data.linkedin_url
    row.github_url = data.github_url
    row.portfolio_url = data.portfolio_url
    row.professional_summary = data.professional_summary
    row.total_experience_years = (
        str(data.total_experience_years)
        if data.total_experience_years is not None
        else None
    )
    row.current_job_title = data.current_job_title
    row.previous_job_titles = _dumps(data.previous_job_titles)
    row.companies = _dumps(data.companies)
    row.employment_history = _dumps(
        [_as_dict(e) for e in (data.employment_history or [])]
    )
    skills = data.skills
    row.skills = _dumps(_as_dict(skills) if skills is not None else {})
    row.education = _dumps([_as_dict(e) for e in (data.education or [])])
    row.projects = _dumps([_as_dict(e) for e in (data.projects or [])])
    row.certifications = _dumps(
        [_as_dict(e) for e in (data.certifications or [])]
    )
    row.evidence = _dumps(data.evidence)


def row_to_profile_data(row: CandidateProfile) -> CandidateProfileData:
    skills_raw = _loads(row.skills, {})
    skills = SkillsBucket.model_validate(skills_raw) if skills_raw else SkillsBucket()

    years: float | None = None
    if row.total_experience_years not in (None, ""):
        try:
            years = float(row.total_experience_years)
        except ValueError:
            years = None

    return CandidateProfileData(
        full_name=row.full_name,
        email=row.email,
        phone=row.phone,
        location=row.location,
        linkedin_url=row.linkedin_url,
        github_url=row.github_url,
        portfolio_url=row.portfolio_url,
        professional_summary=row.professional_summary,
        total_experience_years=years,
        current_job_title=row.current_job_title,
        previous_job_titles=_loads(row.previous_job_titles, []),
        companies=_loads(row.companies, []),
        employment_history=[
            EmploymentEntry.model_validate(e)
            for e in _loads(row.employment_history, [])
        ],
        skills=skills,
        education=[
            EducationEntry.model_validate(e) for e in _loads(row.education, [])
        ],
        projects=[
            ProjectEntry.model_validate(e) for e in _loads(row.projects, [])
        ],
        certifications=[
            CertificationEntry.model_validate(e)
            for e in _loads(row.certifications, [])
        ],
        evidence=_loads(row.evidence, {}),
    )


def row_to_profile_out(row: CandidateProfile) -> CandidateProfileOut:
    data = row_to_profile_data(row)
    return CandidateProfileOut(
        id=row.id,
        resume_id=row.resume_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
        **data.model_dump(),
    )
