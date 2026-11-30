"""Tier 1: extract from JobSpy / stored Job fields and description text."""

from __future__ import annotations

from typing import Any

from app.services.enrichment.types import (
    SOURCE_CONFIDENCE,
    ExtractionSource,
    FieldProvenance,
    FieldStatus,
    TierResult,
)
from app.services.job_detail_extractor import ExtractedJobDetails, extract_from_description

_DETAIL_ATTRS = (
    "salary",
    "salary_min",
    "salary_max",
    "salary_currency",
    "skills",
    "qualifications",
    "education",
    "experience_min",
    "experience_max",
    "employment_type",
    "workplace_type",
    "apply_url",
)


def run_tier1_stored(
    *,
    description: str | None,
    jobspy_fields: dict[str, Any] | None = None,
) -> TierResult:
    """
    Use already-available discovery data, then heuristic extraction on the
    stored description. Does not invent values.
    """
    result = TierResult(tier="tier1_stored")
    jobspy_fields = jobspy_fields or {}

    # Promote structured JobSpy discovery values
    for name, value in jobspy_fields.items():
        if value is None or value == "":
            continue
        if name == "is_remote" and value is False:
            continue
        result.fields[name] = FieldProvenance(
            field=name,
            value=value,
            source=ExtractionSource.JOBSPY.value,
            status=FieldStatus.AVAILABLE.value,
            evidence="persisted from JobSpy discovery",
            confidence=SOURCE_CONFIDENCE[ExtractionSource.JOBSPY.value],
        )

    details = extract_from_description(description)
    _merge_details_into_tier(
        result,
        details,
        source=ExtractionSource.DESCRIPTION.value,
        confidence=SOURCE_CONFIDENCE[ExtractionSource.DESCRIPTION.value],
    )

    if details.workplace_type == "remote":
        result.fields.setdefault(
            "is_remote",
            FieldProvenance(
                field="is_remote",
                value=True,
                source=ExtractionSource.DESCRIPTION.value,
                status=FieldStatus.EXTRACTED.value,
                evidence="workplace_type=remote in description",
                confidence=SOURCE_CONFIDENCE[ExtractionSource.DESCRIPTION.value],
            ),
        )

    if details.employment_type and "job_type" not in result.fields:
        result.fields["job_type"] = FieldProvenance(
            field="job_type",
            value=details.employment_type,
            source=ExtractionSource.DESCRIPTION.value,
            status=FieldStatus.EXTRACTED.value,
            confidence=SOURCE_CONFIDENCE[ExtractionSource.DESCRIPTION.value],
        )

    return result


def _merge_details_into_tier(
    result: TierResult,
    details: ExtractedJobDetails,
    *,
    source: str,
    confidence: int,
) -> None:
    for attr in _DETAIL_ATTRS:
        value = getattr(details, attr, None)
        if value is None or value == "":
            continue
        # Do not override JobSpy-promoted values with description heuristics
        if attr in result.fields:
            continue
        evidence = None
        if isinstance(value, str) and len(value) > 0:
            evidence = value[:240]
        result.fields[attr] = FieldProvenance(
            field=attr,
            value=value,
            source=source,
            status=FieldStatus.EXTRACTED.value,
            evidence=evidence,
            confidence=confidence,
        )
