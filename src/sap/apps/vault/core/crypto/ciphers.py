"""Whitelisted AEAD cipher primitives (AES-256-GCM and ChaCha20-Poly1305)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305

from sap.apps.vault.core.exceptions import CryptoError, UnsupportedCipherError, VaultCorruptedError
from sap.apps.vault.core.models.vault import CipherAlgorithm

KEY_SIZE = 32
NONCE_SIZE = 12
TAG_SIZE = 16
_ZERO_NONCE = b"\x00" * NONCE_SIZE


@dataclass(frozen=True, slots=True)
class AeadCipher:
    """Reusable whitelisted AEAD cipher context bound to a specific cipher_id and key."""

    cipher_id: CipherAlgorithm
    _impl: AESGCM | ChaCha20Poly1305
    _key_mac: bytes


def _compute_key_mac(cipher_id: CipherAlgorithm, key: bytes | bytearray) -> bytes:
    domain = f"sap:v1:aead-ctx:{cipher_id.value}".encode()
    return hmac.new(bytes(key), domain, hashlib.sha256).digest()


def generate_nonce() -> bytes:
    """Generate a fresh 96-bit (12-byte) AEAD nonce via CSPRNG."""
    return secrets.token_bytes(NONCE_SIZE)


def generate_dek() -> bytearray:
    """Generate a fresh 256-bit Data Encryption Key stored in a bytearray."""
    return bytearray(secrets.token_bytes(KEY_SIZE))


def build_aead_cipher(cipher_id: CipherAlgorithm, key: bytes | bytearray) -> AeadCipher:
    """Construct a reusable whitelisted AEAD cipher context for batch operations."""
    if len(key) != KEY_SIZE:
        raise CryptoError("AEAD key must be exactly 32 bytes")
    key_bytes = bytes(key)
    impl: AESGCM | ChaCha20Poly1305
    if cipher_id is CipherAlgorithm.AES_256_GCM:
        impl = AESGCM(key_bytes)
    elif cipher_id is CipherAlgorithm.CHACHA20_POLY1305:
        impl = ChaCha20Poly1305(key_bytes)
    else:
        raise UnsupportedCipherError(f"Unsupported cipher_id: {cipher_id}")
    return AeadCipher(
        cipher_id=cipher_id,
        _impl=impl,
        _key_mac=_compute_key_mac(cipher_id, key_bytes),
    )


_build_aead = build_aead_cipher


def _resolve_aead(
    cipher_id: CipherAlgorithm,
    key: bytes | bytearray,
    aead: AeadCipher | None,
) -> AESGCM | ChaCha20Poly1305:
    if aead is None:
        return build_aead_cipher(cipher_id, key)._impl
    if len(key) != KEY_SIZE:
        raise CryptoError("AEAD key must be exactly 32 bytes")
    if cipher_id not in (CipherAlgorithm.AES_256_GCM, CipherAlgorithm.CHACHA20_POLY1305):
        raise UnsupportedCipherError(f"Unsupported cipher_id: {cipher_id}")
    if not isinstance(aead, AeadCipher) or aead.cipher_id is not cipher_id:
        raise CryptoError("Provided AEAD context does not match cipher_id")
    if not hmac.compare_digest(aead._key_mac, _compute_key_mac(cipher_id, key)):
        raise CryptoError("Provided AEAD context does not match key")
    return aead._impl


def encrypt_aead(
    cipher_id: CipherAlgorithm,
    key: bytes | bytearray,
    plaintext: bytes,
    aad: bytes,
    *,
    nonce: bytes | None = None,
    aead: AeadCipher | None = None,
) -> tuple[bytes, bytes]:
    """Encrypt ``plaintext`` with ``aad`` using a whitelisted AEAD cipher.

    Generates a fresh 12-byte CSPRNG nonce when ``nonce`` is omitted.
    Returns ``(nonce, ciphertext_with_tag)``.
    """
    actual_nonce = generate_nonce() if nonce is None else nonce
    if len(actual_nonce) != NONCE_SIZE:
        raise CryptoError("AEAD nonce must be exactly 12 bytes")
    if actual_nonce == _ZERO_NONCE:
        raise CryptoError("AEAD nonce must not be all zeros")
    cipher = _resolve_aead(cipher_id, key, aead)
    ciphertext = cipher.encrypt(actual_nonce, plaintext, aad)
    return actual_nonce, ciphertext


def decrypt_aead(
    cipher_id: CipherAlgorithm,
    key: bytes | bytearray,
    nonce: bytes,
    ciphertext: bytes,
    aad: bytes,
    *,
    aead: AeadCipher | None = None,
) -> bytes:
    """Decrypt and verify ``ciphertext`` + ``aad`` using a whitelisted AEAD cipher."""
    if len(nonce) != NONCE_SIZE:
        raise VaultCorruptedError("Invalid AEAD nonce length")
    if len(ciphertext) < TAG_SIZE:
        raise VaultCorruptedError("Ciphertext shorter than AEAD tag")
    cipher = _resolve_aead(cipher_id, key, aead)
    try:
        return cipher.decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise VaultCorruptedError("AEAD tag verification failed") from exc
