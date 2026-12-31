"""Port protocol for SQLite Blind Storage vault repositories."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from sap.apps.vault.core.models.vault import (
    CipherAlgorithm,
    EncryptedEntryRecord,
    KeySlot,
    SlotType,
    VaultMeta,
)


class VaultRepository(Protocol):
    """Persistence contract for a single `.vault` encrypted SQLite database."""

    @property
    def db_path(self) -> Path | None:
        """Return the currently opened vault file path, or None if closed."""
        ...

    def create_vault(
        self,
        path: Path,
        meta: VaultMeta,
        slots: Sequence[KeySlot],
    ) -> None:
        """Initialize a new `.vault` database atomically with initial key slots."""
        ...

    def open(self, path: Path) -> None:
        """Open an existing `.vault`, apply security PRAGMAs, and run migrations."""
        ...

    def close(self) -> None:
        """Run WAL checkpoint(TRUNCATE) and close the database connection."""
        ...

    def checkpoint(self) -> None:
        """Flush WAL frames cleanly back into the main `.vault` file."""
        ...

    def load_vault_meta(self) -> VaultMeta:
        """Return metadata from `vault_meta`."""
        ...

    def update_default_cipher(self, cipher_id: CipherAlgorithm, updated_at: str) -> None:
        """Update the vault default AEAD cipher identifier."""
        ...

    def list_key_slots(self) -> list[KeySlot]:
        """Return all key slots defined in the vault."""
        ...

    def get_key_slot(self, slot_type: SlotType) -> KeySlot | None:
        """Return the key slot for a given slot type, or None if absent."""
        ...

    def upsert_key_slot(self, slot: KeySlot) -> None:
        """Insert or replace a wrapped DEK key slot."""
        ...

    def delete_key_slot(self, slot_type: SlotType) -> None:
        """Remove a secondary key slot (never permitted for primary password slot)."""
        ...

    def list_entries(self) -> list[EncryptedEntryRecord]:
        """Return all encrypted entry records stored in `entries`."""
        ...

    def upsert_entry(self, record: EncryptedEntryRecord) -> None:
        """Insert or update an encrypted entry record."""
        ...

    def delete_entry_permanent(self, entry_id: str) -> None:
        """Permanently delete an entry row (overwritten via PRAGMA secure_delete=ON)."""
        ...

    def delete_entries_permanent(self, entry_ids: Sequence[str]) -> None:
        """Permanently delete multiple entry rows in a single atomic transaction."""
        ...

    def replace_all_crypto(
        self,
        default_cipher_id: CipherAlgorithm,
        updated_at: str,
        slots: Sequence[KeySlot],
        entries: Sequence[EncryptedEntryRecord],
        *,
        delete_slot_types: Sequence[SlotType] = (),
    ) -> None:
        """Atomically update default cipher, key slots, optional slot removals, and entries."""
        ...

    def backup_to(self, dest_path: Path) -> None:
        """Write a self-contained encrypted backup using SQLite online backup API."""
        ...

    def snapshot_external_vault(self, source: Path, destination: Path) -> None:
        """Include committed WAL frames without changing the active repository."""
        ...

    def validate_vault_file(self, path: Path) -> bool:
        """Verify SQLite header, schema tables, and presence of a password slot."""
        ...

    def inspect_keyfile_required(self, path: Path) -> bool:
        """Return True when ``path`` is a valid `.vault` that requires Keyfile 2FA."""
        ...
