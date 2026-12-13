"""Unit tests for M5 RFC 6238 TOTP generator and Keyfile 2FA primitives."""

from __future__ import annotations

import base64

import pytest

from sap.core.crypto import (
    KEYFILE_SIZE,
    combine_password_and_keyfile,
    generate_keyfile_bytes,
)
from sap.core.exceptions import CryptoError
from sap.core.password import generate_totp, normalize_totp_secret


def test_totp_rfc6238_test_vectors_and_otpauth_uri() -> None:
    """Validate RFC 6238 official test vectors for SHA1, SHA256, and SHA512."""
    secret_20 = base64.b32encode(b"12345678901234567890").decode("ascii")
    totp_sha1 = generate_totp(secret_20, timestamp=59, digits=8, algorithm="SHA1")
    assert totp_sha1.code == "94287082"
    assert totp_sha1.remaining_seconds == 1

    totp_6 = generate_totp(
        f"otpauth://totp/SAP:alice@example.com?secret={secret_20}&issuer=SAP",
        timestamp=59,
        digits=6,
        algorithm="SHA1",
    )
    assert totp_6.code == "287082"

    secret_32 = base64.b32encode(b"12345678901234567890123456789012").decode("ascii")
    assert generate_totp(secret_32, timestamp=59, digits=8, algorithm="SHA256").code == "46119246"

    secret_64 = base64.b32encode(
        b"1234567890123456789012345678901234567890123456789012345678901234"
    ).decode("ascii")
    assert generate_totp(secret_64, timestamp=59, digits=8, algorithm="SHA512").code == "90693936"

    with pytest.raises(CryptoError):
        normalize_totp_secret("otpauth://totp/NoSecret?issuer=SAP")
    with pytest.raises(CryptoError):
        normalize_totp_secret("INVALID!BASE32!")
    with pytest.raises(CryptoError):
        generate_totp(secret_20, digits=5)
    with pytest.raises(CryptoError):
        generate_totp(secret_20, period=0)
    with pytest.raises(CryptoError):
        generate_totp(secret_20, algorithm="MD5")


def test_keyfile_generation_and_composite_secret() -> None:
    """Keyfile helper enforces minimum size and creates deterministic composite buffers."""
    kf = generate_keyfile_bytes()
    assert len(kf) == KEYFILE_SIZE

    buf1 = combine_password_and_keyfile("MasterPass!123", kf)
    buf2 = combine_password_and_keyfile("MasterPass!123", kf)
    buf3 = combine_password_and_keyfile("MasterPass!123", generate_keyfile_bytes())
    assert buf1 == buf2
    assert buf1 != buf3

    with pytest.raises(CryptoError):
        generate_keyfile_bytes(16)
    with pytest.raises(CryptoError):
        combine_password_and_keyfile("", kf)
    with pytest.raises(CryptoError):
        combine_password_and_keyfile("MasterPass!123", b"short")
