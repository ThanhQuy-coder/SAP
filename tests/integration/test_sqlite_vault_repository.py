"""Integration tests for SqliteVaultRepository, WAL checkpoints, backups, and migrations."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from sap.core.crypto import (
    DEFAULT_KDF_PARAMS,
    derive_kek,
    encrypt_entry,
    generate_dek,
    generate_salt,
    wrap_dek,
)
from sap.core.exceptions import (
    StorageError,
    UnsupportedCipherError,
    VaultAlreadyExistsError,
    VaultCorruptedError,
)
from sap.core.models import (
    CipherAlgorithm,
    EntryCategory,
    KeySlot,
    SlotType,
    VaultEntry,
    VaultMeta,
)
from sap.infrastructure.database import migrations
from sap.infrastructure.database import sqlite_repo as sqlite_repo_module
from sap.infrastructure.database.sqlite_repo import SqliteVaultRepository


def _create_sample_vault(repo: SqliteVaultRepository, vault_path: Path) -> tuple[str, bytearray]:
    vault_id = "vault-uuid-001"
    dek = generate_dek()
    salt = generate_salt()
    kek = derive_kek("StrongVaultPass!2026", salt, DEFAULT_KDF_PARAMS)
    nonce, wrapped = wrap_dek(
        kek,
        dek,
        vault_id=vault_id,
        slot_id="slot-pw",
        slot_type=SlotType.PASSWORD,
        cipher_id=CipherAlgorithm.AES_256_GCM,
    )
    meta = VaultMeta(
        format_version=1,
        vault_id=vault_id,
        default_cipher_id=CipherAlgorithm.AES_256_GCM,
        created_at="2026-12-14T00:00:00Z",
        updated_at="2026-12-14T00:00:00Z",
    )
    pw_slot = KeySlot(
        slot_id="slot-pw",
        slot_type=SlotType.PASSWORD,
        kdf_id="argon2id",
        kdf_params=DEFAULT_KDF_PARAMS,
        salt=salt,
        cipher_id=CipherAlgorithm.AES_256_GCM,
        nonce=nonce,
        wrapped_dek=wrapped,
        created_at="2026-12-14T00:00:00Z",
        updated_at="2026-12-14T00:00:00Z",
    )
    repo.create_vault(vault_path, meta, [pw_slot])
    return vault_id, dek


def test_sqlite_repo_crud_slots_cipher_switch_and_backup(tmp_path: Path) -> None:
    """Repository covers CRUD, slot upsert/delete, replace_all_crypto, checkpoint, and backup."""
    vault_path = tmp_path / "personal.vault"
    repo = SqliteVaultRepository()
    assert repo.db_path is None

    with pytest.raises(StorageError):
        repo.load_vault_meta()

    with pytest.raises(StorageError):
        repo.open(tmp_path / "does_not_exist.vault")

    vault_id, dek = _create_sample_vault(repo, vault_path)

    try:
        assert repo.db_path == vault_path.resolve()
        assert repo.validate_vault_file(vault_path) is True

        # Verify mandatory PRAGMAs directly on the opened connection
        assert repo._conn is not None
        assert repo._conn.execute("PRAGMA secure_delete;").fetchone() == (1,)
        assert repo._conn.execute("PRAGMA journal_mode;").fetchone() == ("wal",)
        assert repo._conn.execute("PRAGMA foreign_keys;").fetchone() == (1,)
        assert repo._conn.execute("PRAGMA user_version;").fetchone() == (1,)

        # Key slot operations
        assert repo.get_key_slot(SlotType.PASSWORD) is not None
        assert repo.get_key_slot(SlotType.RECOVERY) is None

        rec_slot = KeySlot(
            slot_id="slot-rec",
            slot_type=SlotType.RECOVERY,
            kdf_id="argon2id",
            kdf_params=DEFAULT_KDF_PARAMS,
            salt=generate_salt(),
            cipher_id=CipherAlgorithm.AES_256_GCM,
            nonce=b"\x01" * 12,
            wrapped_dek=b"\x02" * 48,
            created_at="2026-12-14T00:00:00Z",
            updated_at="2026-12-14T00:00:00Z",
        )
        repo.upsert_key_slot(rec_slot)
        assert repo.get_key_slot(SlotType.RECOVERY) is not None

        repo.update_default_cipher(CipherAlgorithm.CHACHA20_POLY1305, "2026-12-14T00:05:00Z")
        assert repo.load_vault_meta().default_cipher_id is CipherAlgorithm.CHACHA20_POLY1305

        entry = VaultEntry(
            entry_id="entry-1",
            title="Bank Account",
            category=EntryCategory.BANKING,
            username="user@bank",
            password="BankSecretPassword!99",
        )
        record = encrypt_entry(dek, vault_id, entry)
        repo.upsert_entry(record)
        assert len(repo.list_entries()) == 1

        # Atomic replace_all_crypto
        reencrypted = encrypt_entry(
            dek,
            vault_id,
            entry,
            cipher_id=CipherAlgorithm.CHACHA20_POLY1305,
        )
        repo.replace_all_crypto(
            CipherAlgorithm.CHACHA20_POLY1305,
            "2026-12-14T00:10:00Z",
            repo.list_key_slots(),
            [reencrypted],
        )
        assert repo.list_entries()[0].cipher_id is CipherAlgorithm.CHACHA20_POLY1305

        repo.delete_key_slot(SlotType.RECOVERY)
        assert repo.get_key_slot(SlotType.RECOVERY) is None

        # Backup while open produces valid standalone file
        backup_path = tmp_path / "backups" / "personal_copy.vault"
        repo.backup_to(backup_path)
        assert backup_path.is_file()
        assert repo.validate_vault_file(backup_path) is True

        # Cannot overwrite existing vault on create
        with pytest.raises(VaultAlreadyExistsError):
            repo.create_vault(vault_path, repo.load_vault_meta(), repo.list_key_slots())

        # Cannot delete primary password slot
        with pytest.raises(StorageError):
            repo.delete_key_slot(SlotType.PASSWORD)

        repo.delete_entry_permanent("entry-1")
        assert repo.list_entries() == []
    finally:
        repo.close()


def test_sqlite_schema_migration_and_corruption_cases(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Upgrading schema backs up `.vault.bak`; corrupted meta/slots or missing steps fail safely."""
    vault_path = tmp_path / "migrate.vault"
    repo = SqliteVaultRepository()
    _create_sample_vault(repo, vault_path)
    repo.close()

    # Future schema version rejected
    raw_conn = sqlite3.connect(str(vault_path), isolation_level=None)
    raw_conn.execute("PRAGMA user_version = 99;")
    raw_conn.close()
    with pytest.raises(StorageError):
        repo.open(vault_path)

    # Missing migration step raises StorageError
    raw_conn = sqlite3.connect(str(vault_path), isolation_level=None)
    raw_conn.execute("PRAGMA user_version = 1;")
    raw_conn.close()
    monkeypatch.setattr(migrations, "SUPPORTED_SCHEMA_VERSION", 2)
    with pytest.raises(StorageError):
        repo.open(vault_path)

    # Valid migration step v1 -> v2 creates .bak
    migrated: list[int] = []

    def _step_v2(conn: sqlite3.Connection) -> None:
        conn.execute("CREATE TABLE IF NOT EXISTS migration_marker (id INTEGER PRIMARY KEY);")
        migrated.append(2)

    monkeypatch.setitem(migrations._MIGRATION_STEPS, 2, _step_v2)
    repo.open(vault_path)
    try:
        assert migrated == [2]
        assert Path(f"{vault_path}.bak").is_file()
        assert repo._conn is not None
        assert repo._conn.execute("PRAGMA user_version;").fetchone() == (2,)

        # Corrupted empty vault_meta raises VaultCorruptedError and fails validate_vault_file
        repo._conn.execute("DELETE FROM vault_meta;")
        with pytest.raises(VaultCorruptedError):
            repo.load_vault_meta()
    finally:
        repo.close()

    assert repo.validate_vault_file(vault_path) is False


def test_validate_vault_file_and_slot_corruption_edge_cases(tmp_path: Path) -> None:
    """validate_vault_file rejects malformed SQLite files; corrupted slot rows raise errors."""
    repo = SqliteVaultRepository()
    assert repo.validate_vault_file(tmp_path / "missing.vault") is False

    text_file = tmp_path / "plain.vault"
    text_file.write_text("not a sqlite file", encoding="utf-8")
    assert repo.validate_vault_file(text_file) is False

    empty_db = tmp_path / "other.vault"
    conn = sqlite3.connect(str(empty_db))
    conn.execute("CREATE TABLE foo (id INTEGER PRIMARY KEY);")
    conn.close()
    assert repo.validate_vault_file(empty_db) is False

    # Valid tables without password slot -> False
    no_pw = tmp_path / "no_pw.vault"
    _create_sample_vault(repo, no_pw)
    repo.close()
    raw = sqlite3.connect(str(no_pw), isolation_level=None)
    raw.execute("DELETE FROM key_slots;")
    raw.close()
    assert repo.validate_vault_file(no_pw) is False

    # Corrupted kdf_params JSON in key_slots -> VaultCorruptedError
    bad_slot_db = tmp_path / "bad_slot.vault"
    _create_sample_vault(repo, bad_slot_db)
    repo.close()
    raw = sqlite3.connect(str(bad_slot_db), isolation_level=None)
    raw.execute("UPDATE key_slots SET kdf_params = '{broken';")
    raw.close()
    repo.open(bad_slot_db)
    try:
        with pytest.raises(VaultCorruptedError):
            repo.list_key_slots()
    finally:
        repo.close()


def test_inspect_keyfile_required_and_invalid_vaults(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Keyfile inspection requires a valid vault, reports Keyfile slots, and handles errors."""
    repo = SqliteVaultRepository()
    vault_path = tmp_path / "keyfile_check.vault"
    _vault_id, _ = _create_sample_vault(repo, vault_path)
    try:
        assert repo.inspect_keyfile_required(tmp_path / "missing.vault") is False

        invalid_file = tmp_path / "invalid.vault"
        invalid_file.write_text("not a sqlite file", encoding="utf-8")
        assert repo.inspect_keyfile_required(invalid_file) is False
        assert repo.inspect_keyfile_required(vault_path) is False

        assert repo._conn is not None
        repo._conn.execute(
            """
            INSERT INTO key_slots (
                slot_id, slot_type, kdf_id, kdf_params, salt,
                cipher_id, nonce, wrapped_dek, created_at, updated_at
            )
            SELECT 'slot-kf', 'keyfile', kdf_id, kdf_params, salt,
                   cipher_id, nonce, wrapped_dek, created_at, updated_at
            FROM key_slots WHERE slot_type = 'password'
            """
        )
        assert repo.inspect_keyfile_required(vault_path) is True

        repo._conn.execute("DELETE FROM key_slots WHERE slot_type = 'password';")
        assert repo.inspect_keyfile_required(vault_path) is False
    finally:
        repo.close()

    empty_db = tmp_path / "empty.vault"
    with sqlite3.connect(empty_db) as conn:
        conn.execute("CREATE TABLE unrelated (id INTEGER PRIMARY KEY);")
    assert repo.inspect_keyfile_required(empty_db) is False

    no_meta = tmp_path / "no_meta.vault"
    _create_sample_vault(repo, no_meta)
    repo.close()
    with sqlite3.connect(no_meta) as conn:
        conn.execute("DELETE FROM vault_meta;")
    assert repo.inspect_keyfile_required(no_meta) is False

    def fail_connect(*_args: object, **_kwargs: object) -> sqlite3.Connection:
        raise sqlite3.OperationalError("simulated invalid vault")

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", fail_connect)
        assert repo.inspect_keyfile_required(vault_path) is False
        assert repo.validate_vault_file(vault_path) is False


def test_create_vault_removes_partial_database_on_initialization_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A failed schema initialization closes and removes the temporary database."""
    path = tmp_path / "failed.vault"
    meta = VaultMeta(
        format_version=1,
        vault_id="vault-failed",
        default_cipher_id=CipherAlgorithm.AES_256_GCM,
        created_at="2026-12-14T00:00:00Z",
        updated_at="2026-12-14T00:00:00Z",
    )

    def fail_migration(*_args: object) -> None:
        raise RuntimeError("simulated initialization failure")

    monkeypatch.setattr(sqlite_repo_module, "apply_migrations", fail_migration)
    with pytest.raises(RuntimeError, match="simulated initialization failure"):
        SqliteVaultRepository().create_vault(path, meta, [])

    assert not path.exists()
    assert list(tmp_path.iterdir()) == []


def test_backup_connection_atomic_maps_sqlite_errors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """SQLite backup failures are translated to StorageError."""
    source = sqlite3.connect(":memory:")

    def fail_connect(*_args: object, **_kwargs: object) -> sqlite3.Connection:
        raise sqlite3.OperationalError("simulated backup failure")

    monkeypatch.setattr(sqlite3, "connect", fail_connect)
    try:
        with pytest.raises(StorageError, match="Failed to backup vault database"):
            migrations.backup_connection_atomic(source, tmp_path / "backup.vault")
    finally:
        source.close()


def test_sqlite_error_rollback_and_corrupt_types(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """SQLite errors roll back cleanly and map to StorageError/VaultCorruptedError."""
    vault_path = tmp_path / "errors.vault"
    repo = SqliteVaultRepository()
    _create_sample_vault(repo, vault_path)

    try:
        assert repo._conn is not None
        # Test _write_tx rollback + _sqlite_guard mapping
        with pytest.raises(StorageError), repo._write_tx("Simulated SQL fault") as conn:
            conn.execute("INSERT INTO nonexistent_table VALUES (1);")

        # Test UnsupportedCipherError on bad kdf_id via _row_to_slot
        bad_row = (
            "s1",
            "password",
            "pbkdf2",
            "{}",
            b"salt",
            "aes-256-gcm",
            b"n",
            b"w",
            "t",
            "t",
        )
        with pytest.raises(UnsupportedCipherError):
            repo._row_to_slot(bad_row)

        with pytest.raises(VaultCorruptedError):
            repo._row_to_slot(
                ("s1", "bad_type", "argon2id", "{}", b"", "aes-256-gcm", b"", b"", "t", "t")
            )

        # Test load_vault_meta SQL failure -> VaultCorruptedError
        repo._conn.execute("DROP TABLE vault_meta;")
        with pytest.raises(VaultCorruptedError):
            repo.load_vault_meta()
    finally:
        repo.close()

    assert repo.validate_vault_file(vault_path) is False

    # Test failed migration step rollback
    mig_path = tmp_path / "mig_fail.vault"
    _create_sample_vault(repo, mig_path)
    repo.close()

    def _bad_step(conn: sqlite3.Connection) -> None:
        conn.execute("INVALID SQL STATEMENT;")

    monkeypatch.setattr(migrations, "SUPPORTED_SCHEMA_VERSION", 2)
    monkeypatch.setitem(migrations._MIGRATION_STEPS, 2, _bad_step)
    with pytest.raises(StorageError):
        repo.open(mig_path)
    # Restore schema version expectation to verify DB remained at v1
    monkeypatch.setattr(migrations, "SUPPORTED_SCHEMA_VERSION", 1)
    repo.open(mig_path)
    try:
        assert repo._conn is not None
        assert repo._conn.execute("PRAGMA user_version;").fetchone() == (1,)
    finally:
        repo.close()


def test_batch_delete_legacy_quick_unlock_and_keyfile_probe_coverage(tmp_path: Path) -> None:
    """Cover delete_entries_permanent, legacy quick_unlock cleanup, and keyfile probe paths."""
    vault_path = tmp_path / "batch_and_kf.vault"
    repo = SqliteVaultRepository()
    vault_id, dek = _create_sample_vault(repo, vault_path)
    try:
        e1 = VaultEntry(entry_id="e1", title="One", password="SecretOne!2026")
        e2 = VaultEntry(entry_id="e2", title="Two", password="SecretTwo!2026")
        repo.upsert_entry(encrypt_entry(dek, vault_id, e1))
        repo.upsert_entry(encrypt_entry(dek, vault_id, e2))

        repo.delete_entries_permanent([])
        assert {rec.entry_id for rec in repo.list_entries()} == {"e1", "e2"}
        repo.delete_entries_permanent(["e1"])
        assert {rec.entry_id for rec in repo.list_entries()} == {"e2"}
        repo.checkpoint()
    finally:
        repo.close()

    assert repo.inspect_keyfile_required(vault_path) is False

    # Insert a legacy 'quick_unlock' slot row directly and verify list_key_slots ignores it
    # and replace_all_crypto removes it automatically inside the same transaction.
    repo.open(vault_path)
    try:
        assert repo._conn is not None
        repo._conn.execute(
            """
            INSERT INTO key_slots (
                slot_id, slot_type, kdf_id, kdf_params, salt,
                cipher_id, nonce, wrapped_dek, created_at, updated_at
            )
            SELECT 'slot-legacy-qu', 'quick_unlock', kdf_id, kdf_params, salt,
                   cipher_id, nonce, wrapped_dek, created_at, updated_at
            FROM key_slots WHERE slot_type = 'password'
            """
        )
        assert all(slot.slot_type is not None for slot in repo.list_key_slots())
        assert len(repo.list_key_slots()) == 1

        repo.replace_all_crypto(
            CipherAlgorithm.AES_256_GCM,
            "2026-12-20T00:00:00Z",
            repo.list_key_slots(),
            repo.list_entries(),
        )
        qu_count = repo._conn.execute(
            "SELECT COUNT(*) FROM key_slots WHERE slot_type = 'quick_unlock'"
        ).fetchone()
        assert qu_count is not None and int(qu_count[0]) == 0

        kf_salt = generate_salt()
        kf_kek = derive_kek("KeyfileSecret#2026", kf_salt, DEFAULT_KDF_PARAMS)
        kf_nonce, kf_wrapped = wrap_dek(
            kf_kek,
            dek,
            vault_id=vault_id,
            slot_id="slot-kf",
            slot_type=SlotType.KEYFILE,
            cipher_id=CipherAlgorithm.AES_256_GCM,
        )
        repo.upsert_key_slot(
            KeySlot(
                slot_id="slot-kf",
                slot_type=SlotType.KEYFILE,
                kdf_id="argon2id",
                kdf_params=DEFAULT_KDF_PARAMS,
                salt=kf_salt,
                cipher_id=CipherAlgorithm.AES_256_GCM,
                nonce=kf_nonce,
                wrapped_dek=kf_wrapped,
                created_at="2026-12-14T00:00:00Z",
                updated_at="2026-12-14T00:00:00Z",
            )
        )
        repo.checkpoint()
    finally:
        repo.close()

    assert repo.inspect_keyfile_required(vault_path) is True

    # Verify delete_slot_types removes non-PASSWORD slots (KEYFILE) inside replace_all_crypto
    repo.open(vault_path)
    try:
        repo.replace_all_crypto(
            CipherAlgorithm.AES_256_GCM,
            "2026-12-20T01:00:00Z",
            [slot for slot in repo.list_key_slots() if slot.slot_type is not SlotType.KEYFILE],
            repo.list_entries(),
            delete_slot_types=(SlotType.KEYFILE,),
        )
        assert repo.get_key_slot(SlotType.KEYFILE) is None
    finally:
        repo.close()
    assert repo.inspect_keyfile_required(vault_path) is False
    assert repo.inspect_keyfile_required(tmp_path / "missing.vault") is False

    bad_hdr = tmp_path / "bad_hdr.vault"
    bad_hdr.write_bytes(b"NOT_SQLITE")
    assert repo.inspect_keyfile_required(bad_hdr) is False

    empty_db = tmp_path / "empty_kf.vault"
    with sqlite3.connect(empty_db) as conn:
        conn.execute("CREATE TABLE other (x INT)")
    assert repo.inspect_keyfile_required(empty_db) is False

    no_meta_db = tmp_path / "no_meta_kf.vault"
    with sqlite3.connect(no_meta_db) as conn:
        conn.execute("CREATE TABLE vault_meta (id INT, vault_id TEXT, default_cipher_id TEXT)")
        conn.execute("CREATE TABLE key_slots (slot_type TEXT)")
        conn.execute("CREATE TABLE entries (entry_id TEXT)")
    assert repo.inspect_keyfile_required(no_meta_db) is False

    no_pw_db = tmp_path / "no_pw_kf.vault"
    with sqlite3.connect(no_pw_db) as conn:
        conn.execute("CREATE TABLE vault_meta (id INT, vault_id TEXT, default_cipher_id TEXT)")
        conn.execute("CREATE TABLE key_slots (slot_type TEXT)")
        conn.execute("CREATE TABLE entries (entry_id TEXT)")
        conn.execute("INSERT INTO vault_meta VALUES (1, 'v-id', 'aes-256-gcm')")
    assert repo.inspect_keyfile_required(no_pw_db) is False

    bad_cipher_db = tmp_path / "bad_cipher_kf.vault"
    with sqlite3.connect(bad_cipher_db) as conn:
        conn.execute("CREATE TABLE vault_meta (id INT, vault_id TEXT, default_cipher_id TEXT)")
        conn.execute("CREATE TABLE key_slots (slot_type TEXT)")
        conn.execute("CREATE TABLE entries (entry_id TEXT)")
        conn.execute("INSERT INTO vault_meta VALUES (1, 'v-id', 'aes-ecb')")
    assert repo.inspect_keyfile_required(bad_cipher_db) is False
