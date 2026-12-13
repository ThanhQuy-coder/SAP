"""Unlocked vault session state managing DEK lifetime and in-memory entry cache."""

from __future__ import annotations

from pathlib import Path

from sap.core.crypto import zero_bytearray
from sap.core.exceptions import CryptoError
from sap.core.interfaces import MemoryWiperPort
from sap.core.models import VaultEntry, VaultMeta


class UnlockedSession:
    """Holds the active session's DEK bytearray and decrypted vault entries."""

    def __init__(
        self,
        *,
        vault_path: Path,
        meta: VaultMeta,
        dek: bytearray,
        entries: dict[str, VaultEntry],
        wiper: MemoryWiperPort | None = None,
        requires_password_reset: bool = False,
    ) -> None:
        self.vault_path = vault_path.resolve()
        self.meta = meta
        self._dek = dek
        self._entries = entries
        self._wiper = wiper
        self.requires_password_reset = requires_password_reset
        self._locked = False

    @property
    def vault_id(self) -> str:
        """Return the active vault UUID."""
        return self.meta.vault_id

    @property
    def is_locked(self) -> bool:
        """Return True once the session has been locked and DEK wiped."""
        return self._locked

    def require_dek(self) -> bytearray:
        """Return the live DEK bytearray if session is unlocked."""
        if self._locked:
            raise CryptoError("Vault session is locked")
        return self._dek

    def replace_dek(self, new_dek: bytearray) -> None:
        """Replace session DEK during key rotation and wipe the previous DEK buffer."""
        if self._locked:
            zero_bytearray(new_dek, wiper=self._wiper)
            raise CryptoError("Cannot rotate DEK on a locked session")
        old_dek = self._dek
        self._dek = new_dek
        zero_bytearray(old_dek, wiper=self._wiper)

    def get_entry(self, entry_id: str) -> VaultEntry | None:
        """Return a decrypted entry by ID while unlocked."""
        if self._locked:
            raise CryptoError("Vault session is locked")
        return self._entries.get(entry_id)

    def list_entries(self) -> list[VaultEntry]:
        """Return a shallow list of decrypted entries while unlocked."""
        if self._locked:
            raise CryptoError("Vault session is locked")
        return list(self._entries.values())

    def put_entry(self, entry: VaultEntry) -> None:
        """Insert or update a decrypted entry in the session cache."""
        if self._locked:
            raise CryptoError("Vault session is locked")
        self._entries[entry.entry_id] = entry

    def remove_entry(self, entry_id: str) -> None:
        """Remove an entry from the in-memory session cache."""
        if self._locked:
            raise CryptoError("Vault session is locked")
        self._entries.pop(entry_id, None)

    def lock(self) -> None:
        """Clear decrypted entries and zero the DEK buffer in RAM."""
        if self._locked:
            return
        for entry in self._entries.values():
            entry.password = ""
            entry.notes = ""
            entry.totp_secret = ""
        self._entries.clear()
        zero_bytearray(self._dek, wiper=self._wiper)
        self._locked = True
