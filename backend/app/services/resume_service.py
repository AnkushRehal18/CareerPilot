"""
Orchestrate resume upload, text extraction, and profile creation.
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.models.resume import CandidateProfile, Resume
from app.schemas.profile import ResumeStatusOut, ResumeUploadResponse
from app.services.profile_extractor import extract_profile
from app.services.profile_persistence import apply_profile_data, row_to_profile_out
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


def upload_and_extract(
    db: Session,
    *,
    data: bytes,
    filename: str | None,
    content_type: str | None,
) -> ResumeUploadResponse:
    """
    Validate, store, extract text, parse profile, and persist.

    Does not log resume body, email, or phone.
    """
    file_type = detect_file_type(data, filename, content_type)

    original = sanitize_original_filename(filename)
    stored_name, dest = store_resume_bytes(data, file_type)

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

    profile_out = None
    message = "Resume uploaded."

    try:
        extraction = extract_text(data, file_type)
        resume.extracted_text = extraction.text
        resume.extraction_status = extraction.status
        resume.extraction_error = extraction.warning

        profile_data = extract_profile(extraction.text)
        # Upsert "current" profile: update latest row if present, else create
        profile = (
            db.query(CandidateProfile)
            .order_by(CandidateProfile.id.desc())
            .first()
        )
        if profile is None:
            profile = CandidateProfile()
            db.add(profile)
        profile.resume_id = resume.id
        apply_profile_data(profile, profile_data)
        db.flush()
        profile_out = row_to_profile_out(profile)

        if extraction.status == "partial":
            message = extraction.warning or "Partial text extraction; profile may be incomplete."
        else:
            message = "Resume uploaded and profile extracted."
    except ResumeExtractionError as exc:
        resume.extraction_status = getattr(exc, "status", "failed") or "failed"
        resume.extraction_error = str(exc)
        resume.extracted_text = None
        message = str(exc)
        logger.warning(
            "Resume extraction failed resume_id=%s status=%s",
            resume.id,
            resume.extraction_status,
        )
    except Exception as exc:  # pragma: no cover - unexpected
        resume.extraction_status = "failed"
        resume.extraction_error = "Unexpected error while extracting resume text."
        message = resume.extraction_error
        logger.exception("Unexpected resume extraction error resume_id=%s", resume.id)

    db.commit()
    db.refresh(resume)
    if profile_out is not None:
        # Refresh timestamps/id after commit
        profile = db.query(CandidateProfile).filter(
            CandidateProfile.resume_id == resume.id
        ).order_by(CandidateProfile.id.desc()).first()
        if profile:
            profile_out = row_to_profile_out(profile)

    return ResumeUploadResponse(
        resume_id=resume.id,
        original_filename=resume.original_filename,
        file_type=resume.file_type,
        size_bytes=resume.size_bytes,
        extraction_status=resume.extraction_status,
        extraction_error=resume.extraction_error,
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
        has_extracted_text=bool(resume.extracted_text),
        created_at=resume.created_at,
        updated_at=resume.updated_at,
        message=None,
    )
