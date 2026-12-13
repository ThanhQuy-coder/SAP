"""Unit tests for M11 Dev Scratchpad transforms and HKCU Open-With registration."""

from __future__ import annotations

import pytest

from sap.apps.scratchpad.core import (
    ScratchpadTransformError,
    compute_sha256_sha512,
    convert_unix_timestamp,
    current_timestamps,
    decode_base64_utf8,
    decode_url_text,
    encode_base64_utf8,
    encode_url_text,
    format_json_text,
    generate_uuid_v4,
    minify_json_text,
)
from sap.platform.win32_assoc import (
    InMemoryRegistryBackend,
    is_open_with_registered,
    register_open_with_sap,
    unregister_open_with_sap,
)


def test_scratchpad_json_base64_url_uuid_hash_timestamp_transforms() -> None:
    """All Scratchpad transforms behave deterministically and validate malformed inputs."""
    formatted = format_json_text('{"b":2,"a":1}')
    assert formatted == '{\n  "b": 2,\n  "a": 1\n}'
    assert minify_json_text(formatted) == '{"b":2,"a":1}'

    with pytest.raises(ScratchpadTransformError):
        format_json_text("{not-json}")

    encoded = encode_base64_utf8("Xin chào SAP 123")
    assert decode_base64_utf8(encoded) == "Xin chào SAP 123"
    with pytest.raises(ScratchpadTransformError):
        decode_base64_utf8("%%%bad-base64%%%")

    url_enc = encode_url_text("a b&c=1")
    assert url_enc == "a%20b%26c%3D1"
    assert decode_url_text(url_enc) == "a b&c=1"

    u1 = generate_uuid_v4()
    u2 = generate_uuid_v4()
    assert len(u1) == 36
    assert u1 != u2

    s256, s512 = compute_sha256_sha512("abc")
    assert len(s256) == 64
    assert len(s512) == 128

    iso_now, epoch_now = current_timestamps()
    assert "T" in iso_now
    assert isinstance(epoch_now, int) and epoch_now > 0
    assert "1970-01-01" in convert_unix_timestamp("0")
    assert "Unix: 0" in convert_unix_timestamp("1970-01-01T00:00:00Z")


def test_open_with_sap_hkcu_opt_in_registration_and_cleanup() -> None:
    """Explorer Open-With registers and cleanly removes .md/.markdown/.txt HKCU keys."""
    backend = InMemoryRegistryBackend()
    assert not is_open_with_registered(backend=backend)

    register_open_with_sap(
        label="Open with SAP Notepad",
        launch_command='"C:\\SAP\\SAP.exe" "%1"',
        backend=backend,
    )
    assert is_open_with_registered(backend=backend)
    assert (
        backend.get_default_value(
            r"Software\Classes\SystemFileAssociations\.md\shell\SAPNotepad\command"
        )
        == '"C:\\SAP\\SAP.exe" "%1"'
    )

    unregister_open_with_sap(backend=backend)
    assert not is_open_with_registered(backend=backend)
    assert backend.values == {}
