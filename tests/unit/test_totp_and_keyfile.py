"""Unit tests for Keyfile 2FA primitives, bounded reading, and legacy JSON tolerance."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sap.application import read_keyfile_bytes, write_generated_keyfile
from sap.core.crypto import (
    KEYFILE_SIZE,
    MAX_KEYFILE_BYTES,
    combine_password_and_keyfile,
    generate_keyfile_bytes,
)
from sap.core.exceptions import CryptoError, InvalidCredentialsError
from sap.core.models import CipherAlgorithm, VaultEntry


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


def test_read_and_write_keyfile_helpers(tmp_path: Path) -> None:
    """Keyfile I/O helpers write atomically and enforce [32, MAX_KEYFILE_BYTES] bounds."""
    kf_path = write_generated_keyfile(tmp_path / "keys" / "sap.key")
    assert kf_path.is_file()
    data = read_keyfile_bytes(kf_path)
    assert len(data) == KEYFILE_SIZE

    with pytest.raises(InvalidCredentialsError):
        read_keyfile_bytes(tmp_path / "missing.key")

    tiny = tmp_path / "tiny.key"
    tiny.write_bytes(b"too-short")
    with pytest.raises(CryptoError):
        read_keyfile_bytes(tiny)

    oversized = tmp_path / "huge.key"
    with oversized.open("wb") as fh:
        fh.seek(MAX_KEYFILE_BYTES)
        fh.write(b"\x01")
    with pytest.raises(CryptoError):
        read_keyfile_bytes(oversized)


def test_vault_entry_ignores_legacy_totp_secret_field() -> None:
    """Legacy entry JSON containing totp_secret deserializes cleanly without storing it."""
    legacy_payload = json.dumps(
        {
            "schema_version": 1,
            "title": "Legacy Entry",
            "category": "web",
            "tags": [],
            "username": "alice",
            "password": "StrongPassword!2026",
            "url": "https://example.com",
            "notes": "",
            "favorite": False,
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
            "password_updated_at": "2026-01-01T00:00:00Z",
            "deleted_at": None,
            "totp_secret": "JBSWY3DPEHPK3PXP",
        }
    ).encode("utf-8")

    entry = VaultEntry.from_payload_bytes(
        "legacy-1",
        legacy_payload,
        record_version=1,
        cipher_id=CipherAlgorithm.AES_256_GCM,
    )
    assert entry.title == "Legacy Entry"
    assert not hasattr(entry, "totp_secret")
    assert b"totp_secret" not in entry.to_payload_bytes()
