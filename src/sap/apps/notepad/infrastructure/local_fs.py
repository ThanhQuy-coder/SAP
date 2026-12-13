"""Atomic local filesystem adapter for `.txt` and `.md` files (zero %TEMP% usage)."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

from sap.apps.notepad.core import (
    BinaryFileError,
    DocumentStorageError,
    EncodingKind,
    LineEnding,
    compute_sha256_hex,
    decode_bytes,
    encode_text,
)


class LocalFileStorageAdapter:
    """Reads and atomically writes `.txt`/`.md` documents directly in target directories."""

    def read_text_file(self, path: Path) -> tuple[str, EncodingKind, LineEnding, str]:
        """Read file bytes, validate text/encoding, and return content + metadata + SHA-256."""
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise DocumentStorageError(f"Failed to read text file: {path.name}") from exc

        try:
            content, encoding, line_ending = decode_bytes(raw)
        except BinaryFileError:
            raise
        except UnicodeDecodeError as exc:
            raise DocumentStorageError(f"Unsupported text encoding: {path.name}") from exc

        return content, encoding, line_ending, compute_sha256_hex(raw)

    def write_text_file(
        self,
        path: Path,
        content: str,
        encoding: EncodingKind,
        line_ending: LineEnding,
    ) -> str:
        """Atomically write encoded bytes via a temp file in the same target directory."""
        encoded = encode_text(content, encoding, line_ending)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
        try:
            with tmp_path.open("wb") as handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, path)
        except OSError as exc:
            raise DocumentStorageError(f"Failed to save text file: {path.name}") from exc
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
        return compute_sha256_hex(encoded)
