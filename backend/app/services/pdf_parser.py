"""PDF text-layer extraction for resumes, analogous to Apache Tika / PDFBox.

只处理带文本层的 PDF；扫描件（图片型）明确拒绝，不假装能识别。
"""

import io

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.config import settings


class ResumeParseError(ValueError):
    """Raised when a PDF cannot yield usable text within configured limits."""


def extract_pdf_text(data: bytes) -> tuple[str, int]:
    """Return normalized text and page count, raising ResumeParseError on any violation."""
    max_bytes = settings.resume_max_file_size_mb * 1024 * 1024
    if not data:
        raise ResumeParseError("PDF 文件为空")
    if len(data) > max_bytes:
        raise ResumeParseError(f"PDF 超过 {settings.resume_max_file_size_mb}MB 限制")
    try:
        reader = PdfReader(io.BytesIO(data))
        page_count = len(reader.pages)
        chunks = [page.extract_text() or "" for page in reader.pages]
    except (PdfReadError, OSError, ValueError) as exc:
        raise ResumeParseError("PDF 文件无法解析或已加密") from exc

    if page_count > settings.resume_max_pages:
        raise ResumeParseError(f"PDF 超过 {settings.resume_max_pages} 页限制")

    text = "\n".join(chunk.strip() for chunk in chunks if chunk.strip()).strip()
    if not text:
        raise ResumeParseError("未检测到文本层，扫描版 PDF 暂不支持，请改用纯文本粘贴")
    if len(text) > settings.resume_max_text_length:
        raise ResumeParseError(f"抽取文本超过 {settings.resume_max_text_length} 字符限制")
    return text, page_count
