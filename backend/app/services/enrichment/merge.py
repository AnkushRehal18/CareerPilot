"""Merge tier results without overwriting higher-confidence values."""

from __future__ import annotations

from typing import Any

from app.services.enrichment.types import (
    ENRICHABLE_FIELDS,
    SOURCE_CONFIDENCE,
    EnrichmentBundle,
    ExtractionSource,
    FieldProvenance,
    FieldStatus,
    TierResult,
)


def _is_empty(value: Any) -> bool:
    return value is None or value == ""


def seed_from_existing(job_values: dict[str, Any]) -> EnrichmentBundle:
    """Start the merge with values already stored on the Job row."""
    bundle = EnrichmentBundle()
    for name in ENRICHABLE_FIELDS:
        if name not in job_values:
            continue
        value = job_values[name]
        if _is_empty(value):
            continue
        if name == "is_remote" and value is False:
            continue
        bundle.fields[name] = FieldProvenance(
            field=name,
            value=value,
            source=ExtractionSource.EXISTING.value,
            status=FieldStatus.AVAILABLE.value,
            confidence=SOURCE_CONFIDENCE[ExtractionSource.EXISTING.value],
        )
    return bundle


def merge_tier(bundle: EnrichmentBundle, tier: TierResult) -> EnrichmentBundle:
    """Merge one tier into the bundle. Lower confidence never clobbers higher."""
    if tier.skipped:
        return bundle
    if tier.tier not in bundle.tiers_used:
        bundle.tiers_used.append(tier.tier)
    if tier.error:
        bundle.tier_errors[tier.tier] = tier.error

    for name, incoming in tier.fields.items():
        if name not in ENRICHABLE_FIELDS:
            continue
        if _is_empty(incoming.value) and incoming.status != FieldStatus.NOT_PROVIDED.value:
            continue

        current = bundle.fields.get(name)
        if current is None or _is_empty(current.value):
            if not _is_empty(incoming.value):
                bundle.fields[name] = incoming
            elif incoming.status == FieldStatus.NOT_PROVIDED.value:
                # Record checked-but-missing only when nothing else is present
                bundle.fields[name] = incoming
            continue

        # Never overwrite with empty
        if _is_empty(incoming.value):
            continue

        # Prefer higher confidence; ties keep existing
        if incoming.confidence > current.confidence:
            bundle.fields[name] = incoming
        elif (
            incoming.confidence == current.confidence
            and isinstance(incoming.value, str)
            and isinstance(current.value, str)
            and len(incoming.value) > len(current.value) * 1.25
        ):
            # Same confidence, substantially longer text (e.g. qualifications)
            bundle.fields[name] = incoming

    return bundle


def missing_important(bundle: EnrichmentBundle, important: tuple[str, ...]) -> list[str]:
    out: list[str] = []
    for name in important:
        prov = bundle.fields.get(name)
        if prov is None or _is_empty(prov.value):
            out.append(name)
    return out


def bundle_values(bundle: EnrichmentBundle) -> dict[str, Any]:
    return {
        name: prov.value
        for name, prov in bundle.fields.items()
        if not _is_empty(prov.value)
    }
