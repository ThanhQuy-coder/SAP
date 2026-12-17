"""Unit tests for M1 cryptographic primitives, envelope, KDF, recovery, and RAM wipe."""

from __future__ import annotations

from typing import cast

import pytest

from sap.core.crypto import (
    CROCKFORD_ALPHABET,
    DEFAULT_KDF_PARAMS,
    KEY_SIZE,
    NONCE_SIZE,
    RECOVERY_CHAR_LENGTH,
    SecretBuffer,
    build_entry_aad,
    build_keyslot_aad,
    decrypt_aead,
    decrypt_entry,
    derive_kek,
    encode_crockford_base32,
    encrypt_aead,
    encrypt_entry,
    format_recovery_key,
    generate_dek,
    generate_nonce,
    generate_recovery_key,
    generate_salt,
    normalize_recovery_key,
    unwrap_dek,
    wrap_dek,
    zero_bytearray,
)
from sap.core.crypto.ciphers import build_aead_cipher
from sap.core.exceptions import (
    CryptoError,
    InvalidCredentialsError,
    UnsupportedCipherError,
    VaultCorruptedError,
)
from sap.core.interfaces import MemoryWiperPort
from sap.core.models import (
    CipherAlgorithm,
    EntryCategory,
    KdfParams,
    SlotType,
    VaultEntry,
)


class _RecordingWiper(MemoryWiperPort):
    def __init__(self) -> None:
        self.calls = 0

    def wipe(self, buffer: bytearray) -> None:
        self.calls += 1
        buffer[:] = b"\x00" * len(buffer)


@pytest.mark.parametrize(
    "cipher",
    [CipherAlgorithm.AES_256_GCM, CipherAlgorithm.CHACHA20_POLY1305],
)
def test_aead_roundtrip_and_tamper_detection(cipher: CipherAlgorithm) -> None:
    """AEAD ciphers round-trip cleanly and reject tampered ciphertext, nonce, or AAD."""
    key = generate_dek()
    aad = b"sap:v1:test:aad"
    plaintext = b"sensitive-secret-payload"

    nonce, ciphertext = encrypt_aead(cipher, key, plaintext, aad)
    assert len(nonce) == NONCE_SIZE
    assert decrypt_aead(cipher, key, nonce, ciphertext, aad) == plaintext

    # Tamper AAD
    with pytest.raises(VaultCorruptedError):
        decrypt_aead(cipher, key, nonce, ciphertext, b"sap:v1:wrong:aad")

    # Tamper ciphertext
    tampered = bytearray(ciphertext)
    tampered[0] ^= 0xFF
    with pytest.raises(VaultCorruptedError):
        decrypt_aead(cipher, key, nonce, bytes(tampered), aad)

    # Tamper nonce
    bad_nonce = bytearray(nonce)
    bad_nonce[-1] ^= 0x01
    with pytest.raises(VaultCorruptedError):
        decrypt_aead(cipher, key, bytes(bad_nonce), ciphertext, aad)


def test_aead_and_kdf_validation_errors() -> None:
    """Invalid key/nonce/ciphertext/cipher_id/salt inputs raise explicit errors."""
    with pytest.raises(UnsupportedCipherError):
        CipherAlgorithm.from_str("aes-ecb")

    with pytest.raises(CryptoError):
        encrypt_aead(CipherAlgorithm.AES_256_GCM, b"short-key", b"data", b"aad")

    with pytest.raises(CryptoError):
        encrypt_aead(
            CipherAlgorithm.AES_256_GCM,
            b"\x01" * KEY_SIZE,
            b"data",
            b"aad",
            nonce=b"short",
        )

    with pytest.raises(VaultCorruptedError):
        decrypt_aead(
            CipherAlgorithm.AES_256_GCM,
            b"\x01" * KEY_SIZE,
            b"\x02" * 4,
            b"\x03" * 32,
            b"aad",
        )

    with pytest.raises(VaultCorruptedError):
        decrypt_aead(
            CipherAlgorithm.AES_256_GCM,
            b"\x01" * KEY_SIZE,
            b"\x02" * NONCE_SIZE,
            b"too-short",
            b"aad",
        )

    with pytest.raises(CryptoError):
        generate_salt(8)

    with pytest.raises(CryptoError):
        derive_kek("SecretMaster123!", b"short-salt")

    with pytest.raises(InvalidCredentialsError):
        derive_kek("", generate_salt())

    with pytest.raises(VaultCorruptedError):
        KdfParams(memory_cost=1024)

    with pytest.raises(VaultCorruptedError):
        KdfParams(hash_len=16)

    with pytest.raises(VaultCorruptedError):
        KdfParams.from_json("{invalid")

    with pytest.raises(VaultCorruptedError):
        KdfParams.from_json("[]")

    with pytest.raises(VaultCorruptedError):
        KdfParams.from_json('{"memory_cost": 65536}')


def test_reusable_aead_context_validation() -> None:
    """Reusable AEAD contexts are whitelisted, correctly typed, and accept valid keys."""
    key = b"\x01" * KEY_SIZE
    aad = b"sap:v1:test:aad"
    nonce = b"\x02" * NONCE_SIZE

    aes = build_aead_cipher(CipherAlgorithm.AES_256_GCM, key)
    chacha = build_aead_cipher(CipherAlgorithm.CHACHA20_POLY1305, key)
    assert encrypt_aead(CipherAlgorithm.AES_256_GCM, key, b"data", aad, nonce=nonce, aead=aes)[1]
    assert encrypt_aead(
        CipherAlgorithm.CHACHA20_POLY1305, key, b"data", aad, nonce=nonce, aead=chacha
    )[1]

    with pytest.raises(CryptoError):
        build_aead_cipher(CipherAlgorithm.AES_256_GCM, b"short")

    with pytest.raises(UnsupportedCipherError):
        build_aead_cipher(cast(CipherAlgorithm, "unsupported"), key)

    with pytest.raises(CryptoError):
        encrypt_aead(
            CipherAlgorithm.AES_256_GCM,
            b"short",
            b"data",
            aad,
            nonce=nonce,
            aead=aes,
        )

    with pytest.raises(UnsupportedCipherError):
        encrypt_aead(
            cast(CipherAlgorithm, "unsupported"),
            key,
            b"data",
            aad,
            nonce=nonce,
            aead=aes,
        )

    with pytest.raises(CryptoError):
        encrypt_aead(
            CipherAlgorithm.CHACHA20_POLY1305,
            key,
            b"data",
            aad,
            nonce=nonce,
            aead=aes,
        )


def test_argon2id_baseline_and_envelope_wrap_unwrap() -> None:
    """Argon2id derives 256-bit KEKs that wrap and unwrap DEK with AAD binding."""
    assert DEFAULT_KDF_PARAMS.memory_cost == 65536
    assert DEFAULT_KDF_PARAMS.time_cost == 3
    assert DEFAULT_KDF_PARAMS.parallelism == 4
    assert DEFAULT_KDF_PARAMS.hash_len == 32

    salt = generate_salt()
    kek = derive_kek("Correct-Horse-Battery-Staple!", salt, DEFAULT_KDF_PARAMS)
    assert len(kek) == KEY_SIZE

    dek = generate_dek()
    nonce, wrapped = wrap_dek(
        kek,
        dek,
        vault_id="vault-1",
        slot_id="slot-pw",
        slot_type=SlotType.PASSWORD,
        cipher_id=CipherAlgorithm.AES_256_GCM,
    )

    unwrapped = unwrap_dek(
        kek,
        nonce=nonce,
        wrapped_dek=wrapped,
        vault_id="vault-1",
        slot_id="slot-pw",
        slot_type=SlotType.PASSWORD,
        cipher_id=CipherAlgorithm.AES_256_GCM,
    )
    assert unwrapped == dek

    # Wrong slot_id in AAD must reject swap
    with pytest.raises(InvalidCredentialsError):
        unwrap_dek(
            kek,
            nonce=nonce,
            wrapped_dek=wrapped,
            vault_id="vault-1",
            slot_id="slot-other",
            slot_type=SlotType.PASSWORD,
            cipher_id=CipherAlgorithm.AES_256_GCM,
        )

    # Wrong key fails with InvalidCredentialsError
    wrong_kek = derive_kek("Wrong-Master-Password-123!", salt, DEFAULT_KDF_PARAMS)
    with pytest.raises(InvalidCredentialsError):
        unwrap_dek(
            wrong_kek,
            nonce=nonce,
            wrapped_dek=wrapped,
            vault_id="vault-1",
            slot_id="slot-pw",
            slot_type=SlotType.PASSWORD,
            cipher_id=CipherAlgorithm.AES_256_GCM,
        )

    # Corrupt DEK length rejected at wrap_dek and at unwrap_dek
    with pytest.raises(CryptoError):
        wrap_dek(
            kek,
            b"short-dek",
            vault_id="vault-1",
            slot_id="slot-pw",
            slot_type=SlotType.PASSWORD,
            cipher_id=CipherAlgorithm.AES_256_GCM,
        )

    bad_aad = build_keyslot_aad(
        "vault-1", "slot-pw", SlotType.PASSWORD, CipherAlgorithm.AES_256_GCM
    )
    bad_nonce, bad_wrapped = encrypt_aead(
        CipherAlgorithm.AES_256_GCM,
        kek,
        b"short-dek",
        bad_aad,
    )
    with pytest.raises(VaultCorruptedError):
        unwrap_dek(
            kek,
            nonce=bad_nonce,
            wrapped_dek=bad_wrapped,
            vault_id="vault-1",
            slot_id="slot-pw",
            slot_type=SlotType.PASSWORD,
            cipher_id=CipherAlgorithm.AES_256_GCM,
        )


def test_entry_encryption_and_aad_swap_protection() -> None:
    """Encrypted entries bind vault_id, entry_id, record_version, and cipher_id via AAD."""
    dek = generate_dek()
    entry = VaultEntry(
        entry_id="entry-abc",
        title="GitHub",
        category=EntryCategory.WORK,
        tags=["dev", "code"],
        username="dev@example.com",
        password="VeryStrongEntryPassword!123",
        url="https://github.com",
        notes="2FA backup in vault",
        favorite=True,
        record_version=2,
        cipher_id=CipherAlgorithm.CHACHA20_POLY1305,
    )

    rec = encrypt_entry(dek, "vault-A", entry)
    assert rec.cipher_id is CipherAlgorithm.CHACHA20_POLY1305
    assert rec.record_version == 2
    assert len(generate_nonce()) == NONCE_SIZE
    assert build_keyslot_aad("v", "s", SlotType.PASSWORD, CipherAlgorithm.AES_256_GCM).startswith(
        b"sap:v1:keyslot:"
    )
    assert build_entry_aad("v", "e", 1, CipherAlgorithm.AES_256_GCM).startswith(b"sap:v1:entry:")

    decoded = decrypt_entry(dek, "vault-A", rec)
    assert decoded.title == "GitHub"
    assert decoded.password == "VeryStrongEntryPassword!123"
    assert decoded.favorite is True
    assert decoded.tags == ["dev", "code"]

    # Swapping record into another vault_id must fail
    with pytest.raises(VaultCorruptedError):
        decrypt_entry(dek, "vault-B", rec)


def test_recovery_key_generation_and_normalization() -> None:
    """Recovery keys use 32-char Crockford Base32 and normalize O->0, I/L->1."""
    formatted = generate_recovery_key()
    groups = formatted.split("-")
    assert len(groups) == 8
    assert all(len(g) == 4 for g in groups)

    normalized = normalize_recovery_key(formatted)
    assert len(normalized) == RECOVERY_CHAR_LENGTH
    assert all(ch in CROCKFORD_ALPHABET for ch in normalized)
    assert format_recovery_key(normalized) == formatted

    # Test tolerance mapping (lowercase, spaces, hyphens, O->0, I->1, L->1)
    sample_raw = "oill-" + "abcd-" * 6 + "efgh"
    mapped = normalize_recovery_key(sample_raw.lower().replace("-", " "))
    assert mapped.startswith("0111")

    with pytest.raises(InvalidCredentialsError):
        normalize_recovery_key("SHORT-KEY")

    with pytest.raises(InvalidCredentialsError):
        normalize_recovery_key("U" * 32)  # U is excluded from Crockford Base32

    with pytest.raises(InvalidCredentialsError):
        format_recovery_key("BAD")

    assert encode_crockford_base32(b"\xff") == "ZW"
    with pytest.raises(ValueError):
        encode_crockford_base32(b"")


def test_memory_zeroing_and_secret_buffer() -> None:
    """Mutable secret bytearrays and SecretBuffer zero memory reliably."""
    wiper = _RecordingWiper()
    buf = bytearray(b"secret-bytes-123")
    zero_bytearray(buf, wiper=wiper)
    assert wiper.calls == 1
    assert buf == bytearray(len(buf))

    empty = bytearray()
    zero_bytearray(empty, wiper=wiper)
    assert wiper.calls == 1

    raw = bytearray(b"super-secret")
    with SecretBuffer(raw, wiper=wiper) as sec:
        assert sec.data == b"super-secret"
        assert not sec.is_wiped
    assert sec.is_wiped
    assert raw == bytearray(len(raw))
    with pytest.raises(CryptoError):
        _ = sec.data


def test_crypto_audit_uniqueness_bounds_and_recovery_equivalence() -> None:
    """Verify salt/nonce uniqueness, KDF DoS bounds, AAD delimiter checks, and recovery flow."""
    salts = {generate_salt() for _ in range(16)}
    assert len(salts) == 16

    key = generate_dek()
    nonces = {encrypt_aead(CipherAlgorithm.AES_256_GCM, key, b"msg", b"aad")[0] for _ in range(32)}
    assert len(nonces) == 32

    with pytest.raises(CryptoError):
        encrypt_aead(
            CipherAlgorithm.AES_256_GCM,
            key,
            b"msg",
            b"aad",
            nonce=b"\x00" * NONCE_SIZE,
        )

    # KdfParams anti-DoS upper bounds and bool rejection
    for bad_kwargs in (
        {"memory_cost": 2_000_000},
        {"time_cost": 64},
        {"parallelism": 32},
        {"memory_cost": True},
        {"time_cost": False},
    ):
        with pytest.raises(VaultCorruptedError):
            KdfParams(**bad_kwargs)

    with pytest.raises(VaultCorruptedError):
        KdfParams.from_json(
            '{"memory_cost": true, "time_cost": 3, "parallelism": 4, "hash_len": 32}'
        )

    # AAD delimiter and version checks
    with pytest.raises(CryptoError):
        build_keyslot_aad("vault:bad", "slot-1", SlotType.PASSWORD, CipherAlgorithm.AES_256_GCM)
    with pytest.raises(CryptoError):
        build_entry_aad("", "entry-1", 1, CipherAlgorithm.AES_256_GCM)
    with pytest.raises(CryptoError):
        build_entry_aad("vault-1", "entry-1", 0, CipherAlgorithm.AES_256_GCM)

    # AeadCipher validates cipher_id, key length, and key match on reuse
    from sap.core.crypto import build_aead_cipher

    with pytest.raises(UnsupportedCipherError):
        build_aead_cipher("invalid-cipher", key)  # type: ignore[arg-type]

    ctx = build_aead_cipher(CipherAlgorithm.AES_256_GCM, key)
    nonce_ok, ct_ok = encrypt_aead(CipherAlgorithm.AES_256_GCM, key, b"ok", b"aad", aead=ctx)
    plain_ok = decrypt_aead(CipherAlgorithm.AES_256_GCM, key, nonce_ok, ct_ok, b"aad", aead=ctx)
    assert plain_ok == b"ok"

    other_key = generate_dek()
    with pytest.raises(CryptoError):
        encrypt_aead(CipherAlgorithm.AES_256_GCM, other_key, b"x", b"aad", aead=ctx)
    with pytest.raises(CryptoError):
        encrypt_aead(CipherAlgorithm.AES_256_GCM, b"short", b"x", b"aad", aead=ctx)
    with pytest.raises(UnsupportedCipherError):
        encrypt_aead("invalid-cipher", key, b"x", b"aad", aead=ctx)  # type: ignore[arg-type]
    with pytest.raises(CryptoError):
        encrypt_aead(CipherAlgorithm.CHACHA20_POLY1305, key, b"x", b"aad", aead=ctx)
    with pytest.raises(CryptoError):
        derive_kek("SecretMaster123!", generate_salt(), params="bad")  # type: ignore[arg-type]

    # Recovery Key 32-char flow uses equivalent Argon2id + AEAD + AAD slot wrapping
    dek = generate_dek()
    rec_key = generate_recovery_key()
    rec_norm = normalize_recovery_key(rec_key)
    rec_salt = generate_salt()
    rec_kek = derive_kek(rec_norm, rec_salt, DEFAULT_KDF_PARAMS)
    rec_nonce, rec_wrapped = wrap_dek(
        rec_kek,
        dek,
        vault_id="vault-rec",
        slot_id="slot-rec",
        slot_type=SlotType.RECOVERY,
        cipher_id=CipherAlgorithm.CHACHA20_POLY1305,
    )
    unwrapped = unwrap_dek(
        rec_kek,
        nonce=rec_nonce,
        wrapped_dek=rec_wrapped,
        vault_id="vault-rec",
        slot_id="slot-rec",
        slot_type=SlotType.RECOVERY,
        cipher_id=CipherAlgorithm.CHACHA20_POLY1305,
    )
    assert unwrapped == dek
