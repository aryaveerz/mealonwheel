"""Best-effort local text extraction from uploaded verification documents.

PDF text extraction uses standard-library zlib to inflate FlateDecode streams and
pull literal text operators. It is intentionally conservative: when no text can be
recovered (for example a scanned image), callers must treat the document as needing
manual Admin review instead of guessing content.
"""

from __future__ import annotations

import re
import zlib

_TEXT_PDF_LITERAL_RE = re.compile(rb"\((?:\\.|[^\\()])*\)\s*(?:Tj|TJ|'|\")")
_STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.S)


def _decode_pdf_literals(chunk: bytes) -> str:
    parts: list[str] = []
    for match in _TEXT_PDF_LITERAL_RE.finditer(chunk):
        raw = match.group(0)
        start = raw.find(b"(")
        end = raw.rfind(b")")
        if start < 0 or end <= start:
            continue
        literal = raw[start + 1 : end]
        literal = (
            literal.replace(b"\\(", b"(")
            .replace(b"\\)", b")")
            .replace(b"\\\\", b"\\")
            .replace(b"\\n", b" ")
            .replace(b"\\r", b" ")
            .replace(b"\\t", b" ")
        )
        text = literal.decode("latin-1", errors="ignore").strip()
        if text:
            parts.append(text)
    return " ".join(parts)


def extract_text_from_bytes(data: bytes, mime_type: str) -> str:
    """Extract readable text from a PDF or plain-text upload; return empty on failure."""
    if not data:
        return ""
    if mime_type in {"text/plain"}:
        return data.decode("utf-8", errors="ignore")[:15000].strip()
    if mime_type != "application/pdf":
        return ""

    chunks: list[str] = []
    for raw_stream in _STREAM_RE.findall(data):
        inflated: bytes | None = None
        try:
            inflated = zlib.decompress(raw_stream)
        except zlib.error:
            inflated = raw_stream
        if b"Tj" in inflated or b"TJ" in inflated:
            text = _decode_pdf_literals(inflated)
            if text:
                chunks.append(text)
    if not chunks:
        # Uncompressed content streams may not use the standard stream regex layout.
        text = _decode_pdf_literals(data)
        if text:
            chunks.append(text)

    joined = re.sub(r"\s+", " ", " ".join(chunks)).strip()
    return joined[:15000]


def extract_text_from_upload(
    data: bytes, mime_type: str
) -> str:
    """Alias kept explicit for callers that pass already-read upload bytes."""
    return extract_text_from_bytes(data, mime_type)
