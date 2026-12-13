"""Entry CRUD, soft-delete trash management, and Vietnamese-aware in-memory search."""

from __future__ import annotations

import unicodedata
import uuid
from collections.abc import Sequence

from sap.application.session_state import UnlockedSession
from sap.core.crypto import encrypt_entry
from sap.core.exceptions import StorageError
from sap.core.interfaces import VaultRepository
from sap.core.models import (
    EntryCategory,
    EntrySummary,
    VaultEntry,
    category_slug,
    normalize_category,
    utc_now_iso,
)


def normalize_search_text(text: str) -> str:
    """Normalize text for case- and Vietnamese-diacritic-insensitive search."""
    replaced = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFKD", replaced)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.casefold().strip()


class EntryService:
    """Coordinates encrypted entry lifecycle and fast in-memory search."""

    def __init__(self, repository: VaultRepository) -> None:
        self._repo = repository

    def create_entry(
        self,
        session: UnlockedSession,
        *,
        title: str,
        category: EntryCategory | str = EntryCategory.WEB,
        tags: Sequence[str] = (),
        username: str = "",
        password: str = "",
        url: str = "",
        notes: str = "",
        favorite: bool = False,
        totp_secret: str = "",
    ) -> VaultEntry:
        """Create and persist a new encrypted entry using the vault's default cipher."""
        dek = session.require_dek()
        now = utc_now_iso()
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Entry title cannot be empty")
        resolved_category = session.register_custom_category(category)
        entry = VaultEntry(
            entry_id=str(uuid.uuid4()),
            title=clean_title,
            category=resolved_category,
            tags=[t.strip() for t in tags if t.strip()],
            username=username,
            password=password,
            url=url,
            notes=notes,
            favorite=favorite,
            created_at=now,
            updated_at=now,
            password_updated_at=now,
            deleted_at=None,
            record_version=1,
            cipher_id=session.meta.default_cipher_id,
            totp_secret=totp_secret.strip(),
        )
        record = encrypt_entry(dek, session.vault_id, entry)
        self._repo.upsert_entry(record)
        session.put_entry(entry)
        return entry

    def update_entry(
        self,
        session: UnlockedSession,
        entry_id: str,
        *,
        title: str,
        category: EntryCategory | str,
        tags: Sequence[str],
        username: str,
        password: str,
        url: str,
        notes: str,
        favorite: bool,
        totp_secret: str | None = None,
    ) -> VaultEntry:
        """Update an entry, bumping record_version and applying default cipher lazily."""
        dek = session.require_dek()
        existing = session.get_entry(entry_id)
        if existing is None:
            raise StorageError(f"Entry {entry_id} not found")
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Entry title cannot be empty")

        now = utc_now_iso()
        pw_updated_at = now if password != existing.password else existing.password_updated_at
        resolved_category = session.register_custom_category(category)
        updated = VaultEntry(
            entry_id=existing.entry_id,
            title=clean_title,
            category=resolved_category,
            tags=[t.strip() for t in tags if t.strip()],
            username=username,
            password=password,
            url=url,
            notes=notes,
            favorite=favorite,
            created_at=existing.created_at,
            updated_at=now,
            password_updated_at=pw_updated_at,
            deleted_at=existing.deleted_at,
            record_version=existing.record_version + 1,
            cipher_id=session.meta.default_cipher_id,
            schema_version=existing.schema_version,
            totp_secret=(existing.totp_secret if totp_secret is None else totp_secret.strip()),
        )
        record = encrypt_entry(dek, session.vault_id, updated)
        self._repo.upsert_entry(record)
        session.put_entry(updated)
        return updated

    def soft_delete_entry(self, session: UnlockedSession, entry_id: str) -> VaultEntry:
        """Move an entry into Trash by setting `deleted_at` inside encrypted_blob."""
        dek = session.require_dek()
        existing = session.get_entry(entry_id)
        if existing is None:
            raise StorageError(f"Entry {entry_id} not found")
        now = utc_now_iso()
        trashed = VaultEntry(
            entry_id=existing.entry_id,
            title=existing.title,
            category=existing.category,
            tags=list(existing.tags),
            username=existing.username,
            password=existing.password,
            url=existing.url,
            notes=existing.notes,
            favorite=existing.favorite,
            created_at=existing.created_at,
            updated_at=now,
            password_updated_at=existing.password_updated_at,
            deleted_at=now,
            record_version=existing.record_version + 1,
            cipher_id=session.meta.default_cipher_id,
            schema_version=existing.schema_version,
            totp_secret=existing.totp_secret,
        )
        self._repo.upsert_entry(encrypt_entry(dek, session.vault_id, trashed))
        session.put_entry(trashed)
        return trashed

    def restore_entry(self, session: UnlockedSession, entry_id: str) -> VaultEntry:
        """Restore a soft-deleted entry from Trash."""
        dek = session.require_dek()
        existing = session.get_entry(entry_id)
        if existing is None:
            raise StorageError(f"Entry {entry_id} not found")
        now = utc_now_iso()
        restored = VaultEntry(
            entry_id=existing.entry_id,
            title=existing.title,
            category=existing.category,
            tags=list(existing.tags),
            username=existing.username,
            password=existing.password,
            url=existing.url,
            notes=existing.notes,
            favorite=existing.favorite,
            created_at=existing.created_at,
            updated_at=now,
            password_updated_at=existing.password_updated_at,
            deleted_at=None,
            record_version=existing.record_version + 1,
            cipher_id=session.meta.default_cipher_id,
            schema_version=existing.schema_version,
            totp_secret=existing.totp_secret,
        )
        self._repo.upsert_entry(encrypt_entry(dek, session.vault_id, restored))
        session.put_entry(restored)
        return restored

    def delete_entry_permanently(self, session: UnlockedSession, entry_id: str) -> None:
        """Permanently delete an entry row from SQLite (secure_delete=ON) and RAM."""
        session.require_dek()
        if session.get_entry(entry_id) is None:
            raise StorageError(f"Entry {entry_id} not found")
        self._repo.delete_entry_permanent(entry_id)
        self._repo.checkpoint()
        session.remove_entry(entry_id)

    def empty_trash(self, session: UnlockedSession) -> int:
        """Permanently delete all entries currently in Trash."""
        session.require_dek()
        trash_ids = [
            entry.entry_id for entry in session.list_entries() if entry.deleted_at is not None
        ]
        for entry_id in trash_ids:
            self._repo.delete_entry_permanent(entry_id)
            session.remove_entry(entry_id)
        if trash_ids:
            self._repo.checkpoint()
        return len(trash_ids)

    def get_entry(self, session: UnlockedSession, entry_id: str) -> VaultEntry:
        """Return full decrypted entry details."""
        entry = session.get_entry(entry_id)
        if entry is None:
            raise StorageError(f"Entry {entry_id} not found")
        return entry

    def list_categories(self, session: UnlockedSession) -> list[EntryCategory | str]:
        """Return built-in categories followed by sorted deduplicated custom categories."""
        session.require_dek()
        custom_by_fold: dict[str, str] = {}
        for custom in session.list_custom_categories():
            custom_by_fold.setdefault(custom.casefold(), custom)
        for entry in session.list_entries():
            cat = normalize_category(entry.category)
            if not isinstance(cat, EntryCategory):
                custom_by_fold.setdefault(cat.casefold(), cat)
        sorted_custom = sorted(custom_by_fold.values(), key=str.casefold)
        return [*EntryCategory, *sorted_custom]

    def search_entries(
        self,
        session: UnlockedSession,
        query: str = "",
        *,
        category: EntryCategory | str | None = None,
        favorites_only: bool = False,
        only_trash: bool = False,
    ) -> list[EntrySummary]:
        """Search and filter unlocked entries in memory without exposing secrets in results."""
        norm_query = normalize_search_text(query)
        target_category = None if category is None else normalize_category(category)
        results: list[EntrySummary] = []

        for entry in session.list_entries():
            is_trashed = entry.deleted_at is not None
            if only_trash and not is_trashed:
                continue
            if not only_trash and is_trashed:
                continue
            if target_category is not None:
                entry_cat = normalize_category(entry.category)
                if category_slug(entry_cat).casefold() != category_slug(target_category).casefold():
                    continue
            if favorites_only and not entry.favorite:
                continue

            if norm_query:
                haystack = " ".join(
                    [
                        entry.title,
                        entry.username,
                        entry.url,
                        category_slug(entry.category),
                        " ".join(entry.tags),
                    ]
                )
                if norm_query not in normalize_search_text(haystack):
                    continue

            results.append(entry.to_summary())

        results.sort(key=lambda item: (not item.favorite, item.title.casefold()))
        return results
