"""SQLite schema DDL and user_version migration management for SAP vaults."""

from __future__ import annotations

import os
import sqlite3
import uuid
from collections.abc import Callable
from pathlib import Path

from sap.apps.vault.core.exceptions import StorageError

SUPPORTED_SCHEMA_VERSION = 1

SCHEMA_V1_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS vault_meta (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        format_version INTEGER NOT NULL,
        vault_id TEXT NOT NULL,
        default_cipher_id TEXT NOT NULL
            CHECK (default_cipher_id IN ('aes-256-gcm', 'chacha20-poly1305')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS key_slots (
        slot_id TEXT PRIMARY KEY,
        slot_type TEXT NOT NULL
            CHECK (slot_type IN ('password', 'recovery', 'keyfile', 'quick_unlock')),
        kdf_id TEXT NOT NULL CHECK (kdf_id IN ('argon2id')),
        kdf_params TEXT NOT NULL,
        salt BLOB NOT NULL,
        cipher_id TEXT NOT NULL
            CHECK (cipher_id IN ('aes-256-gcm', 'chacha20-poly1305')),
        nonce BLOB NOT NULL,
        wrapped_dek BLOB NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS entries (
        entry_id TEXT PRIMARY KEY,
        record_version INTEGER NOT NULL CHECK (record_version >= 1),
        cipher_id TEXT NOT NULL
            CHECK (cipher_id IN ('aes-256-gcm', 'chacha20-poly1305')),
        nonce BLOB NOT NULL,
        encrypted_blob BLOB NOT NULL
    )
    """,
)

_MIGRATION_STEPS: dict[int, Callable[[sqlite3.Connection], None]] = {}


def configure_connection_pragmas(conn: sqlite3.Connection) -> None:
    """Apply mandatory SAP security and durability PRAGMAs to an open SQLite connection."""
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = FULL;")
    conn.execute("PRAGMA secure_delete = ON;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA busy_timeout = 5000;")


def get_user_version(conn: sqlite3.Connection) -> int:
    """Read SQLite PRAGMA user_version."""
    row = conn.execute("PRAGMA user_version;").fetchone()
    if row is None:  # pragma: no cover
        raise StorageError("Unable to read SQLite user_version")
    return int(row[0])


def backup_connection_atomic(source_conn: sqlite3.Connection, dest_path: Path) -> None:
    """Write a self-contained SQLite backup atomically into ``dest_path``."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.parent / f".{dest_path.name}.{uuid.uuid4().hex}.tmp"
    dest_conn: sqlite3.Connection | None = None
    try:
        dest_conn = sqlite3.connect(str(tmp_path), isolation_level=None)
        source_conn.backup(dest_conn)
        dest_conn.execute("PRAGMA journal_mode = WAL;")
        dest_conn.execute("PRAGMA secure_delete = ON;")
        dest_conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        dest_conn.close()
        dest_conn = None
        os.replace(tmp_path, dest_path)
    except sqlite3.Error as exc:
        raise StorageError(f"Failed to backup vault database: {exc}") from exc
    finally:
        if dest_conn is not None:  # pragma: no cover
            dest_conn.close()
        if tmp_path.exists():  # pragma: no cover
            tmp_path.unlink(missing_ok=True)


def _run_migration_tx(
    conn: sqlite3.Connection,
    operation: str,
    step: Callable[[sqlite3.Connection], None],
) -> None:
    conn.execute("BEGIN IMMEDIATE;")
    try:
        step(conn)
        conn.execute("COMMIT;")
    except sqlite3.Error as exc:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise StorageError(f"{operation}: {exc}") from exc


def apply_migrations(conn: sqlite3.Connection, db_path: Path) -> None:
    """Initialize v1 schema or migrate older vaults safely with automatic .bak backup."""
    current = get_user_version(conn)
    if current > SUPPORTED_SCHEMA_VERSION:
        raise StorageError(
            f"Vault schema version {current} is newer than supported v{SUPPORTED_SCHEMA_VERSION}"
        )
    if current == SUPPORTED_SCHEMA_VERSION:
        return

    if current == 0:

        def _init_v1(c: sqlite3.Connection) -> None:
            for statement in SCHEMA_V1_STATEMENTS:
                c.execute(statement)
            c.execute("PRAGMA user_version = 1;")

        _run_migration_tx(conn, "Failed to initialize vault schema", _init_v1)
        return

    bak_path = Path(f"{db_path}.bak")
    backup_connection_atomic(conn, bak_path)

    version = current
    while version < SUPPORTED_SCHEMA_VERSION:
        next_version = version + 1
        step_fn = _MIGRATION_STEPS.get(next_version)
        if step_fn is None:
            raise StorageError(f"Missing migration step to schema v{next_version}")

        def _upgrade(
            c: sqlite3.Connection,
            fn: Callable[[sqlite3.Connection], None] = step_fn,
            ver: int = next_version,
        ) -> None:
            fn(c)
            c.execute(f"PRAGMA user_version = {ver};")

        _run_migration_tx(conn, f"Schema migration failed at v{next_version}", _upgrade)
        version = next_version

    conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
