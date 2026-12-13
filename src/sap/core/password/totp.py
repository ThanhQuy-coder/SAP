"""Pure-Python RFC 6238 TOTP 2FA code generator."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import struct
import time
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from sap.core.exceptions import CryptoError


@dataclass(frozen=True, slots=True)
class TotpCode:
    """Generated TOTP code and remaining validity seconds in the current window."""

    code: str
    remaining_seconds: int
    period: int


def normalize_totp_secret(raw_secret: str) -> bytes:
    """Parse raw Base32 secret or ``otpauth://`` URI into decoded key bytes."""
    candidate = raw_secret.strip()
    if candidate.lower().startswith("otpauth://"):
        parsed = urlparse(candidate)
        params = parse_qs(parsed.query)
        secret_vals = params.get("secret", [])
        if not secret_vals:
            raise CryptoError("otpauth URI missing secret parameter")
        candidate = secret_vals[0]

    cleaned = candidate.replace(" ", "").replace("-", "").upper()
    if not cleaned:
        raise CryptoError("Empty TOTP secret")
    pad_len = (-len(cleaned)) % 8
    padded = cleaned + ("=" * pad_len)
    try:
        return base64.b32decode(padded, casefold=True)
    except (binascii.Error, ValueError) as exc:
        raise CryptoError("Invalid Base32 TOTP secret") from exc


def generate_totp(
    raw_secret: str,
    *,
    timestamp: float | None = None,
    period: int = 30,
    digits: int = 6,
    algorithm: str = "SHA1",
) -> TotpCode:
    """Compute an RFC 6238 TOTP code using HMAC-SHA1/SHA256/SHA512."""
    if period <= 0:
        raise CryptoError("TOTP period must be positive")
    if not (6 <= digits <= 8):
        raise CryptoError("TOTP digits must be between 6 and 8")

    key = normalize_totp_secret(raw_secret)
    now = time.time() if timestamp is None else timestamp
    counter = int(now // period)
    remaining = period - (int(now) % period)

    algo_norm = algorithm.upper()
    if algo_norm == "SHA1":
        # HMAC-SHA1 is mandated by RFC 6238 / RFC 4226 interoperability (never used for KDF/AEAD)
        hmac_digest = hmac.new(key, struct.pack(">Q", counter), "sha1").digest()
    elif algo_norm == "SHA256":
        hmac_digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha256).digest()
    elif algo_norm == "SHA512":
        hmac_digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha512).digest()
    else:
        raise CryptoError(f"Unsupported TOTP hash algorithm: {algorithm}")

    offset = hmac_digest[-1] & 0x0F
    binary = (
        ((hmac_digest[offset] & 0x7F) << 24)
        | ((hmac_digest[offset + 1] & 0xFF) << 16)
        | ((hmac_digest[offset + 2] & 0xFF) << 8)
        | (hmac_digest[offset + 3] & 0xFF)
    )
    otp = binary % (10**digits)
    return TotpCode(code=str(otp).zfill(digits), remaining_seconds=remaining, period=period)
