"""
Resume upload and processing status API.
"""

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.models.database import get_db
from app.schemas.profile import ResumeStatusOut, ResumeUploadResponse
from app.services.resume_service import get_latest_status, upload_and_extract
from app.services.resume_storage import ResumeValidationError
from app.utils.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/resume", tags=["Resume"])


@router.post("/upload", response_model=ResumeUploadResponse)
async def upload_resume(
    file: UploadFile = File(..., description="PDF or DOCX resume"),
    db: Session = Depends(get_db),
) -> ResumeUploadResponse:
    """
    Upload a resume, extract text, and build a structured candidate profile.
    """
    filename = file.filename
    content_type = file.content_type
    logger.info(
        "POST /api/resume/upload filename_len=%s content_type=%s",
        len(filename or ""),
        content_type,
    )

    data = await file.read()
    logger.info(
        "POST /api/resume/upload bytes_received=%s",
        len(data),
    )
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    if len(data) > settings.RESUME_MAX_BYTES:
        mb = settings.RESUME_MAX_BYTES / (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum size of {mb:.0f} MB.",
        )

    try:
        # Runs local store + Gemini extraction; can take tens of seconds.
        logger.info("POST /api/resume/upload handing off to upload_and_extract")
        result = upload_and_extract(
            db,
            data=data,
            filename=filename,
            content_type=content_type,
        )
    except ResumeValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    logger.info(
        "POST /api/resume/upload done resume_id=%s status=%s provider=%s",
        result.resume_id,
        result.extraction_status,
        result.extraction_provider,
    )
    return result


@router.get("/status", response_model=ResumeStatusOut)
def resume_status(db: Session = Depends(get_db)) -> ResumeStatusOut:
    """Return the latest resume processing status and basic metadata."""
    return get_latest_status(db)
