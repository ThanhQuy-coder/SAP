"""Integration & security tests for `.vault` backup/import and zero-temp Excel export."""

from __future__ import annotations

import io
import tempfile
from pathlib import Path

import pytest
from msoffcrypto.exceptions import InvalidKeyError
from msoffcrypto.format.ooxml import OOXMLFile
from openpyxl import load_workbook

from sap.application import AuthService, BackupService, EntryService
from sap.core.exceptions import (
    ExportError,
    InvalidCredentialsError,
    VaultAlreadyExistsError,
    VaultCorruptedError,
)
from sap.core.models import EntryCategory
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.security import CtypesMemoryWiper


def test_vault_export_import_and_protected_excel_roundtrip(tmp_path: Path) -> None:
    """Excel export re-auths, avoids %TEMP% leaks, and decrypts cleanly round-trip."""
    vault_path = tmp_path / "main.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries_svc = EntryService(repo)
    exporter = MsOffCryptoExcelExporter()
    backup_svc = BackupService(repo, auth, exporter)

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
        password="ShouldNotBeExported123",
    )
    entries_svc.soft_delete_entry(session, trashed_entry.entry_id)

    try:
        # Encrypted .vault backup & import validation
        exported_vault = backup_svc.export_encrypted_vault(tmp_path / "exports" / "backup.vault")
        assert exported_vault.is_file()
        assert repo.validate_vault_file(exported_vault) is True

        imported_dir = tmp_path / "managed_vaults"
        imported = backup_svc.import_encrypted_vault(exported_vault, dest_dir=imported_dir)
        assert imported.is_file()
        with pytest.raises(VaultAlreadyExistsError):
            backup_svc.import_encrypted_vault(exported_vault, dest_dir=imported_dir)

        bad_file = tmp_path / "fake.vault"
        bad_file.write_text("not-a-vault", encoding="utf-8")
        with pytest.raises(VaultCorruptedError):
            backup_svc.import_encrypted_vault(bad_file)

        # Excel export security gates
        xlsx_out = tmp_path / "exports" / "vault_export.xlsx"
        with pytest.raises(InvalidCredentialsError):
            backup_svc.export_protected_excel(session, "WrongMasterPw!", "ExportPass123", xlsx_out)

        with pytest.raises(ExportError):
            backup_svc.export_protected_excel(session, master_pw, "", xlsx_out)

        temp_dir = Path(tempfile.gettempdir())
        before_xlsx = set(temp_dir.glob("*.xlsx"))

        export_pw = "ExcelProtectKey!2026"
        written = backup_svc.export_protected_excel(session, master_pw, export_pw, xlsx_out)
        assert written.is_file()

        after_xlsx = set(temp_dir.glob("*.xlsx"))
        assert after_xlsx == before_xlsx

        # Ensure raw xlsx bytes on disk do NOT expose plaintext password
        raw_encrypted = written.read_bytes()
        assert b"=FormulaLookalike#99!" not in raw_encrypted
        assert b"Payroll Portal" not in raw_encrypted

        # Round-trip decrypt with msoffcrypto-tool and verify contents via openpyxl
        decrypted_stream = io.BytesIO()
        with written.open("rb") as enc_fh:
            office_file = OOXMLFile(enc_fh)
            assert office_file.is_encrypted() is True
            with pytest.raises(InvalidKeyError):
                office_file.load_key(password="WrongExportPassword!", verify_password=True)
            office_file.load_key(password=export_pw, verify_password=True)
            office_file.decrypt(decrypted_stream, verify_integrity=True)

        decrypted_stream.seek(0)
        wb = load_workbook(decrypted_stream, read_only=True)
        ws = wb["SAP Vault"]
        rows = list(ws.iter_rows(values_only=True))
        wb.close()

        assert len(rows) == 2  # Header + 1 active entry (trashed excluded)
        assert rows[1][0] == active_entry.entry_id
        assert rows[1][1] == "Payroll Portal"
        assert rows[1][5] == "=FormulaLookalike#99!"
        assert rows[1][7] == "Keep private"
    finally:
        auth.lock(session)
