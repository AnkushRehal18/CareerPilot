"""
Prepare structured job context for Gemini job evaluation.
"""

from __future__ import annotations

import re
from typing import Any

from app.models.job import Job

_SKILL_SPLIT = re.compile(r"[,;|/•\n]+")


def _clean_str(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_skill_list(raw: str | None) -> list[str] | str:
    text = _clean_str(raw)
    if not text:
        return "unavailable"
    parts = _SKILL_SPLIT.split(text)
    out: list[str] = []
    seen: set[str] = set()
    for part in parts:
        item = part.strip(" -\t")
        if not item or len(item) > 80:
            continue
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out or "unavailable"


def _description_text(job: Job) -> str:
    for candidate in (
        job.description_normalized,
        job.description,
    ):
        text = _clean_str(candidate)
        if text:
            return text
    return "unavailable"


def job_has_minimal_content(job: Job) -> bool:
    """Conservative gate: skip jobs with no usable title."""
    return bool(_clean_str(job.title))


def build_job_context(job: Job) -> dict[str, Any]:
    """Return a JSON-serializable job context; never invent requirements."""
    workplace = _clean_str(job.workplace_type)
    is_remote = bool(job.is_remote) or (
        workplace is not None and "remote" in workplace.casefold()
    )

    exp: Any
    if job.experience_min is None and job.experience_max is None:
        exp = "unavailable"
    else:
        exp = {
            "minimum_years": job.experience_min
            if job.experience_min is not None
            else "unavailable",
            "maximum_years": job.experience_max
            if job.experience_max is not None
            else "unavailable",
        }

    salary_bits: dict[str, Any] = {}
    if _clean_str(job.salary):
        salary_bits["raw"] = job.salary
    if job.salary_min is not None or job.salary_max is not None:
        salary_bits["min"] = job.salary_min if job.salary_min is not None else "unavailable"
        salary_bits["max"] = job.salary_max if job.salary_max is not None else "unavailable"
        salary_bits["currency"] = _clean_str(job.salary_currency) or "unavailable"
        salary_bits["period"] = _clean_str(job.salary_period) or "unavailable"

    return {
        "title": _clean_str(job.title) or "unavailable",
        "company": _clean_str(job.company) or "unavailable",
        "description": _description_text(job),
        "required_skills": _parse_skill_list(job.required_skills),
        "preferred_skills": _parse_skill_list(job.preferred_skills),
        "other_listed_skills": _parse_skill_list(job.skills),
        "responsibilities": _clean_str(job.responsibilities) or "unavailable",
        "qualifications": _clean_str(job.qualifications) or "unavailable",
        "experience_range": exp,
        "location": _clean_str(job.location) or "unavailable",
        "workplace_type": workplace or "unavailable",
        "is_remote": is_remote,
        "employment_type": _clean_str(job.employment_type)
        or _clean_str(job.job_type)
        or "unavailable",
        "salary": salary_bits or "unavailable",
        "education_requirement": _clean_str(job.education) or "unavailable",
        "source": _clean_str(job.source) or "unavailable",
    }
