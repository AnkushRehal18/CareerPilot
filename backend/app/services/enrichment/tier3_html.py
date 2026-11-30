"""Tier 3: generic HTML / meta / semantic extraction (no site-specific scrapers)."""

from __future__ import annotations

from app.services.enrichment.types import (
    SOURCE_CONFIDENCE,
    ExtractionSource,
    FieldProvenance,
    FieldStatus,
    TierResult,
)
from app.services.job_detail_extractor import extract_html_generic_details

_ATTRS = (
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


def run_tier3_html(html: str, page_url: str) -> TierResult:
    result = TierResult(tier="tier3_html")
    if not html or not html.strip():
        result.skipped = True
        result.skip_reason = "No HTML for generic extraction"
        return result
    try:
        details = extract_html_generic_details(html, page_url)
    except Exception as exc:
        result.error = f"HTML extraction error: {exc}"
        return result

    for attr in _ATTRS:
        value = getattr(details, attr, None)
        if value is None or value == "":
            continue
        result.fields[attr] = FieldProvenance(
            field=attr,
            value=value,
            source=ExtractionSource.HTML.value,
            status=FieldStatus.EXTRACTED.value,
            evidence=(value[:240] if isinstance(value, str) else "html heuristics"),
            confidence=SOURCE_CONFIDENCE[ExtractionSource.HTML.value],
        )

    if details.employment_type:
        result.fields.setdefault(
            "job_type",
            FieldProvenance(
                field="job_type",
                value=details.employment_type,
                source=ExtractionSource.HTML.value,
                status=FieldStatus.EXTRACTED.value,
                confidence=SOURCE_CONFIDENCE[ExtractionSource.HTML.value],
            ),
        )
    if details.workplace_type == "remote":
        result.fields["is_remote"] = FieldProvenance(
            field="is_remote",
            value=True,
            source=ExtractionSource.HTML.value,
            status=FieldStatus.EXTRACTED.value,
            confidence=SOURCE_CONFIDENCE[ExtractionSource.HTML.value],
        )
    if details.description:
        result.fields["_description_normalized"] = FieldProvenance(
            field="_description_normalized",
            value=details.description,
            source=ExtractionSource.HTML.value,
            status=FieldStatus.EXTRACTED.value,
            confidence=SOURCE_CONFIDENCE[ExtractionSource.HTML.value],
        )
    return result
