"""Integration & security tests for `.vault` backup and import."""

from __future__ import annotations

from pathlib import Path

import pytest

from sap.application import AuthService, BackupService, EntryService
from sap.core.exceptions import StorageError, VaultAlreadyExistsError, VaultCorruptedError
from sap.core.models import EntryCategory
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.security import CtypesMemoryWiper


def test_vault_export_and_import_roundtrip(tmp_path: Path) -> None:
    """Encrypted `.vault` export/import round-trips safely and rejects invalid files."""
    vault_path = tmp_path / "main.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries_svc = EntryService(repo)
    backup_svc = BackupService(repo)

    master_pw = "Timber-Anchor-Bridge-2026!"
    res = auth.create_vault(vault_path, master_pw)
    session = res.session

    active_entry = entries_svc.create_entry(
        session,
        title="Payroll Portal",
        category=EntryCategory.WORK,
        tags=["hr", "finance"],
        username="employee01",
        password="=FormulaLookalike#99!",
        url="https://payroll.example",
        notes="Keep private",
        favorite=True,
    )
    trashed_entry = entries_svc.create_entry(
        session,
        title="Deleted Old Account",
        category=EntryCategory.WEB,
        password="ShouldNotBeExposed123",
    )
    entries_svc.soft_delete_entry(session, trashed_entry.entry_id)

    try:
        # Import before export checkpoints the live source.
        assert Path(str(vault_path) + "-wal").stat().st_size > 0
        live = backup_svc.import_encrypted_vault(vault_path, tmp_path / "live_copy")
        other = AuthService(SqliteVaultRepository(), wiper=CtypesMemoryWiper())
        snapshot = other.unlock_with_password(live, master_pw)
        try:
            assert active_entry.entry_id in {e.entry_id for e in snapshot.list_entries()}
        finally:
            other.lock(snapshot)
        exported_vault = backup_svc.export_encrypted_vault(tmp_path / "exports" / "backup.vault")
        assert exported_vault.is_file()
        assert repo.validate_vault_file(exported_vault) is True

        raw_backup = exported_vault.read_bytes()
        assert b"=FormulaLookalike#99!" not in raw_backup
        assert b"Payroll Portal" not in raw_backup

        imported_dir = tmp_path / "managed_vaults"
        imported = backup_svc.import_encrypted_vault(exported_vault, dest_dir=imported_dir)
        assert imported.is_file()
        with pytest.raises(VaultAlreadyExistsError):
            backup_svc.import_encrypted_vault(exported_vault, dest_dir=imported_dir)

        bad_file = tmp_path / "fake.vault"
        bad_file.write_text("not-a-vault", encoding="utf-8")
        with pytest.raises(VaultCorruptedError):
            backup_svc.import_encrypted_vault(bad_file)

        assert active_entry.entry_id in {e.entry_id for e in session.list_entries()}
    finally:
        auth.lock(session)

    # Re-open imported backup with master password to confirm full fidelity
    reopened = auth.unlock_with_password(imported, master_pw)
    try:
        loaded = entries_svc.get_entry(reopened, active_entry.entry_id)
        assert loaded.password == "=FormulaLookalike#99!"
        assert loaded.notes == "Keep private"
    finally:
        auth.lock(reopened)


def test_import_source_disappears_before_snapshot(tmp_path: Path) -> None:
    destination = tmp_path / "copy.vault"
    with pytest.raises(StorageError):
        SqliteVaultRepository().snapshot_external_vault(tmp_path / "missing.vault", destination)
    assert not destination.exists()
