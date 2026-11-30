"""Deterministic resume parsing provider (fallback)."""

from __future__ import annotations

from app.services.extraction.base import (
    ExtractionOutcome,
    ExtractionProviderError,
    is_usable_profile,
)
from app.services.profile_extractor import extract_profile

PROVIDER_NAME = "deterministic"


def extract_with_deterministic(text: str) -> ExtractionOutcome:
    cleaned = (text or "").strip()
    if not cleaned:
        raise ExtractionProviderError(
            "No resume text available for deterministic extraction.",
            code="empty_document",
        )
    profile = extract_profile(cleaned)
    if not is_usable_profile(profile):
        raise ExtractionProviderError(
            "Deterministic extraction found no usable candidate fields.",
            code="empty_profile",
        )
    return ExtractionOutcome(
        profile=profile,
        provider=PROVIDER_NAME,
        model=None,
        status="success",
    )
