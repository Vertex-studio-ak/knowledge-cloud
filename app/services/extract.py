"""Text extraction from uploaded files. Runs server-side only (§0)."""
from __future__ import annotations

import io
import re
from pathlib import Path


class ExtractionError(Exception):
    pass


def _clean(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _from_txt(data: bytes) -> str:
    for enc in ("utf-8", "utf-8-sig", "cp1251", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _from_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ExtractionError("pypdf is not installed") from exc

    # PdfReader raises on malformed input during construction (truncated stream,
    # missing EOF marker, garbage bytes). A corrupt upload is user error, so it
    # must surface as a clean validation message rather than a 500.
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise ExtractionError(
            f"Could not read the PDF — the file appears to be corrupt or truncated "
            f"({type(exc).__name__})."
        ) from exc

    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ExtractionError("PDF is password protected") from exc

    try:
        pages = list(reader.pages)
    except Exception as exc:
        raise ExtractionError(
            f"Could not read the PDF page structure ({type(exc).__name__})."
        ) from exc

    parts = []
    for page in pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception:
            parts.append("")          # skip an unreadable page, keep the rest
    out = "\n\n".join(parts)
    if not out.strip():
        raise ExtractionError(
            "No extractable text found. The PDF is likely a scan; OCR is required."
        )
    return out


def _from_docx(data: bytes) -> str:
    try:
        import docx
    except ImportError as exc:
        raise ExtractionError("python-docx is not installed") from exc

    document = docx.Document(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs]
    # Tables carry real content in policy/spec documents; don't silently drop them.
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


EXTRACTORS = {
    ".txt": _from_txt,
    ".md": _from_txt,
    ".pdf": _from_pdf,
    ".docx": _from_docx,
}


def extract_text(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    extractor = EXTRACTORS.get(ext)
    if extractor is None:
        raise ExtractionError(f"Unsupported file type: {ext or '(none)'}")
    text = _clean(extractor(data))
    if not text:
        raise ExtractionError("File contains no readable text")
    return text
