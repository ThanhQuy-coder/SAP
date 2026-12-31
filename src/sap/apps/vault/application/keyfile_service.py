"""Read and atomically write keyfiles independently of the active session."""

import os
import uuid
from pathlib import Path

from sap.apps.vault.core.crypto import MAX_KEYFILE_BYTES, generate_keyfile_bytes
from sap.apps.vault.core.exceptions import CryptoError, InvalidCredentialsError


def read_keyfile_bytes(path: Path) -> bytes:
    """Validate and read a Keyfile 2FA file safely within ``[32, MAX_KEYFILE_BYTES]``."""
    resolved = path.resolve()
    if not resolved.is_file():
        raise InvalidCredentialsError("Keyfile does not exist")
    try:
        size = resolved.stat().st_size
    except OSError as exc:
        raise InvalidCredentialsError("Unable to inspect keyfile") from exc
    if size < 32 or size > MAX_KEYFILE_BYTES:
        raise CryptoError(f"Keyfile size must be between 32 bytes and {MAX_KEYFILE_BYTES} bytes")
    try:
        data = resolved.read_bytes()
    except OSError as exc:
        raise InvalidCredentialsError("Unable to read keyfile") from exc
    if len(data) < 32 or len(data) > MAX_KEYFILE_BYTES:
        raise CryptoError(f"Keyfile size must be between 32 bytes and {MAX_KEYFILE_BYTES} bytes")
    return data


def write_generated_keyfile(dest_path: Path, *, length: int = 64) -> Path:
    """Generate a CSPRNG Keyfile and write it atomically inside ``dest_path.parent``."""
    raw = generate_keyfile_bytes(length)
    resolved = dest_path.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = resolved.parent / f".{resolved.name}.{uuid.uuid4().hex}.tmp"
    try:
        with tmp_path.open("wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, resolved)
        return resolved
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
