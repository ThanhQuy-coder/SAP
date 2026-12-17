"""Domain models for SAP vault metadata, key slots, and cryptographic headers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum

from sap.core.exceptions import UnsupportedCipherError, VaultCorruptedError

MIN_KDF_MEMORY_COST = 8192
MAX_KDF_MEMORY_COST = 1_048_576
MIN_KDF_TIME_COST = 1
MAX_KDF_TIME_COST = 32
MIN_KDF_PARALLELISM = 1
MAX_KDF_PARALLELISM = 16


class CipherAlgorithm(StrEnum):
    """Whitelisted AEAD algorithms supported by SAP."""

    AES_256_GCM = "aes-256-gcm"
    CHACHA20_POLY1305 = "chacha20-poly1305"

    @classmethod
    def from_str(cls, value: str) -> CipherAlgorithm:
        """Parse a cipher identifier or raise UnsupportedCipherError."""
        try:
            return cls(value)
        except ValueError as exc:
            raise UnsupportedCipherError(f"Unsupported cipher_id: {value}") from exc


class SlotType(StrEnum):
    """Key slot types capable of unwrapping the vault DEK."""

    PASSWORD = "password"  # noqa: S105
    RECOVERY = "recovery"
    KEYFILE = "keyfile"
    QUICK_UNLOCK = "quick_unlock"


@dataclass(frozen=True, slots=True)
class KdfParams:
    """Argon2id key derivation parameters stored per key slot."""

    memory_cost: int = 65536
    time_cost: int = 3
    parallelism: int = 4
    hash_len: int = 32

    def __post_init__(self) -> None:
        if any(
            isinstance(val, bool)
            for val in (self.memory_cost, self.time_cost, self.parallelism, self.hash_len)
        ):
            raise VaultCorruptedError("Invalid KDF cost parameters")
        if not (MIN_KDF_MEMORY_COST <= self.memory_cost <= MAX_KDF_MEMORY_COST):
            raise VaultCorruptedError("Invalid KDF cost parameters")
        if not (MIN_KDF_TIME_COST <= self.time_cost <= MAX_KDF_TIME_COST):
            raise VaultCorruptedError("Invalid KDF cost parameters")
        if not (MIN_KDF_PARALLELISM <= self.parallelism <= MAX_KDF_PARALLELISM):
            raise VaultCorruptedError("Invalid KDF cost parameters")
        if self.hash_len != 32:
            raise VaultCorruptedError("KDF hash_len must be 32 bytes")

    def to_json(self) -> str:
        """Serialize parameters to canonical JSON for SQLite storage."""
        return json.dumps(
            {
                "memory_cost": self.memory_cost,
                "time_cost": self.time_cost,
                "parallelism": self.parallelism,
                "hash_len": self.hash_len,
            },
            separators=(",", ":"),
            sort_keys=True,
        )

    @classmethod
    def from_json(cls, raw: str) -> KdfParams:
        """Deserialize parameters from JSON stored in key_slots."""
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise VaultCorruptedError("Malformed KDF parameter JSON") from exc
        if not isinstance(data, dict):
            raise VaultCorruptedError("KDF parameter payload must be a JSON object")
        try:
            raw_mem = data["memory_cost"]
            raw_time = data["time_cost"]
            raw_par = data["parallelism"]
            raw_hash = data["hash_len"]
            if any(isinstance(val, bool) for val in (raw_mem, raw_time, raw_par, raw_hash)):
                raise VaultCorruptedError("Missing or invalid KDF parameter fields")
            return cls(
                memory_cost=int(raw_mem),
                time_cost=int(raw_time),
                parallelism=int(raw_par),
                hash_len=int(raw_hash),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise VaultCorruptedError("Missing or invalid KDF parameter fields") from exc


@dataclass(frozen=True, slots=True)
class VaultMeta:
    """Top-level vault metadata stored in SQLite vault_meta."""

    format_version: int
    vault_id: str
    default_cipher_id: CipherAlgorithm
    created_at: str
    updated_at: str


@dataclass(frozen=True, slots=True)
class KeySlot:
    """Wrapped DEK slot bound to a KDF and AEAD header."""

    slot_id: str
    slot_type: SlotType
    kdf_id: str
    kdf_params: KdfParams
    salt: bytes
    cipher_id: CipherAlgorithm
    nonce: bytes
    wrapped_dek: bytes
    created_at: str
    updated_at: str


@dataclass(frozen=True, slots=True)
class EncryptedEntryRecord:
    """Blind Storage representation of one encrypted vault entry row."""

    entry_id: str
    record_version: int
    cipher_id: CipherAlgorithm
    nonce: bytes
    encrypted_blob: bytes
