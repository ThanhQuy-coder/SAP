"""Argon2id key derivation wrapper conforming to SAP SPEC baseline."""

from __future__ import annotations

import secrets

from sap.apps.vault.core.crypto.memory import zero_bytearray
from sap.apps.vault.core.exceptions import CryptoError, InvalidCredentialsError
from sap.apps.vault.core.interfaces.memory import MemoryWiperPort
from sap.apps.vault.core.models.vault import KdfParams

# Argon2id CFFI binding is imported lazily inside derive_kek() to avoid startup overhead.

SALT_LEN = 16
DEFAULT_KDF_PARAMS = KdfParams(
    memory_cost=65536,
    time_cost=3,
    parallelism=4,
    hash_len=32,
)


def generate_salt(length: int = SALT_LEN) -> bytes:
    """Generate a cryptographically random KDF salt using CSPRNG."""
    if length < SALT_LEN:
        raise CryptoError("KDF salt length must be at least 16 bytes")
    return secrets.token_bytes(length)


def derive_kek(
    secret: str | bytes | bytearray,
    salt: bytes,
    params: KdfParams = DEFAULT_KDF_PARAMS,
    *,
    wiper: MemoryWiperPort | None = None,
) -> bytearray:
    """Derive a 256-bit KEK using Argon2id and return it in a mutable bytearray."""
    if not isinstance(params, KdfParams):
        raise CryptoError("params must be a valid KdfParams instance")
    if len(salt) < SALT_LEN:
        raise CryptoError("KDF salt must be at least 16 bytes")

    secret_buf = bytearray(secret.encode("utf-8")) if isinstance(secret, str) else bytearray(secret)
    if len(secret_buf) == 0:
        raise InvalidCredentialsError("Empty secret cannot derive a key")

    from argon2.low_level import Type, hash_secret_raw

    try:
        derived = hash_secret_raw(
            secret=bytes(secret_buf),
            salt=salt,
            time_cost=params.time_cost,
            memory_cost=params.memory_cost,
            parallelism=params.parallelism,
            hash_len=params.hash_len,
            type=Type.ID,
        )
        return bytearray(derived)
    finally:
        zero_bytearray(secret_buf, wiper=wiper)
