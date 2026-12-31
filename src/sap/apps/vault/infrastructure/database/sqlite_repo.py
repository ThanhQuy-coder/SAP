"""SQLite Blind Storage repository implementation for SAP `.vault` files."""

from __future__ import annotations

import os
import sqlite3
import threading
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from sap.apps.vault.core.exceptions import (
    StorageError,
    UnsupportedCipherError,
    VaultAlreadyExistsError,
    VaultCorruptedError,
)
from sap.apps.vault.core.models.vault import (
    CipherAlgorithm,
    EncryptedEntryRecord,
    KdfParams,
    KeySlot,
    SlotType,
    VaultMeta,
)
from sap.apps.vault.infrastructure.database.migrations import (
    apply_migrations,
    backup_connection_atomic,
    configure_connection_pragmas,
)

_SQLITE_HEADER = b"SQLite format 3\x00"
_LEGACY_IGNORED_SLOT_TYPES = frozenset({"quick_unlock"})

_UPSERT_SLOT_SQL = """
INSERT INTO key_slots (
    slot_id, slot_type, kdf_id, kdf_params, salt,
    cipher_id, nonce, wrapped_dek, created_at, updated_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(slot_id) DO UPDATE SET
    slot_type = excluded.slot_type,
    kdf_id = excluded.kdf_id,
    kdf_params = excluded.kdf_params,
    salt = excluded.salt,
    cipher_id = excluded.cipher_id,
    nonce = excluded.nonce,
    wrapped_dek = excluded.wrapped_dek,
    updated_at = excluded.updated_at
"""

_UPSERT_ENTRY_SQL = """
INSERT INTO entries (
    entry_id, record_version, cipher_id, nonce, encrypted_blob
) VALUES (?, ?, ?, ?, ?)
ON CONFLICT(entry_id) DO UPDATE SET
    record_version = excluded.record_version,
    cipher_id = excluded.cipher_id,
    nonce = excluded.nonce,
    encrypted_blob = excluded.encrypted_blob
"""


class SqliteVaultRepository:
    """Thread-safe SQLite Blind Storage repository implementing ``VaultRepository``."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self._db_path: Path | None = None

    @property
    def db_path(self) -> Path | None:
        """Return the opened `.vault` path, or None if closed."""
        with self._lock:
            return self._db_path

    def _require_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise StorageError("Vault repository is not open")
        return self._conn

    @contextmanager
    def _sqlite_guard(self, operation: str) -> Iterator[None]:
        try:
            yield
        except sqlite3.Error as exc:
            raise StorageError(f"{operation}: {exc}") from exc

    @contextmanager
    def _write_tx(
        self,
        operation: str,
        conn: sqlite3.Connection | None = None,
    ) -> Iterator[sqlite3.Connection]:
        target = self._require_conn() if conn is None else conn
        with self._sqlite_guard(operation):
            target.execute("BEGIN IMMEDIATE;")
            try:
                yield target
                target.execute("COMMIT;")
            except Exception:
                if target.in_transaction:
                    target.execute("ROLLBACK;")
                raise

    @staticmethod
    def _exec_upsert_slot(conn: sqlite3.Connection, slot: KeySlot) -> None:
        conn.execute(
            _UPSERT_SLOT_SQL,
            (
                slot.slot_id,
                slot.slot_type.value,
                slot.kdf_id,
                slot.kdf_params.to_json(),
                slot.salt,
                slot.cipher_id.value,
                slot.nonce,
                slot.wrapped_dek,
                slot.created_at,
                slot.updated_at,
            ),
        )

    @staticmethod
    def _exec_upsert_entry(conn: sqlite3.Connection, record: EncryptedEntryRecord) -> None:
        conn.execute(
            _UPSERT_ENTRY_SQL,
            (
                record.entry_id,
                record.record_version,
                record.cipher_id.value,
                record.nonce,
                record.encrypted_blob,
            ),
        )

    def create_vault(
        self,
        path: Path,
        meta: VaultMeta,
        slots: Sequence[KeySlot],
    ) -> None:
        """Atomically create a new `.vault` database with metadata and initial key slots."""
        resolved = path.resolve()
        with self._lock:
            if resolved.exists():
                raise VaultAlreadyExistsError("Vault file already exists at target path")
            resolved.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = resolved.parent / f".{resolved.name}.{uuid.uuid4().hex}.tmp"
            conn: sqlite3.Connection | None = None
            try:
                with self._sqlite_guard("Failed to create vault database"):
                    conn = sqlite3.connect(
                        str(tmp_path),
                        isolation_level=None,
                        check_same_thread=False,
                    )
                    configure_connection_pragmas(conn)
                    apply_migrations(conn, tmp_path)

                    with self._write_tx("Failed to initialize vault records", conn=conn):
                        conn.execute(
                            """
                            INSERT INTO vault_meta (
                                id, format_version, vault_id,
                                default_cipher_id, created_at, updated_at
                            ) VALUES (1, ?, ?, ?, ?, ?)
                            """,
                            (
                                meta.format_version,
                                meta.vault_id,
                                meta.default_cipher_id.value,
                                meta.created_at,
                                meta.updated_at,
                            ),
                        )
                        for slot in slots:
                            self._exec_upsert_slot(conn, slot)

                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                    conn.close()
                    conn = None
                    os.replace(tmp_path, resolved)
            finally:
                if conn is not None:
                    conn.close()
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)

            self.open(resolved)

    def open(self, path: Path) -> None:
        """Open an existing `.vault`, apply PRAGMAs, and run migrations if needed."""
        resolved = path.resolve()
        with self._lock:
            self.close()
            if not resolved.is_file():
                raise StorageError("Vault file does not exist")
            with self._sqlite_guard("Failed to open vault database"):
                conn = sqlite3.connect(
                    str(resolved),
                    isolation_level=None,
                    check_same_thread=False,
                )
                configure_connection_pragmas(conn)
                apply_migrations(conn, resolved)
                self._conn = conn
                self._db_path = resolved

    def close(self) -> None:
        """Run WAL checkpoint(TRUNCATE) and close the SQLite connection."""
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                except sqlite3.Error:  # pragma: no cover
                    pass
                finally:
                    self._conn.close()
                    self._conn = None
                    self._db_path = None

    def checkpoint(self) -> None:
        """Flush WAL frames cleanly back into the main `.vault` file."""
        with self._lock, self._sqlite_guard("WAL checkpoint failed"):
            self._require_conn().execute("PRAGMA wal_checkpoint(TRUNCATE);")

    def load_vault_meta(self) -> VaultMeta:
        """Load the singleton row from `vault_meta`."""
        with self._lock:
            conn = self._require_conn()
            try:
                row = conn.execute(
                    """
                    SELECT format_version, vault_id, default_cipher_id, created_at, updated_at
                    FROM vault_meta WHERE id = 1
                    """
                ).fetchone()
            except sqlite3.Error as exc:
                raise VaultCorruptedError(f"Failed to read vault_meta: {exc}") from exc
            if row is None:
                raise VaultCorruptedError("vault_meta row missing")
            cipher = CipherAlgorithm.from_str(str(row[2]))
            return VaultMeta(
                format_version=int(row[0]),
                vault_id=str(row[1]),
                default_cipher_id=cipher,
                created_at=str(row[3]),
                updated_at=str(row[4]),
            )

    def update_default_cipher(self, cipher_id: CipherAlgorithm, updated_at: str) -> None:
        """Update `default_cipher_id` in `vault_meta`."""
        with self._lock, self._write_tx("Failed to update default cipher") as conn:
            conn.execute(
                "UPDATE vault_meta SET default_cipher_id = ?, updated_at = ? WHERE id = 1",
                (cipher_id.value, updated_at),
            )

    def _row_to_slot(self, row: tuple[object, ...]) -> KeySlot:
        try:
            slot_type = SlotType(str(row[1]))
            kdf_id = str(row[2])
            if kdf_id != "argon2id":
                raise UnsupportedCipherError(f"Unsupported kdf_id: {kdf_id}")
            kdf_params = KdfParams.from_json(str(row[3]))
            cipher_id = CipherAlgorithm.from_str(str(row[5]))
            return KeySlot(
                slot_id=str(row[0]),
                slot_type=slot_type,
                kdf_id=kdf_id,
                kdf_params=kdf_params,
                salt=bytes(row[4]) if isinstance(row[4], (bytes, bytearray, memoryview)) else b"",
                cipher_id=cipher_id,
                nonce=bytes(row[6]) if isinstance(row[6], (bytes, bytearray, memoryview)) else b"",
                wrapped_dek=(
                    bytes(row[7]) if isinstance(row[7], (bytes, bytearray, memoryview)) else b""
                ),
                created_at=str(row[8]),
                updated_at=str(row[9]),
            )
        except (ValueError, TypeError) as exc:
            raise VaultCorruptedError(f"Malformed key slot row: {exc}") from exc

    def list_key_slots(self) -> list[KeySlot]:
        """Return all key slots in the vault."""
        with self._lock, self._sqlite_guard("Failed to list key slots"):
            rows = (
                self._require_conn()
                .execute(
                    """
                    SELECT slot_id, slot_type, kdf_id, kdf_params, salt,
                           cipher_id, nonce, wrapped_dek, created_at, updated_at
                    FROM key_slots
                    ORDER BY slot_type, created_at
                    """
                )
                .fetchall()
            )
            return [
                self._row_to_slot(row)
                for row in rows
                if str(row[1]) not in _LEGACY_IGNORED_SLOT_TYPES
            ]

    def get_key_slot(self, slot_type: SlotType) -> KeySlot | None:
        """Return the key slot matching ``slot_type`` or None if not present."""
        with self._lock, self._sqlite_guard("Failed to load key slot"):
            row = (
                self._require_conn()
                .execute(
                    """
                    SELECT slot_id, slot_type, kdf_id, kdf_params, salt,
                           cipher_id, nonce, wrapped_dek, created_at, updated_at
                    FROM key_slots
                    WHERE slot_type = ?
                    LIMIT 1
                    """,
                    (slot_type.value,),
                )
                .fetchone()
            )
            return self._row_to_slot(row) if row is not None else None

    def upsert_key_slot(self, slot: KeySlot) -> None:
        """Insert or replace a wrapped DEK key slot."""
        with self._lock, self._write_tx("Failed to upsert key slot") as conn:
            self._exec_upsert_slot(conn, slot)

    def delete_key_slot(self, slot_type: SlotType) -> None:
        """Delete a secondary key slot; primary password slot cannot be deleted."""
        if slot_type is SlotType.PASSWORD:
            raise StorageError("Cannot delete the primary password key slot")
        with self._lock, self._write_tx("Failed to delete key slot") as conn:
            conn.execute(
                "DELETE FROM key_slots WHERE slot_type = ?",
                (slot_type.value,),
            )

    def list_entries(self) -> list[EncryptedEntryRecord]:
        """Return all Blind Storage entry rows."""
        with self._lock, self._sqlite_guard("Failed to list entries"):
            rows = (
                self._require_conn()
                .execute(
                    """
                    SELECT entry_id, record_version, cipher_id, nonce, encrypted_blob
                    FROM entries
                    """
                )
                .fetchall()
            )
            return [
                EncryptedEntryRecord(
                    entry_id=str(row[0]),
                    record_version=int(row[1]),
                    cipher_id=CipherAlgorithm.from_str(str(row[2])),
                    nonce=bytes(row[3]),
                    encrypted_blob=bytes(row[4]),
                )
                for row in rows
            ]

    def upsert_entry(self, record: EncryptedEntryRecord) -> None:
        """Insert or update an encrypted entry row."""
        with self._lock, self._write_tx("Failed to upsert entry") as conn:
            self._exec_upsert_entry(conn, record)

    def delete_entry_permanent(self, entry_id: str) -> None:
        """Permanently delete an entry row (overwritten in-place via secure_delete=ON)."""
        with self._lock, self._write_tx("Failed to delete entry") as conn:
            conn.execute("DELETE FROM entries WHERE entry_id = ?", (entry_id,))

    def delete_entries_permanent(self, entry_ids: Sequence[str]) -> None:
        """Permanently delete multiple entry rows in one atomic transaction."""
        ids = [(str(entry_id),) for entry_id in entry_ids if entry_id]
        if not ids:
            return
        with self._lock, self._write_tx("Failed to delete entries") as conn:
            conn.executemany("DELETE FROM entries WHERE entry_id = ?", ids)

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
        for slot_type in delete_slot_types:
            if slot_type is SlotType.PASSWORD:
                raise StorageError("Cannot delete the primary password key slot")
        with self._lock:
            with self._write_tx("Atomic crypto replacement failed") as conn:
                conn.execute(
                    "UPDATE vault_meta SET default_cipher_id = ?, updated_at = ? WHERE id = 1",
                    (default_cipher_id.value, updated_at),
                )
                for slot_type in delete_slot_types:
                    conn.execute(
                        "DELETE FROM key_slots WHERE slot_type = ?",
                        (slot_type.value,),
                    )
                for legacy_slot_type in _LEGACY_IGNORED_SLOT_TYPES:
                    conn.execute(
                        "DELETE FROM key_slots WHERE slot_type = ?",
                        (legacy_slot_type,),
                    )
                for slot in slots:
                    self._exec_upsert_slot(conn, slot)
                for record in entries:
                    self._exec_upsert_entry(conn, record)
            self.checkpoint()

    def backup_to(self, dest_path: Path) -> None:
        """Write a self-contained encrypted `.vault` backup atomically."""
        with self._lock:
            conn = self._require_conn()
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            backup_connection_atomic(conn, dest_path.resolve())

    def snapshot_external_vault(self, source: Path, destination: Path) -> None:
        """Include committed WAL frames without changing the active repository."""
        with self._lock:
            try:
                conn = sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)
                try:
                    backup_connection_atomic(conn, destination)
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                raise StorageError("Cannot read source vault") from exc

    def validate_vault_file(self, path: Path) -> bool:
        """Check SQLite magic header, required Blind Storage tables, and password slot."""
        resolved = path.resolve()
        if not resolved.is_file():
            return False
        try:
            with resolved.open("rb") as fh:
                if fh.read(len(_SQLITE_HEADER)) != _SQLITE_HEADER:
                    return False
        except OSError:  # pragma: no cover
            return False

        ro_uri = f"{resolved.as_uri()}?mode=ro"
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(ro_uri, uri=True)
            tables = {
                str(row[0])
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            if not {"vault_meta", "key_slots", "entries"}.issubset(tables):
                return False
            meta_row = conn.execute(
                "SELECT default_cipher_id FROM vault_meta WHERE id = 1"
            ).fetchone()
            if meta_row is None:
                return False
            CipherAlgorithm.from_str(str(meta_row[0]))
            pw_count = conn.execute(
                "SELECT COUNT(*) FROM key_slots WHERE slot_type = ?",
                (SlotType.PASSWORD.value,),
            ).fetchone()
            return pw_count is not None and int(pw_count[0]) >= 1
        except (sqlite3.Error, UnsupportedCipherError):
            return False
        finally:
            if conn is not None:
                conn.close()

    def inspect_keyfile_required(self, path: Path) -> bool:
        """Return True when ``path`` is a valid `.vault` that requires Keyfile 2FA."""
        resolved = path.resolve()
        if not resolved.is_file():
            return False
        try:
            with resolved.open("rb") as fh:
                if fh.read(len(_SQLITE_HEADER)) != _SQLITE_HEADER:
                    return False
        except OSError:  # pragma: no cover
            return False

        ro_uri = f"{resolved.as_uri()}?mode=ro"
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(ro_uri, uri=True)
            tables = {
                str(row[0])
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            if not {"vault_meta", "key_slots", "entries"}.issubset(tables):
                return False
            meta_row = conn.execute(
                "SELECT default_cipher_id FROM vault_meta WHERE id = 1"
            ).fetchone()
            if meta_row is None:
                return False
            CipherAlgorithm.from_str(str(meta_row[0]))
            pw_row = conn.execute(
                "SELECT 1 FROM key_slots WHERE slot_type = ? LIMIT 1",
                (SlotType.PASSWORD.value,),
            ).fetchone()
            if pw_row is None:
                return False
            kf_row = conn.execute(
                "SELECT 1 FROM key_slots WHERE slot_type = ? LIMIT 1",
                (SlotType.KEYFILE.value,),
            ).fetchone()
            return kf_row is not None
        except (sqlite3.Error, UnsupportedCipherError):
            return False
        finally:
            if conn is not None:
                conn.close()
