"""Unlocked vault session state managing DEK lifetime, quick-unlock reauth, and cache."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from pathlib import Path

from sap.core.crypto import zero_bytearray
from sap.core.exceptions import CryptoError
from sap.core.interfaces import MemoryWiperPort
from sap.core.models import EntryCategory, VaultEntry, VaultMeta, category_slug, normalize_category

DEFAULT_SENSITIVE_REAUTH_SECONDS = 120


class UnlockedSession:
    """Holds the active session's DEK bytearray, custom categories, and decrypted entries."""

    def __init__(
        self,
        *,
        vault_path: Path,
        meta: VaultMeta,
        dek: bytearray,
        entries: dict[str, VaultEntry],
        wiper: MemoryWiperPort | None = None,
        requires_password_reset: bool = False,
        unlocked_via_quick_unlock: bool = False,
        sensitive_reauth_ttl_seconds: int = DEFAULT_SENSITIVE_REAUTH_SECONDS,
        time_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.vault_path = vault_path.resolve()
        self.meta = meta
        self._dek = dek
        self._entries = entries
        self._wiper = wiper
        self.requires_password_reset = requires_password_reset
        self._unlocked_via_quick_unlock = unlocked_via_quick_unlock
        self._sensitive_reauth_ttl_seconds = max(1, sensitive_reauth_ttl_seconds)
        self._time_fn = time_fn
        self._sensitive_verified_at: float | None = None
        self._custom_categories: list[str] = []
        self._categories_version: int = 0
        self._search_index: dict[str, str] = {}
        self._locked = False

        for entry in entries.values():
            self.register_custom_category(entry.category)

    @property
    def vault_id(self) -> str:
        """Return the active vault UUID."""
        return self.meta.vault_id

    @property
    def is_locked(self) -> bool:
        """Return True once the session has been locked and DEK wiped."""
        return self._locked

    @property
    def unlocked_via_quick_unlock(self) -> bool:
        """Return True if this session was opened via Quick Unlock rather than Master Key."""
        return self._unlocked_via_quick_unlock

    @property
    def sensitive_reauth_ttl_seconds(self) -> int:
        """Duration in seconds before Master Password must be re-entered after Quick Unlock."""
        return self._sensitive_reauth_ttl_seconds

    def requires_sensitive_reauth(self) -> bool:
        """Return True when revealing/copying secrets must prompt for Master Password."""
        if self._locked:
            return True
        if not self._unlocked_via_quick_unlock:
            return False
        if self._sensitive_verified_at is None:
            return True
        return (self._time_fn() - self._sensitive_verified_at) >= self._sensitive_reauth_ttl_seconds

    def remaining_sensitive_auth_seconds(self) -> int:
        """Return whole seconds remaining in the current sensitive-action window, or 0."""
        if (
            self._locked
            or not self._unlocked_via_quick_unlock
            or self._sensitive_verified_at is None
        ):
            return 0
        remaining = self._sensitive_reauth_ttl_seconds - (
            self._time_fn() - self._sensitive_verified_at
        )
        if remaining <= 0:
            return 0
        return max(0, math.ceil(remaining))

    def mark_sensitive_reauthenticated(self) -> None:
        """Record successful Master Password verification for the configured grace window."""
        if self._locked:
            raise CryptoError("Vault session is locked")
        self._sensitive_verified_at = self._time_fn()

    def invalidate_sensitive_reauth(self) -> None:
        """Force the next sensitive secret access to prompt for Master Password again."""
        self._sensitive_verified_at = None

    def register_custom_category(self, category: EntryCategory | str) -> EntryCategory | str:
        """Normalize and register a custom category label in session scope."""
        normalized = normalize_category(category)
        if isinstance(normalized, EntryCategory):
            return normalized
        folded = normalized.casefold()
        for existing in self._custom_categories:
            if existing.casefold() == folded:
                return existing
        self._custom_categories.append(normalized)
        self._categories_version += 1
        return normalized

    @property
    def categories_version(self) -> int:
        """Return monotonically increasing version bumped when session custom categories grow."""
        return self._categories_version

    def get_normalized_haystack(
        self,
        entry: VaultEntry,
        normalizer: Callable[[str], str],
    ) -> str:
        """Return cached normalized search haystack for an entry, building it once."""
        if self._locked:
            raise CryptoError("Vault session is locked")
        cached = self._search_index.get(entry.entry_id)
        if cached is not None:
            return cached
        haystack = " ".join(
            [
                entry.title,
                entry.username,
                entry.url,
                category_slug(entry.category),
                " ".join(entry.tags),
            ]
        )
        normalized = normalizer(haystack)
        self._search_index[entry.entry_id] = normalized
        return normalized

    def list_custom_categories(self) -> list[str]:
        """Return deduplicated custom category labels available in this session."""
        return list(self._custom_categories)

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
        self.register_custom_category(entry.category)
        self._entries[entry.entry_id] = entry
        self._search_index.pop(entry.entry_id, None)

    def remove_entry(self, entry_id: str) -> None:
        """Remove an entry from the in-memory session cache and clear its secrets."""
        if self._locked:
            raise CryptoError("Vault session is locked")
        removed = self._entries.pop(entry_id, None)
        if removed is not None:
            removed.password = ""
            removed.notes = ""
            removed.totp_secret = ""
        self._search_index.pop(entry_id, None)

    def lock(self) -> None:
        """Clear decrypted entries, zero the DEK buffer in RAM, and clear reauth state."""
        if self._locked:
            return
        for entry in self._entries.values():
            entry.password = ""
            entry.notes = ""
            entry.totp_secret = ""
        self._entries.clear()
        self._search_index.clear()
        self._custom_categories.clear()
        self._sensitive_verified_at = None
        zero_bytearray(self._dek, wiper=self._wiper)
        self._locked = True
