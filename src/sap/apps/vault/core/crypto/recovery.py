"""Crockford Base32 32-character Recovery Key generation and normalization."""

from __future__ import annotations

import secrets

from sap.apps.vault.core.exceptions import InvalidCredentialsError

CROCKFORD_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
RECOVERY_ENTROPY_BYTES = 20
RECOVERY_CHAR_LENGTH = 32
_GROUP_SIZE = 4

_ALIASES: dict[str, str] = {
    "O": "0",
    "I": "1",
    "L": "1",
}


def encode_crockford_base32(data: bytes) -> str:
    """Encode raw bytes (multiple of 5 bytes) into uppercase Crockford Base32."""
    if len(data) == 0:
        raise ValueError("Data cannot be empty")
    bit_buffer = 0
    bit_count = 0
    chars: list[str] = []
    for byte in data:
        bit_buffer = (bit_buffer << 8) | byte
        bit_count += 8
        while bit_count >= 5:
            bit_count -= 5
            index = (bit_buffer >> bit_count) & 0x1F
            chars.append(CROCKFORD_ALPHABET[index])
    if bit_count > 0:
        index = (bit_buffer << (5 - bit_count)) & 0x1F
        chars.append(CROCKFORD_ALPHABET[index])
    return "".join(chars)


def format_recovery_key(normalized: str) -> str:
    """Format a 32-char Crockford Base32 key into 8 hyphen-separated groups."""
    if len(normalized) != RECOVERY_CHAR_LENGTH:
        raise InvalidCredentialsError("Recovery key must be 32 characters")
    return "-".join(
        normalized[i : i + _GROUP_SIZE] for i in range(0, RECOVERY_CHAR_LENGTH, _GROUP_SIZE)
    )


def generate_recovery_key() -> str:
    """Generate a 160-bit CSPRNG Recovery Key formatted as 8x4 Crockford Base32."""
    entropy = secrets.token_bytes(RECOVERY_ENTROPY_BYTES)
    encoded = encode_crockford_base32(entropy)
    return format_recovery_key(encoded)


def normalize_recovery_key(raw: str) -> str:
    """Strip separators, apply Crockford tolerances (O->0, I/L->1), and validate."""
    cleaned = raw.replace("-", "").replace(" ", "").strip().upper()
    mapped = "".join(_ALIASES.get(ch, ch) for ch in cleaned)
    if len(mapped) != RECOVERY_CHAR_LENGTH:
        raise InvalidCredentialsError("Recovery key must contain 32 Crockford Base32 characters")
    if any(ch not in CROCKFORD_ALPHABET for ch in mapped):
        raise InvalidCredentialsError("Recovery key contains invalid characters")
    return mapped
