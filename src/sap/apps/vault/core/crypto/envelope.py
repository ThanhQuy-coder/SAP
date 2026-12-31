"""Envelope encryption (DEK/KEK wrapping) and canonical AAD construction."""

from __future__ import annotations

from sap.apps.vault.core.crypto.ciphers import KEY_SIZE, AeadCipher, decrypt_aead, encrypt_aead
from sap.apps.vault.core.exceptions import CryptoError, InvalidCredentialsError, VaultCorruptedError
from sap.apps.vault.core.models.entry import VaultEntry
from sap.apps.vault.core.models.vault import CipherAlgorithm, EncryptedEntryRecord, SlotType


def _validate_aad_component(name: str, value: str) -> None:
    if not value or ":" in value or any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise CryptoError(f"Invalid AAD component: {name}")


def build_keyslot_aad(
    vault_id: str,
    slot_id: str,
    slot_type: SlotType,
    cipher_id: CipherAlgorithm,
) -> bytes:
    """Build canonical UTF-8 AAD binding a wrapped DEK to its vault and slot."""
    _validate_aad_component("vault_id", vault_id)
    _validate_aad_component("slot_id", slot_id)
    return f"sap:v1:keyslot:{vault_id}:{slot_id}:{slot_type.value}:{cipher_id.value}".encode()


def build_entry_aad(
    vault_id: str,
    entry_id: str,
    record_version: int,
    cipher_id: CipherAlgorithm,
) -> bytes:
    """Build canonical UTF-8 AAD binding an encrypted entry blob to its identity/version."""
    _validate_aad_component("vault_id", vault_id)
    _validate_aad_component("entry_id", entry_id)
    if isinstance(record_version, bool) or record_version < 1:
        raise CryptoError("record_version must be >= 1")
    return f"sap:v1:entry:{vault_id}:{entry_id}:{record_version}:{cipher_id.value}".encode()


def wrap_dek(
    kek: bytes | bytearray,
    dek: bytes | bytearray,
    *,
    vault_id: str,
    slot_id: str,
    slot_type: SlotType,
    cipher_id: CipherAlgorithm,
) -> tuple[bytes, bytes]:
    """Wrap the 256-bit DEK with a KEK and return ``(nonce, wrapped_dek)``."""
    if len(dek) != KEY_SIZE:
        raise CryptoError("DEK must be exactly 32 bytes")
    aad = build_keyslot_aad(vault_id, slot_id, slot_type, cipher_id)
    return encrypt_aead(cipher_id, kek, bytes(dek), aad)


def unwrap_dek(
    kek: bytes | bytearray,
    *,
    nonce: bytes,
    wrapped_dek: bytes,
    vault_id: str,
    slot_id: str,
    slot_type: SlotType,
    cipher_id: CipherAlgorithm,
) -> bytearray:
    """Unwrap a DEK from a key slot, returning a mutable 32-byte bytearray."""
    aad = build_keyslot_aad(vault_id, slot_id, slot_type, cipher_id)
    try:
        raw_dek = decrypt_aead(cipher_id, kek, nonce, wrapped_dek, aad)
    except VaultCorruptedError as exc:
        raise InvalidCredentialsError(
            "Invalid credentials or key slot verification failed"
        ) from exc
    if len(raw_dek) != KEY_SIZE:
        raise VaultCorruptedError("Unwrapped DEK length mismatch")
    return bytearray(raw_dek)


def encrypt_entry(
    dek: bytes | bytearray,
    vault_id: str,
    entry: VaultEntry,
    *,
    cipher_id: CipherAlgorithm | None = None,
    aead: AeadCipher | None = None,
) -> EncryptedEntryRecord:
    """Serialize and encrypt a ``VaultEntry`` into an ``EncryptedEntryRecord``."""
    target_cipher = entry.cipher_id if cipher_id is None else cipher_id
    aad = build_entry_aad(vault_id, entry.entry_id, entry.record_version, target_cipher)
    payload = entry.to_payload_bytes()
    nonce, blob = encrypt_aead(target_cipher, dek, payload, aad, aead=aead)
    return EncryptedEntryRecord(
        entry_id=entry.entry_id,
        record_version=entry.record_version,
        cipher_id=target_cipher,
        nonce=nonce,
        encrypted_blob=blob,
    )


def decrypt_entry(
    dek: bytes | bytearray,
    vault_id: str,
    record: EncryptedEntryRecord,
    *,
    aead: AeadCipher | None = None,
) -> VaultEntry:
    """Decrypt and verify an ``EncryptedEntryRecord`` into a ``VaultEntry``."""
    aad = build_entry_aad(vault_id, record.entry_id, record.record_version, record.cipher_id)
    plaintext = decrypt_aead(
        record.cipher_id,
        dek,
        record.nonce,
        record.encrypted_blob,
        aad,
        aead=aead,
    )
    return VaultEntry.from_payload_bytes(
        record.entry_id,
        plaintext,
        record_version=record.record_version,
        cipher_id=record.cipher_id,
    )
