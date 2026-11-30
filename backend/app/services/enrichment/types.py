"""Shared types for the multi-tier enrichment engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ExtractionSource(str, Enum):
    JOBSPY = "jobspy"
    DESCRIPTION = "description"  # local heuristics on stored JobSpy description
    JSON_LD = "json_ld"
    HTML = "html"
    PLAYWRIGHT = "playwright"
    AI = "ai"
    EXISTING = "existing"  # already on the Job row


class FieldStatus(str, Enum):
    AVAILABLE = "available"  # value present from a trusted source
    EXTRACTED = "extracted"
    NOT_PROVIDED = "not_provided"  # source checked, no value found
    EXTRACTION_FAILED = "extraction_failed"
    NOT_CHECKED = "not_checked"


# Confidence ranks — higher wins when merging competing values
SOURCE_CONFIDENCE: dict[str, int] = {
    ExtractionSource.EXISTING.value: 100,
    ExtractionSource.JOBSPY.value: 90,
    ExtractionSource.JSON_LD.value: 80,
    ExtractionSource.DESCRIPTION.value: 70,
    ExtractionSource.HTML.value: 55,
    ExtractionSource.PLAYWRIGHT.value: 50,
    ExtractionSource.AI.value: 40,
}


@dataclass
class FieldProvenance:
    field: str
    value: Any = None
    source: str = ExtractionSource.EXISTING.value
    status: str = FieldStatus.NOT_CHECKED.value
    evidence: str | None = None
    confidence: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "value": self.value,
            "source": self.source,
            "status": self.status,
            "evidence": self.evidence,
            "confidence": self.confidence,
        }


# Fields the orchestrator may fill on Job
ENRICHABLE_FIELDS: tuple[str, ...] = (
    "salary",
    "salary_min",
    "salary_max",
    "salary_currency",
    "salary_period",
    "experience_min",
    "experience_max",
    "skills",
    "required_skills",
    "preferred_skills",
    "education",
    "qualifications",
    "employment_type",
    "job_type",
    "workplace_type",
    "responsibilities",
    "apply_url",
    "is_remote",
)

# Important gaps that justify attempting a higher tier
IMPORTANT_FIELDS: tuple[str, ...] = (
    "skills",
    "experience_min",
    "experience_max",
    "education",
    "qualifications",
    "employment_type",
    "workplace_type",
    "salary",
    "salary_min",
    "salary_max",
    "salary_currency",
)


@dataclass
class TierResult:
    """Outcome of one enrichment tier."""

    tier: str
    fields: dict[str, FieldProvenance] = field(default_factory=dict)
    html: str | None = None
    error: str | None = None
    skipped: bool = False
    skip_reason: str | None = None

    def values(self) -> dict[str, Any]:
        return {
            name: prov.value
            for name, prov in self.fields.items()
            if prov.value is not None and prov.value != ""
        }


@dataclass
class EnrichmentBundle:
    """Merged enrichment result ready to apply to a Job."""

    fields: dict[str, FieldProvenance] = field(default_factory=dict)
    tiers_used: list[str] = field(default_factory=list)
    tier_errors: dict[str, str] = field(default_factory=dict)
    fetch_error: str | None = None
    description_normalized: str | None = None

    def provenance_dict(self) -> dict[str, Any]:
        return {name: prov.to_dict() for name, prov in self.fields.items()}
