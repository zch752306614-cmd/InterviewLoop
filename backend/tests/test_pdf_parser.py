"""Boundary tests for PDF text-layer extraction."""

import io

import pytest
from pypdf import PdfWriter

from app.core.config import settings
from app.services.pdf_parser import ResumeParseError, extract_pdf_text


def blank_pdf() -> bytes:
    """Build a one-page PDF without a text layer."""
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_empty_pdf_is_rejected() -> None:
    with pytest.raises(ResumeParseError, match="文件为空"):
        extract_pdf_text(b"")


def test_oversized_pdf_is_rejected() -> None:
    oversized = b"x" * (settings.resume_max_file_size_mb * 1024 * 1024 + 1)
    with pytest.raises(ResumeParseError, match="MB 限制"):
        extract_pdf_text(oversized)


def test_invalid_pdf_is_rejected() -> None:
    with pytest.raises(ResumeParseError, match="无法解析或已加密"):
        extract_pdf_text(b"this is not a pdf")


def test_scan_like_pdf_is_rejected_with_clear_hint() -> None:
    with pytest.raises(ResumeParseError, match="扫描版 PDF 暂不支持"):
        extract_pdf_text(blank_pdf())
