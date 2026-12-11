from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.rag.errors import DocumentValidationError

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md", ".markdown"}


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int | None
    text: str


def normalized_filename(filename: str | None) -> tuple[str, str]:
    supplied_name = (filename or "").replace("\\", "/").split("/")[-1]
    name = unicodedata.normalize("NFKC", supplied_name).strip()
    if not name or name in {".", ".."}:
        raise DocumentValidationError("A valid filename is required")
    extension = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if extension not in SUPPORTED_EXTENSIONS:
        raise DocumentValidationError("Supported formats are PDF, TXT, and Markdown")
    safe_name = "".join(ch for ch in name if unicodedata.category(ch) not in {"Cc", "Cf"})
    return safe_name[:255], extension


def clean_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).replace("\r\n", "\n").replace("\r", "\n")
    normalized = "".join(
        char for char in normalized if char in "\n\t" or unicodedata.category(char)[0] != "C"
    )
    lines = [re.sub(r"[\t ]+", " ", line).strip() for line in normalized.split("\n")]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned


def extract_document(
    filename: str,
    content: bytes,
    *,
    max_pdf_pages: int,
) -> list[ExtractedPage]:
    _, extension = normalized_filename(filename)
    if not content:
        raise DocumentValidationError("The document is empty")
    if extension in {".txt", ".md", ".markdown"}:
        try:
            text = content.decode("utf-8-sig", errors="strict")
        except UnicodeDecodeError:
            raise DocumentValidationError(
                "Text and Markdown documents must use UTF-8 encoding"
            ) from None
        cleaned = clean_text(text)
        if not cleaned:
            raise DocumentValidationError("No readable text was found in the document")
        return [ExtractedPage(page_number=None, text=cleaned)]

    if not content.lstrip()[:1024].startswith(b"%PDF-"):
        raise DocumentValidationError("The file does not contain a valid PDF header")
    try:
        reader = PdfReader(BytesIO(content), strict=False)
        if reader.is_encrypted:
            raise DocumentValidationError("Password-protected PDFs are not supported")
        if len(reader.pages) > max_pdf_pages:
            raise DocumentValidationError(f"PDFs may contain at most {max_pdf_pages} pages")
        pages = [
            ExtractedPage(page_number=index + 1, text=clean_text(page.extract_text() or ""))
            for index, page in enumerate(reader.pages)
        ]
    except DocumentValidationError:
        raise
    except (PdfReadError, ValueError, TypeError, KeyError):
        raise DocumentValidationError("The PDF could not be read") from None
    if not any(page.text for page in pages):
        raise DocumentValidationError("No readable text was found in the PDF")
    return pages
