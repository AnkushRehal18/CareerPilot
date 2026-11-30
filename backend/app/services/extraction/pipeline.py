"""
Resume profile extraction pipeline.

Primary: Gemini
Optional fallback: deterministic parser (clearly marked; never mixed silently)
"""

from __future__ import annotations

import logging

from app.services.extraction.base import (
    ExtractionOutcome,
    ExtractionProviderError,
)
from app.services.extraction.deterministic_provider import extract_with_deterministic
from app.services.extraction.gemini_provider import extract_with_gemini
from app.utils.config import settings

logger = logging.getLogger(__name__)


def extract_candidate_profile(
    *,
    file_type: str,
    data: bytes,
    text: str | None,
) -> ExtractionOutcome:
    """
    Run Gemini first. On failure, optionally fall back to deterministic parsing.

    Provenance is always explicit via outcome.provider:
    - gemini
    - deterministic_fallback
    """
    gemini_error: ExtractionProviderError | None = None

    try:
        return extract_with_gemini(file_type=file_type, data=data, text=text)
    except ExtractionProviderError as exc:
        gemini_error = exc
        logger.warning(
            "Gemini extraction failed code=%s fallback=%s",
            exc.code,
            settings.RESUME_EXTRACTION_FALLBACK,
        )

    if not settings.RESUME_EXTRACTION_FALLBACK:
        assert gemini_error is not None
        raise gemini_error

    try:
        outcome = extract_with_deterministic(text or "")
    except ExtractionProviderError as fallback_exc:
        # Prefer the original Gemini error message; attach fallback failure.
        primary = str(gemini_error) if gemini_error else "Gemini extraction failed."
        raise ExtractionProviderError(
            f"{primary} Deterministic fallback also failed: {fallback_exc}",
            code=gemini_error.code if gemini_error else fallback_exc.code,
            retryable=False,
        ) from fallback_exc

    note = str(gemini_error) if gemini_error else "Gemini extraction failed."
    outcome.provider = "deterministic_fallback"
    outcome.warnings.append(f"Gemini unavailable or failed: {note}")
    outcome.error = note
    # Status remains success for usable fallback data, but callers should
    # surface the warning/provider so this is never a silent mix.
    return outcome
