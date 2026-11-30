"""
Safe private storage for uploaded resumes.

Never uses the client-supplied filename as a filesystem path.
"""

from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path

from app.utils.config import settings

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_MIME = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",  # browsers sometimes send this; signature still checked
}

PDF_MAGIC = b"%PDF"
ZIP_MAGIC = b"PK\x03\x04"


class ResumeValidationError(Exception):
    """Invalid upload (type, size, signature)."""


def ensure_resume_dir() -> Path:
    path = settings.RESUME_UPLOAD_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def _extension_for(filename: str | None) -> str:
    if not filename:
        return ""
    return Path(filename).suffix.lower()


def detect_file_type(data: bytes, filename: str | None, content_type: str | None) -> str:
    """
    Return 'pdf' or 'docx' after validating extension, MIME, and magic bytes.
    """
    ext = _extension_for(filename)
    if ext not in ALLOWED_EXTENSIONS:
        raise ResumeValidationError(
            "Unsupported file type. Only PDF and DOCX resumes are accepted."
        )

    mime = (content_type or "").split(";")[0].strip().lower()
    if mime and mime not in ALLOWED_MIME:
        # Be strict when a MIME is provided and is clearly wrong
        if mime.startswith("image/") or mime.startswith("text/") or mime in {
            "application/msword",  # legacy .doc — not supported yet
            "application/zip",
        }:
            if mime == "application/zip" and ext == ".docx":
                pass  # some clients label docx as zip
            elif mime == "application/msword":
                raise ResumeValidationError(
                    "Legacy .doc Word files are not supported. Please upload PDF or DOCX."
                )
            else:
                raise ResumeValidationError(
                    f"Unsupported MIME type '{mime}'. Only PDF and DOCX are accepted."
                )

    if not data:
        raise ResumeValidationError("Uploaded file is empty.")

    max_bytes = settings.RESUME_MAX_BYTES
    if len(data) > max_bytes:
        mb = max_bytes / (1024 * 1024)
        raise ResumeValidationError(
            f"File exceeds maximum size of {mb:.0f} MB."
        )

    if ext == ".pdf":
        if not data.startswith(PDF_MAGIC):
            raise ResumeValidationError(
                "File extension is .pdf but content is not a valid PDF."
            )
        return "pdf"

    # .docx
    if not data.startswith(ZIP_MAGIC):
        raise ResumeValidationError(
            "File extension is .docx but content is not a valid DOCX archive."
        )
    return "docx"


def safe_stored_filename(file_type: str) -> str:
    """Generate a unique filesystem-safe name; never reuse the upload name."""
    suffix = ".pdf" if file_type == "pdf" else ".docx"
    return f"{uuid.uuid4().hex}{suffix}"


def sanitize_original_filename(filename: str | None) -> str:
    raw = (filename or "resume").strip() or "resume"
    # Keep only the basename; strip path traversal
    name = Path(raw.replace("\\", "/")).name
    name = re.sub(r"[^\w.\- ()[\]]+", "_", name)
    return name[:200] or "resume"


def store_resume_bytes(data: bytes, file_type: str) -> tuple[str, Path]:
    """
    Write bytes under the private resumes directory.

    Returns (stored_filename, absolute_path).
    """
    ensure_resume_dir()
    stored_name = safe_stored_filename(file_type)
    dest = settings.RESUME_UPLOAD_DIR / stored_name
    # Refuse to write outside the resumes dir (defense in depth)
    dest.resolve().relative_to(settings.RESUME_UPLOAD_DIR.resolve())
    dest.write_bytes(data)
    logger.info(
        "Stored resume file type=%s size=%s name=%s",
        file_type,
        len(data),
        stored_name,
    )
    return stored_name, dest
