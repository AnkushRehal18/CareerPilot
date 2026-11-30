"""Tier 2: JSON-LD / schema.org JobPosting extraction from HTML."""

from __future__ import annotations

from app.services.enrichment.types import (
    SOURCE_CONFIDENCE,
    ExtractionSource,
    FieldProvenance,
    FieldStatus,
    TierResult,
)
from app.services.job_detail_extractor import extract_json_ld_details

_ATTRS = (
    "description",
    "apply_url",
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
)


def run_tier2_jsonld(html: str, page_url: str) -> TierResult:
    result = TierResult(tier="tier2_jsonld")
    if not html or not html.strip():
        result.skipped = True
        result.skip_reason = "No HTML for JSON-LD extraction"
        return result
    try:
        details = extract_json_ld_details(html, page_url)
    except Exception as exc:
        result.error = f"JSON-LD extraction error: {exc}"
        return result

    if "json-ld" not in (details.extraction_sources or []):
        # Still may have partial data; mark fields that were filled
        pass

    for attr in _ATTRS:
        if attr == "description":
            # Orchestrator keeps original Job.description; normalized copy only
            continue
        value = getattr(details, attr, None)
        if value is None or value == "":
            continue
        result.fields[attr] = FieldProvenance(
            field=attr,
            value=value,
            source=ExtractionSource.JSON_LD.value,
            status=FieldStatus.EXTRACTED.value,
            evidence=(value[:240] if isinstance(value, str) else "json-ld JobPosting"),
            confidence=SOURCE_CONFIDENCE[ExtractionSource.JSON_LD.value],
        )

    if details.employment_type:
        result.fields.setdefault(
            "job_type",
            FieldProvenance(
                field="job_type",
                value=details.employment_type,
                source=ExtractionSource.JSON_LD.value,
                status=FieldStatus.EXTRACTED.value,
                confidence=SOURCE_CONFIDENCE[ExtractionSource.JSON_LD.value],
            ),
        )
    if details.workplace_type == "remote":
        result.fields["is_remote"] = FieldProvenance(
            field="is_remote",
            value=True,
            source=ExtractionSource.JSON_LD.value,
            status=FieldStatus.EXTRACTED.value,
            confidence=SOURCE_CONFIDENCE[ExtractionSource.JSON_LD.value],
        )
    if details.description:
        result.html = None  # unused
        # Stash normalized description on a synthetic field for orchestrator
        result.fields["_description_normalized"] = FieldProvenance(
            field="_description_normalized",
            value=details.description,
            source=ExtractionSource.JSON_LD.value,
            status=FieldStatus.EXTRACTED.value,
            confidence=SOURCE_CONFIDENCE[ExtractionSource.JSON_LD.value],
        )
    return result
