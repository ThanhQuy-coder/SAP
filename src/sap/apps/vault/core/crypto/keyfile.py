"""Keyfile 2FA utilities combining Master Password with a high-entropy Keyfile."""

from __future__ import annotations

import hashlib
import secrets
import struct

from sap.apps.vault.core.exceptions import CryptoError

KEYFILE_SIZE = 64
MAX_KEYFILE_BYTES = 16 * 1024 * 1024


def generate_keyfile_bytes(length: int = KEYFILE_SIZE) -> bytes:
    """Generate CSPRNG bytes suitable for a SAP 2FA Keyfile."""
    if length < 32:
        raise CryptoError("Keyfile must be at least 32 bytes")
    return secrets.token_bytes(length)


def combine_password_and_keyfile(master_password: str, keyfile_bytes: bytes) -> bytearray:
    """Derive a domain-separated composite secret buffer from password + SHA-256(keyfile)."""
    if not master_password:
        raise CryptoError("Master password cannot be empty")
    if len(keyfile_bytes) < 32:
        raise CryptoError("Keyfile must be at least 32 bytes")
    pw_bytes = master_password.encode("utf-8")
    kf_digest = hashlib.sha256(keyfile_bytes).digest()
    combined = bytearray()
    combined.extend(struct.pack(">I", len(pw_bytes)))
    combined.extend(pw_bytes)
    combined.extend(kf_digest)
    return combined
