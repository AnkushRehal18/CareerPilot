"""
Orchestrate resume upload and candidate profile extraction.

Primary extraction: Gemini. Optional deterministic fallback with explicit provenance.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.resume import CandidateProfile, Resume
from app.schemas.profile import ResumeStatusOut, ResumeUploadResponse
from app.services.extraction import (
    ExtractionProviderError,
    extract_candidate_profile,
    is_usable_profile,
)
from app.services.profile_persistence import (
    apply_profile_data,
    row_to_profile_data,
    row_to_profile_out,
)
from app.services.resume_storage import (
    detect_file_type,
    sanitize_original_filename,
    store_resume_bytes,
)
from app.services.resume_text_extractor import (
    ResumeExtractionError,
    extract_text,
)

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def upload_and_extract(
    db: Session,
    *,
    data: bytes,
    filename: str | None,
    content_type: str | None,
) -> ResumeUploadResponse:
    """
    Validate, store, extract via Gemini (with optional fallback), and persist.

    Does not log resume body, email, or phone.
    Never overwrites an existing usable profile with empty/invalid extraction output.
    """
    file_type = detect_file_type(data, filename, content_type)

    original = sanitize_original_filename(filename)
    logger.info(
        "Resume upload received file_type=%s size_bytes=%s filename_len=%s",
        file_type,
        len(data),
        len(original or ""),
    )
    stored_name, dest = store_resume_bytes(data, file_type)
    logger.info("Resume file stored name=%s", stored_name)

    resume = Resume(
        original_filename=original,
        stored_filename=stored_name,
        stored_path=str(dest),
        content_type=content_type,
        file_type=file_type,
        size_bytes=len(data),
        extraction_status="pending",
    )
    db.add(resume)
    db.flush()

    existing_profile = (
        db.query(CandidateProfile).order_by(CandidateProfile.id.desc()).first()
    )
    existing_usable = (
        is_usable_profile(row_to_profile_data(existing_profile))
        if existing_profile is not None
        else False
    )

    profile_out = None
    message = "Resume uploaded."
    local_text: str | None = None

    # Always attempt local text extraction for storage / DOCX Gemini input / fallback.
    try:
        local = extract_text(data, file_type)
        local_text = local.text
        resume.extracted_text = local_text
        if local.warning:
            # Keep as soft note until provider result lands
            resume.extraction_error = local.warning
        logger.info(
            "Local text extraction ok resume_id=%s chars=%s",
            resume.id,
            len(local_text or ""),
        )
    except ResumeExtractionError as exc:
        # PDF scanned/empty: Gemini may still read PDF bytes; DOCX needs text.
        logger.warning(
            "Local text extraction failed resume_id=%s err=%s",
            resume.id,
            str(exc),
        )
        resume.extracted_text = None
        if file_type == "docx":
            resume.extraction_status = "failed"
            resume.extraction_error = str(exc)
            resume.extraction_provider = None
            resume.extraction_model = None
            db.commit()
            db.refresh(resume)
            return ResumeUploadResponse(
                resume_id=resume.id,
                original_filename=resume.original_filename,
                file_type=resume.file_type,
                size_bytes=resume.size_bytes,
                extraction_status=resume.extraction_status,
                extraction_error=resume.extraction_error,
                extraction_provider=resume.extraction_provider,
                extraction_model=resume.extraction_model,
                profile=row_to_profile_out(existing_profile) if existing_profile else None,
                message=str(exc),
            )
        # For PDF, continue — Gemini native PDF may still succeed.
        local_text = None

    # Commit pending row before the slow Gemini call so status endpoints work
    # and SQLite is not held open for the full extraction.
    db.commit()
    db.refresh(resume)
    logger.info(
        "Resume pending committed resume_id=%s; starting profile extraction",
        resume.id,
    )

    try:
        outcome = extract_candidate_profile(
            file_type=file_type,
            data=data,
            text=local_text,
        )
        resume.extraction_provider = outcome.provider
        resume.extraction_model = outcome.model
        resume.extracted_at = _utcnow()
        resume.extraction_status = outcome.status

        notes = list(outcome.warnings or [])
        if outcome.error:
            notes.append(outcome.error)
        resume.extraction_error = "; ".join(notes) if notes else None

        if is_usable_profile(outcome.profile):
            profile = existing_profile
            if profile is None:
                profile = CandidateProfile()
                db.add(profile)
            profile.resume_id = resume.id
            apply_profile_data(profile, outcome.profile)
            db.flush()
            profile_out = row_to_profile_out(profile)
            if outcome.provider == "gemini":
                message = "Resume uploaded and profile extracted with Gemini."
            elif outcome.provider == "deterministic_fallback":
                message = (
                    "Gemini extraction failed; profile extracted with deterministic "
                    "fallback. Review carefully."
                )
            else:
                message = "Resume uploaded and profile extracted."
        else:
            # Should be rare (providers raise on empty); preserve existing profile.
            resume.extraction_status = "failed"
            resume.extraction_error = (
                (resume.extraction_error + "; " if resume.extraction_error else "")
                + "Extraction produced no usable fields; existing profile preserved."
            )
            message = resume.extraction_error
            if existing_profile is not None and existing_usable:
                profile_out = row_to_profile_out(existing_profile)

    except ExtractionProviderError as exc:
        resume.extraction_status = "failed"
        resume.extraction_error = str(exc)
        resume.extraction_provider = None
        resume.extraction_model = None
        resume.extracted_at = _utcnow()
        message = str(exc)
        logger.warning(
            "Resume extraction failed resume_id=%s code=%s",
            resume.id,
            exc.code,
        )
        # Preserve prior successful profile
        if existing_profile is not None and existing_usable:
            profile_out = row_to_profile_out(existing_profile)
            message = f"{message} Existing profile was preserved."
    except Exception:  # pragma: no cover
        resume.extraction_status = "failed"
        resume.extraction_error = "Unexpected error while extracting resume profile."
        resume.extracted_at = _utcnow()
        message = resume.extraction_error
        logger.exception("Unexpected resume extraction error resume_id=%s", resume.id)
        if existing_profile is not None and existing_usable:
            profile_out = row_to_profile_out(existing_profile)

    db.commit()
    db.refresh(resume)
    if profile_out is not None and resume.extraction_status in ("success", "partial"):
        profile = (
            db.query(CandidateProfile)
            .filter(CandidateProfile.resume_id == resume.id)
            .order_by(CandidateProfile.id.desc())
            .first()
        )
        if profile:
            profile_out = row_to_profile_out(profile)

    logger.info(
        "Resume upload complete resume_id=%s status=%s provider=%s has_profile=%s",
        resume.id,
        resume.extraction_status,
        resume.extraction_provider,
        profile_out is not None,
    )
    return ResumeUploadResponse(
        resume_id=resume.id,
        original_filename=resume.original_filename,
        file_type=resume.file_type,
        size_bytes=resume.size_bytes,
        extraction_status=resume.extraction_status,
        extraction_error=resume.extraction_error,
        extraction_provider=resume.extraction_provider,
        extraction_model=resume.extraction_model,
        profile=profile_out,
        message=message,
    )


def get_latest_status(db: Session) -> ResumeStatusOut:
    resume = db.query(Resume).order_by(Resume.id.desc()).first()
    if resume is None:
        return ResumeStatusOut(message="No resume uploaded yet.")
    return ResumeStatusOut(
        resume_id=resume.id,
        original_filename=resume.original_filename,
        file_type=resume.file_type,
        size_bytes=resume.size_bytes,
        extraction_status=resume.extraction_status,
        extraction_error=resume.extraction_error,
        extraction_provider=resume.extraction_provider,
        extraction_model=resume.extraction_model,
        has_extracted_text=bool(resume.extracted_text),
        created_at=resume.created_at,
        updated_at=resume.updated_at,
        message=None,
    )
