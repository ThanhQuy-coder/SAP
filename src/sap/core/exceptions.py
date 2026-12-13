"""Security-safe exception hierarchy for SAP.

Exceptions must never carry plaintext secrets, keys, salts, nonces, or entry fields.
"""


class SapError(Exception):
    """Base exception for all domain, storage, and infrastructure errors in SAP."""


class CryptoError(SapError):
    """Raised when a low-level cryptographic primitive or memory operation fails."""


class InvalidCredentialsError(SapError):
    """Raised when a Master Password or Recovery Key fails verification."""


class VaultCorruptedError(SapError):
    """Raised when AEAD authentication fails or vault structure is tampered/corrupted."""


class UnsupportedCipherError(SapError):
    """Raised when an unsupported cipher_id or kdf_id is encountered."""


class VaultAlreadyExistsError(SapError):
    """Raised when creating a vault at a path that already exists."""


class WeakPasswordPolicyError(SapError):
    """Raised when a Master Password violates minimum strength requirements."""


class StorageError(SapError):
    """Raised when SQLite storage, migration, checkpoint, or backup fails."""


class ClipboardError(SapError):
    """Raised when OS clipboard operations fail."""


class ExportError(SapError):
    """Raised when encrypted vault or protected Excel export fails."""
