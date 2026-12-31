"""Cryptographic core exports."""

from sap.apps.vault.core.crypto.ciphers import (
    KEY_SIZE,
    NONCE_SIZE,
    TAG_SIZE,
    AeadCipher,
    build_aead_cipher,
    decrypt_aead,
    encrypt_aead,
    generate_dek,
    generate_nonce,
)
from sap.apps.vault.core.crypto.envelope import (
    build_entry_aad,
    build_keyslot_aad,
    decrypt_entry,
    encrypt_entry,
    unwrap_dek,
    wrap_dek,
)
from sap.apps.vault.core.crypto.kdf import DEFAULT_KDF_PARAMS, SALT_LEN, derive_kek, generate_salt
from sap.apps.vault.core.crypto.keyfile import (
    KEYFILE_SIZE,
    MAX_KEYFILE_BYTES,
    combine_password_and_keyfile,
    generate_keyfile_bytes,
)
from sap.apps.vault.core.crypto.memory import SecretBuffer, zero_bytearray
from sap.apps.vault.core.crypto.recovery import (
    CROCKFORD_ALPHABET,
    RECOVERY_CHAR_LENGTH,
    RECOVERY_ENTROPY_BYTES,
    encode_crockford_base32,
    format_recovery_key,
    generate_recovery_key,
    normalize_recovery_key,
)

__all__ = [
    "CROCKFORD_ALPHABET",
    "DEFAULT_KDF_PARAMS",
    "KEYFILE_SIZE",
    "KEY_SIZE",
    "MAX_KEYFILE_BYTES",
    "NONCE_SIZE",
    "RECOVERY_CHAR_LENGTH",
    "RECOVERY_ENTROPY_BYTES",
    "SALT_LEN",
    "TAG_SIZE",
    "AeadCipher",
    "SecretBuffer",
    "build_aead_cipher",
    "build_entry_aad",
    "build_keyslot_aad",
    "combine_password_and_keyfile",
    "decrypt_aead",
    "decrypt_entry",
    "derive_kek",
    "encode_crockford_base32",
    "encrypt_aead",
    "encrypt_entry",
    "format_recovery_key",
    "generate_dek",
    "generate_keyfile_bytes",
    "generate_nonce",
    "generate_recovery_key",
    "generate_salt",
    "normalize_recovery_key",
    "unwrap_dek",
    "wrap_dek",
    "zero_bytearray",
]
