"""Shared types for resume extraction providers."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.schemas.profile import CandidateProfileData, SkillsBucket


class ExtractionProviderError(Exception):
    """Provider-level extraction failure with a safe user-facing message."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "provider_error",
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


@dataclass
class ExtractionOutcome:
    profile: CandidateProfileData
    provider: str
    model: str | None = None
    status: str = "success"  # success | partial | failed
    error: str | None = None
    warnings: list[str] = field(default_factory=list)


def is_usable_profile(data: CandidateProfileData | None) -> bool:
    """True when the profile has at least one meaningful extracted field."""
    if data is None:
        return False
    skills = data.skills or SkillsBucket()
    skill_count = sum(
        len(getattr(skills, name) or [])
        for name in (
            "technical_skills",
            "programming_languages",
            "frameworks",
            "databases",
            "tools_and_platforms",
            "soft_skills",
        )
    )
    return any(
        [
            bool(data.full_name and data.full_name.strip()),
            bool(data.email and data.email.strip()),
            bool(data.phone and data.phone.strip()),
            bool(data.location and data.location.strip()),
            bool(data.professional_summary and data.professional_summary.strip()),
            data.total_experience_years is not None,
            bool(data.current_job_title and data.current_job_title.strip()),
            bool(data.previous_job_titles),
            bool(data.companies),
            bool(data.employment_history),
            bool(data.education),
            bool(data.projects),
            bool(data.certifications),
            skill_count > 0,
        ]
    )


def fold_field_evidence(
    evidence: dict[str, str],
    items: list,
) -> dict[str, str]:
    """Merge structured field_evidence items into the string evidence map."""
    merged = dict(evidence or {})
    for item in items or []:
        field_name = getattr(item, "field_name", None) or (
            item.get("field_name") if isinstance(item, dict) else None
        )
        if not field_name:
            continue
        source = getattr(item, "source_text", None) or (
            item.get("source_text") if isinstance(item, dict) else None
        )
        value = getattr(item, "extracted_value", None) or (
            item.get("extracted_value") if isinstance(item, dict) else None
        )
        confidence = getattr(item, "confidence", None) or (
            item.get("confidence") if isinstance(item, dict) else None
        )
        parts: list[str] = []
        if source and str(source).strip():
            parts.append(str(source).strip())
        elif value and str(value).strip():
            parts.append(str(value).strip())
        if confidence:
            # Confidence is a relative signal, not certainty.
            parts.append(f"confidence={confidence} (relative, not certainty)")
        if parts:
            merged[str(field_name)] = " | ".join(parts)
    return merged
