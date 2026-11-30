"""
Extract readable text from PDF (PyMuPDF) and DOCX (python-docx) resumes.

Deterministic only — no OCR, no LLM.
"""

from __future__ import annotations

import logging
import zipfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

logger = logging.getLogger(__name__)

PDF_MAGIC = b"%PDF"
ZIP_MAGIC = b"PK\x03\x04"
MIN_MEANINGFUL_CHARS = 40


class ResumeExtractionError(Exception):
    """Raised when text cannot be extracted from a resume file."""

    def __init__(self, message: str, *, status: str = "failed") -> None:
        super().__init__(message)
        self.status = status


@dataclass
class TextExtractionResult:
    text: str
    page_count: int = 0
    status: str = "success"  # success | partial | failed
    warning: str | None = None


def _normalize_paragraphs(chunks: list[str]) -> str:
    cleaned: list[str] = []
    for chunk in chunks:
        line = " ".join(part for part in chunk.replace("\r", "").splitlines() if part.strip())
        line = " ".join(line.split())
        if line:
            cleaned.append(line)
    # Preserve blank lines between paragraphs for section boundary detection
    return "\n\n".join(cleaned).strip()


def extract_pdf_text(data: bytes) -> TextExtractionResult:
    """Extract text from a PDF. Detects likely scanned (image-only) documents."""
    if not data.startswith(PDF_MAGIC):
        raise ResumeExtractionError("File does not look like a valid PDF.")

    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover
        raise ResumeExtractionError("PDF support is not installed (pymupdf).") from exc

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        msg = str(exc).lower()
        if "password" in msg or "encrypted" in msg:
            raise ResumeExtractionError(
                "PDF is password-protected or encrypted and cannot be read."
            ) from exc
        raise ResumeExtractionError(
            "PDF appears corrupt or unreadable."
        ) from exc

    try:
        if getattr(doc, "needs_pass", False) or getattr(doc, "is_encrypted", False):
            # Some encrypted docs open but still need a password for content
            if doc.page_count == 0:
                raise ResumeExtractionError(
                    "PDF is password-protected or encrypted and cannot be read."
                )

        page_texts: list[str] = []
        image_pages = 0
        for page in doc:
            text = page.get_text("text") or ""
            page_texts.append(text)
            # Heuristic: page has images but almost no text → likely scan
            try:
                has_images = bool(page.get_images(full=True))
            except Exception:
                has_images = False
            if has_images and len(text.strip()) < 20:
                image_pages += 1

        combined = _normalize_paragraphs(page_texts)
        page_count = doc.page_count
    finally:
        doc.close()

    if not combined:
        if image_pages > 0 or page_count > 0:
            raise ResumeExtractionError(
                "No extractable text found. Scanned/image-only PDFs are not "
                "supported yet (OCR coming later).",
                status="failed",
            )
        raise ResumeExtractionError("PDF contains no readable text.")

    if len(combined) < MIN_MEANINGFUL_CHARS and image_pages > 0:
        return TextExtractionResult(
            text=combined,
            page_count=page_count,
            status="partial",
            warning=(
                "Very little text extracted; document may be scanned. "
                "OCR is not supported yet."
            ),
        )

    return TextExtractionResult(text=combined, page_count=page_count, status="success")


def extract_docx_text(data: bytes) -> TextExtractionResult:
    """Extract text from a DOCX, preserving paragraph breaks."""
    if not data.startswith(ZIP_MAGIC):
        raise ResumeExtractionError("File does not look like a valid DOCX (ZIP) archive.")

    try:
        with zipfile.ZipFile(BytesIO(data)) as zf:
            names = set(zf.namelist())
            if "word/document.xml" not in names:
                raise ResumeExtractionError(
                    "File is not a valid DOCX (missing word/document.xml)."
                )
    except zipfile.BadZipFile as exc:
        raise ResumeExtractionError("DOCX appears corrupt or is not a valid ZIP.") from exc

    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover
        raise ResumeExtractionError("DOCX support is not installed (python-docx).") from exc

    try:
        document = Document(BytesIO(data))
    except Exception as exc:
        raise ResumeExtractionError("DOCX appears corrupt or unreadable.") from exc

    paragraphs = [p.text for p in document.paragraphs if p.text and p.text.strip()]

    # Also pull simple table cell text (common in resumes)
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
            if cells:
                paragraphs.append(" | ".join(cells))

    combined = _normalize_paragraphs(paragraphs)
    if not combined:
        raise ResumeExtractionError("DOCX contains no readable text.")

    return TextExtractionResult(text=combined, page_count=1, status="success")


def extract_text(data: bytes, file_type: str) -> TextExtractionResult:
    """Dispatch extraction by normalized file type (pdf|docx)."""
    ft = file_type.lower().lstrip(".")
    if ft == "pdf":
        return extract_pdf_text(data)
    if ft == "docx":
        return extract_docx_text(data)
    raise ResumeExtractionError(f"Unsupported file type: {file_type}")


def extract_text_from_path(path: Path, file_type: str) -> TextExtractionResult:
    data = path.read_bytes()
    if not data:
        raise ResumeExtractionError("Uploaded file is empty.")
    return extract_text(data, file_type)
