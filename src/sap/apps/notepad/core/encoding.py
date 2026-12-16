"""Pure-Python encoding detection, line-ending normalization, and binary checks."""

from __future__ import annotations

import hashlib
from pathlib import Path

from sap.apps.notepad.core.exceptions import BinaryFileError
from sap.apps.notepad.core.models import EncodingKind, LineEnding

MARKDOWN_EXTENSIONS: frozenset[str] = frozenset({".md", ".markdown", ".mdown", ".mkd"})
SUPPORTED_TEXT_EXTENSIONS: frozenset[str] = frozenset({".txt"}) | MARKDOWN_EXTENSIONS


def is_markdown_path(path: Path | None) -> bool:
    """Return True when ``path`` has a Markdown file extension (defaults True for untitled)."""
    if path is None:
        return True
    return path.suffix.lower() in MARKDOWN_EXTENSIONS


def is_supported_text_extension(path: Path) -> bool:
    """Return True when ``path`` is a primary `.txt` or Markdown document."""
    return path.suffix.lower() in SUPPORTED_TEXT_EXTENSIONS


def normalize_to_lf(text: str) -> str:
    """Normalize CRLF/CR line breaks to internal LF representation."""
    if "\r" not in text:
        return text
    return text.replace("\r\n", "\n").replace("\r", "\n")


def apply_line_ending(text: str, line_ending: LineEnding) -> str:
    """Convert internal LF text to target disk line-ending sequence."""
    lf_text = normalize_to_lf(text)
    if line_ending is LineEnding.CRLF:
        return lf_text.replace("\n", "\r\n")
    return lf_text


def detect_line_ending(text: str, default: LineEnding = LineEnding.CRLF) -> LineEnding:
    """Detect dominant line ending in decoded text."""
    if "\r\n" in text:
        return LineEnding.CRLF
    if "\n" in text:
        return LineEnding.LF
    return default


def compute_sha256_hex(data: str | bytes) -> str:
    """Compute SHA-256 hex digest of text or raw bytes."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def decode_bytes(
    raw: bytes,
    *,
    default_eol: LineEnding = LineEnding.CRLF,
) -> tuple[str, EncodingKind, LineEnding]:
    """Decode raw file bytes into LF-normalized text, detected encoding, and line ending."""
    if raw.startswith(b"\xef\xbb\xbf"):
        encoding = EncodingKind.UTF8_BOM
        decoded = raw[3:].decode("utf-8")
    elif raw.startswith(b"\xff\xfe"):
        encoding = EncodingKind.UTF16_LE
        decoded = raw[2:].decode("utf-16-le")
    elif raw.startswith(b"\xfe\xff"):
        encoding = EncodingKind.UTF16_BE
        decoded = raw[2:].decode("utf-16-be")
    else:
        sample = raw[:65536]
        if b"\x00" in sample:
            raise BinaryFileError("Null byte detected; refusing to open binary file as text")
        try:
            encoding = EncodingKind.UTF8
            decoded = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                encoding = EncodingKind.CP1252
                decoded = raw.decode("cp1252")
            except UnicodeDecodeError:
                encoding = EncodingKind.LATIN1
                decoded = raw.decode("latin-1")

    eol = detect_line_ending(decoded, default=default_eol)
    return normalize_to_lf(decoded), encoding, eol


def encode_text(
    text: str,
    encoding: EncodingKind,
    line_ending: LineEnding,
) -> bytes:
    """Encode internal LF text to bytes with BOM (if configured) and target EOL."""
    payload = apply_line_ending(text, line_ending)
    if encoding is EncodingKind.UTF8_BOM:
        return b"\xef\xbb\xbf" + payload.encode("utf-8")
    if encoding is EncodingKind.UTF16_LE:
        return b"\xff\xfe" + payload.encode("utf-16-le")
    if encoding is EncodingKind.UTF16_BE:
        return b"\xfe\xff" + payload.encode("utf-16-be")
    try:
        return payload.encode(encoding.value)
    except UnicodeEncodeError:
        # Preserve characters safely if a legacy single-byte file receives Unicode edits
        return payload.encode("utf-8")
