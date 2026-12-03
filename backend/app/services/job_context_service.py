"""
Prepare structured job context for Gemini job evaluation.
"""

from __future__ import annotations

import re
from typing import Any

from app.models.job import Job
from app.services.context_text import truncate_text
from app.services.experience_flexibility import (
    EXPERIENCE_FLEXIBILITY_YEARS,
    classify_experience_flexibility,
    extract_experience_hint_from_text,
    parse_years,
)
from app.utils.config import settings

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


def _description_text(job: Job) -> str | None:
    for candidate in (
        job.description_normalized,
        job.description,
    ):
        text = _clean_str(candidate)
        if text:
            return text
    return None


def job_has_minimal_content(job: Job) -> bool:
    """Conservative gate: skip jobs with no usable title."""
    return bool(_clean_str(job.title))


_INTERNSHIP_ROLE = re.compile(
    r"(?i)\b(?:intern(?:ship)?s?|trainees?|apprentices?(?:hip)?)\b"
)


def is_internship_role(job: Job) -> bool:
    """
    True when the posting is an internship / trainee / apprenticeship role.

    Used to exclude these from Recommended Jobs. Prefers title and employment
    type fields; does not treat a bare mention of mentoring interns in a
    senior JD as an internship role.
    """
    for field in (job.job_type, job.employment_type):
        text = _clean_str(field)
        if text and _INTERNSHIP_ROLE.search(text):
            return True

    title = _clean_str(job.title)
    if title and _INTERNSHIP_ROLE.search(title):
        return True

    return False


def build_job_context(job: Job) -> dict[str, Any]:
    """Return a JSON-serializable job context; never invent requirements."""
    truncated_flag = [False]
    workplace = _clean_str(job.workplace_type)
    is_remote = bool(job.is_remote) or (
        workplace is not None and "remote" in workplace.casefold()
    )

    description = truncate_text(
        _description_text(job),
        limit=settings.JOB_MATCH_MAX_JOB_DESCRIPTION_CHARS,
        truncated_flag=truncated_flag,
    )
    responsibilities = truncate_text(
        _clean_str(job.responsibilities),
        limit=settings.JOB_MATCH_MAX_JOB_SECTION_CHARS,
        truncated_flag=truncated_flag,
    )
    qualifications = truncate_text(
        _clean_str(job.qualifications),
        limit=settings.JOB_MATCH_MAX_JOB_SECTION_CHARS,
        truncated_flag=truncated_flag,
    )

    if job.experience_min is None and job.experience_max is None:
        hint = extract_experience_hint_from_text(description)
        if hint:
            exp: Any = hint
        else:
            exp = "unavailable"
    else:
        exp = {
            "minimum_years": job.experience_min
            if job.experience_min is not None
            else "unavailable",
            "maximum_years": job.experience_max
            if job.experience_max is not None
            else "unavailable",
            "source": "structured_fields",
        }

    salary_bits: dict[str, Any] = {}
    if _clean_str(job.salary):
        salary_bits["raw"] = job.salary
    if job.salary_min is not None or job.salary_max is not None:
        salary_bits["min"] = (
            job.salary_min if job.salary_min is not None else "unavailable"
        )
        salary_bits["max"] = (
            job.salary_max if job.salary_max is not None else "unavailable"
        )
        salary_bits["currency"] = _clean_str(job.salary_currency) or "unavailable"
        salary_bits["period"] = _clean_str(job.salary_period) or "unavailable"

    context: dict[str, Any] = {
        "title": _clean_str(job.title) or "unavailable",
        "company": _clean_str(job.company) or "unavailable",
        "description": description or "unavailable",
        # Structured requirements are never dropped for length.
        "required_skills": _parse_skill_list(job.required_skills),
        "preferred_skills": _parse_skill_list(job.preferred_skills),
        "other_listed_skills": _parse_skill_list(job.skills),
        "responsibilities": responsibilities or "unavailable",
        "qualifications": qualifications or "unavailable",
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
        "matching_policy": {
            "experience_flexibility_years": EXPERIENCE_FLEXIBILITY_YEARS,
            "note": (
                "When job minimum experience is within "
                f"{EXPERIENCE_FLEXIBILITY_YEARS} years above the candidate, "
                "they remain eligible for recommendation if responsibilities and "
                "evidenced skills align. Do not auto-reject or auto-recommend."
            ),
        },
    }
    if truncated_flag[0]:
        context["context_truncated"] = True
    return context


def attach_experience_flexibility(
    job_context: dict[str, Any],
    candidate_context: dict[str, Any],
) -> dict[str, Any]:
    """
    Attach non-scoring experience flexibility guidance for Gemini.

    Returns a shallow-copied job context including `experience_flexibility`.
    """
    enriched = dict(job_context)
    candidate_years = parse_years(candidate_context.get("total_experience_years"))

    job_min = None
    exp = enriched.get("experience_range")
    if isinstance(exp, dict):
        job_min = parse_years(exp.get("minimum_years"))

    enriched["experience_flexibility"] = classify_experience_flexibility(
        candidate_years=candidate_years,
        job_minimum_years=job_min,
        flexibility_years=EXPERIENCE_FLEXIBILITY_YEARS,
    )
    return enriched
