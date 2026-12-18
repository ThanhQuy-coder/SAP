"""Regression security tests for SAP Vault v1.2.0 security audit fixes."""

from __future__ import annotations

import io
import json
import logging
from pathlib import Path
from unittest.mock import patch

import pytest
from msoffcrypto.format.ooxml import OOXMLFile
from openpyxl import load_workbook
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
from pytestqt.qtbot import QtBot

from sap.application import (
    AppSettings,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
)
from sap.core.exceptions import ExportError, InvalidCredentialsError, StorageError
from sap.core.interfaces import QuickUnlockPort
from sap.core.models import CipherAlgorithm, EntryCategory, SlotType
from sap.infrastructure.cloud import GoogleDriveSyncAdapter
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper, SecretRedactionFilter
from sap.platform.ipc import SingleInstanceBridge
from sap.presentation.i18n import Translator
from sap.presentation.views.create_vault_dialog import CreateVaultDialog
from sap.presentation.views.generator_dialog import GeneratorDialog
from sap.presentation.views.recovery_dialog import RecoveryDialog
from sap.presentation.views.settings_dialog import SettingsDialog


class _InMemoryQuickUnlockPort(QuickUnlockPort):
    """Stateful in-memory QuickUnlockPort for testing full DPAPI enrollment & revocation."""

    def __init__(self) -> None:
        self._store: dict[str, bytes] = {}

    def is_available(self) -> bool:
        return True

    def has_secret(self, vault_id: str) -> bool:
        return vault_id in self._store

    def protect_secret(self, vault_id: str, secret: bytes | bytearray) -> None:
        self._store[vault_id] = bytes(secret)

    def unprotect_secret(self, vault_id: str) -> bytearray:
        if vault_id not in self._store:
            raise StorageError("Not enrolled")
        return bytearray(self._store[vault_id])

    def delete_secret(self, vault_id: str) -> None:
        self._store.pop(vault_id, None)


class _FailingQuickUnlockPort(QuickUnlockPort):
    """Fake QuickUnlockPort whose protect_secret raises to verify atomic rollback."""

    def is_available(self) -> bool:
        return True

    def has_secret(self, vault_id: str) -> bool:
        return False

    def protect_secret(self, vault_id: str, secret: bytes | bytearray) -> None:
        raise StorageError("Simulated DPAPI failure")

    def unprotect_secret(self, vault_id: str) -> bytearray:
        raise StorageError("Not enrolled")

    def delete_secret(self, vault_id: str) -> None:
        return None


def test_generator_dialog_copy_routes_through_smart_auto_clear_and_reject_clears(
    qtbot: QtBot,
) -> None:
    """Copying from GeneratorDialog invokes on_copy_secret callback; reject scrubs UI."""
    translator = Translator("en")
    clipboard = ClipboardService(InMemoryClipboardAdapter())
    copied: list[str] = []

    dlg = GeneratorDialog(
        translator,
        clipboard,
        on_copy_secret=copied.append,
    )
    qtbot.addWidget(dlg)
    dlg.show()

    dlg.copy_btn.click()
    assert len(copied) == 1
    assert copied[0] == dlg.result_edit.text()

    dlg.selected_password = copied[0]
    dlg.reject()
    assert dlg.selected_password == ""
    assert dlg.result_edit.text() == ""


def test_create_vault_and_recovery_dialog_reject_scrubs_unclaimed_session(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Canceling CreateVaultDialog or RecoveryDialog locks and zeros uncompleted DEK."""
    translator = Translator("en")
    clipboard = ClipboardService(InMemoryClipboardAdapter())
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())

    master_pw = "AuditStrong#Vault2026!"
    created = auth.create_vault(tmp_path / "cancel_create.vault", master_pw)

    create_dlg = CreateVaultDialog(translator, auth, clipboard)
    qtbot.addWidget(create_dlg)
    create_dlg.pw_field.set_text("TempPass#123456")
    create_dlg.confirm_field.set_text("TempPass#123456")
    create_dlg._on_created(created)
    assert not created.session.is_locked
    dek_buf = created.session._dek
    create_dlg.reject()
    assert created.session.is_locked
    assert create_dlg.created_result is None
    assert all(b == 0 for b in dek_buf)
    assert create_dlg.pw_field.text() == ""
    assert create_dlg.rec_key_edit.text() == ""

    # RecoveryDialog: unlock with recovery key, then reject before finishing reset
    created2 = auth.create_vault(tmp_path / "cancel_recovery.vault", master_pw)
    recovery_key = created2.recovery_key
    auth.lock(created2.session)

    recovered = auth.unlock_with_recovery_key(tmp_path / "cancel_recovery.vault", recovery_key)
    rec_dlg = RecoveryDialog(translator, auth, clipboard)
    qtbot.addWidget(rec_dlg)
    rec_dlg._on_verified(recovered)
    rec_dlg.new_pw_field.set_text("AnotherPass#123456")
    rec_dlg.confirm_pw_field.set_text("AnotherPass#123456")
    rec_dek_buf = recovered._dek
    rec_dlg.reject()

    assert recovered.is_locked
    assert rec_dlg.recovered_session is None
    assert all(b == 0 for b in rec_dek_buf)
    assert rec_dlg.new_pw_field.text() == ""
    repo.close()


def test_auth_rollback_safety_and_atomic_dek_rotation_slot_revocation(
    tmp_path: Path,
) -> None:
    """Failed replace_all_crypto preserves memory; DEK rotation revokes sensitive re-auth."""
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    vault_path = tmp_path / "rollback.vault"
    master_pw = "RollbackTest#Strong2026!"

    created = auth.create_vault(vault_path, master_pw)
    session = created.session
    entry_svc = EntryService(repo)
    entry = entry_svc.create_entry(
        session,
        title="GitHub",
        category=EntryCategory.WORK,
        username="dev@example.com",
        password="GhSecret#Password1",
    )

    try:
        orig_ver = entry.record_version
        orig_cipher = entry.cipher_id

        # enable_quick_unlock must delete QUICK_UNLOCK DB slot if OS DPAPI write fails
        with pytest.raises(StorageError):
            auth.enable_quick_unlock(session, _FailingQuickUnlockPort(), master_pw)
        assert repo.get_key_slot(SlotType.QUICK_UNLOCK) is None

        # Failed switch_default_cipher(reencrypt_all=True) must NOT mutate in-memory entries
        def _boom(*_args: object, **_kwargs: object) -> None:
            raise StorageError("Simulated DB transaction failure")

        with (
            patch.object(repo, "replace_all_crypto", side_effect=_boom),
            pytest.raises(StorageError),
        ):
            auth.switch_default_cipher(
                session,
                CipherAlgorithm.CHACHA20_POLY1305,
                reencrypt_all=True,
            )
        live_entry = entry_svc.get_entry(session, entry.entry_id)
        assert live_entry is not None
        assert live_entry.record_version == orig_ver
        assert live_entry.cipher_id == orig_cipher
        assert session.meta.default_cipher_id == CipherAlgorithm.AES_256_GCM

        # Failed change_master_password(rotate_dek=True) must also preserve in-memory entries
        with (
            patch.object(repo, "replace_all_crypto", side_effect=_boom),
            pytest.raises(StorageError),
        ):
            auth.change_master_password(
                session,
                master_pw,
                "NewRotated#Strong2026!",
                rotate_dek=True,
            )
        live_after_fail = entry_svc.get_entry(session, entry.entry_id)
        assert live_after_fail is not None
        assert live_after_fail.record_version == orig_ver

        # Deleting PASSWORD slot in replace_all_crypto is rejected
        with pytest.raises(StorageError, match="Cannot delete the primary password key slot"):
            repo.replace_all_crypto(
                CipherAlgorithm.AES_256_GCM,
                created.session.meta.updated_at,
                [],
                [],
                delete_slot_types=(SlotType.PASSWORD,),
            )

        # Enroll DPAPI Quick Unlock, re-unlock via DPAPI, re-auth, then rotate DEK atomically
        quick_port = _InMemoryQuickUnlockPort()
        auth.enable_quick_unlock(session, quick_port, master_pw)
        assert auth.has_quick_unlock_slot() is True
        auth.lock(session)

        session = auth.unlock_with_quick_unlock(vault_path, quick_port)
        assert session.requires_sensitive_reauth() is True
        auth.reauthenticate_sensitive_session(session, master_pw)
        assert session.requires_sensitive_reauth() is False

        new_pw = "AfterRotate#Strong2026!"
        new_recovery = auth.change_master_password(
            session,
            master_pw,
            new_pw,
            rotate_dek=True,
            quick_port=quick_port,
        )
        assert new_recovery is not None
        assert auth.has_quick_unlock_slot() is False
        assert quick_port.has_secret(session.vault_id) is False
        assert session.requires_sensitive_reauth() is True
        rotated_entry = entry_svc.get_entry(session, entry.entry_id)
        assert rotated_entry is not None
        assert rotated_entry.record_version == orig_ver + 1
    finally:
        auth.lock(session)


def test_backup_excel_keyfile_2fa_and_xml_control_char_sanitization(tmp_path: Path) -> None:
    """Excel export supports Keyfile 2FA, requires >=8 chars, strips XML ctrl chars cleanly."""
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    exporter = MsOffCryptoExcelExporter()
    backup = BackupService(repo, auth, exporter)

    master_pw = "ExcelAudit#Master2026!"
    keyfile_bytes = b"sap-excel-keyfile-secret-bytes-0123"
    created = auth.create_vault(tmp_path / "excel_kf.vault", master_pw)
    session = created.session

    try:
        auth.enable_keyfile_2fa(session, master_pw, keyfile_bytes)
        entry_svc = EntryService(repo)
        entry_svc.create_entry(
            session,
            title="Ctrl\x00\x07\x1f Title",
            category=EntryCategory.WORK,
            username="alice",
            password="=FormulaLookalike#99!",
            notes="Note\x0b\x0cOk\nLine2",
        )

        out_xlsx = tmp_path / "out.xlsx"
        with pytest.raises(ExportError):
            backup.export_protected_excel(
                session,
                master_pw,
                "",
                out_xlsx,
                keyfile_bytes=keyfile_bytes,
            )

        with pytest.raises(InvalidCredentialsError):
            backup.export_protected_excel(session, master_pw, "ExportStrong#2026", out_xlsx)

        written = backup.export_protected_excel(
            session,
            master_pw,
            "ExportStrong#2026",
            out_xlsx,
            keyfile_bytes=keyfile_bytes,
        )
        assert written.is_file()

        decrypted_stream = io.BytesIO()
        with written.open("rb") as fh:
            ooxml = OOXMLFile(fh)
            ooxml.load_key(password="ExportStrong#2026", verify_password=True)
            ooxml.decrypt(decrypted_stream, verify_integrity=True)
        decrypted_stream.seek(0)
        wb = load_workbook(decrypted_stream, read_only=True)
        ws = wb["SAP Vault"]
        rows = list(ws.iter_rows(values_only=True))
        wb.close()

        assert rows[1][1] == "Ctrl Title"
        assert rows[1][5] == "=FormulaLookalike#99!"
        assert rows[1][7] == "NoteOk\nLine2"

        # ExportError from exporter failure must never leak the password
        with (
            patch("msoffcrypto.format.ooxml.OOXMLFile", side_effect=OSError("fail")),
            pytest.raises(ExportError) as exc_info,
        ):
            exporter.export_encrypted(
                session.list_entries(),
                out_xlsx,
                "SuperSecretExportPw!",
            )
        assert "SuperSecretExportPw!" not in str(exc_info.value)
    finally:
        auth.lock(session)


def test_gdrive_escaping_url_validation_and_redaction_filter(tmp_path: Path) -> None:
    """GoogleDriveSyncAdapter escapes queries/file_id & rejects unsafe URLs; logs redact secrets."""
    adapter = GoogleDriveSyncAdapter("tok-abc")
    with pytest.raises(StorageError):
        adapter._validate_request_url("file:///C:/secrets.txt")
    with pytest.raises(StorageError):
        adapter._validate_request_url("http://evil.example.com/upload")
    adapter._validate_request_url("https://www.googleapis.com/drive/v3/files")
    adapter._validate_request_url("http://127.0.0.1:8080/oauth")

    seen_urls: list[str] = []

    def _fake_request(
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        content_type: str | None = None,
    ) -> bytes:
        seen_urls.append(url)
        return b'{"files": []}'

    adapter._request_bytes = _fake_request  # type: ignore[method-assign]
    adapter.list_remote_versions(vault_name="my\\vault'name")
    assert "my%5C%5Cvault%5C%27name" in seen_urls[-1]

    captured_download_urls: list[str] = []

    def _capture_dl(
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        content_type: str | None = None,
    ) -> bytes:
        captured_download_urls.append(url)
        return b"vault-payload"

    adapter._request_bytes = _capture_dl  # type: ignore[method-assign]
    target = tmp_path / "dl_out.vault"
    adapter.download_vault("id?alt=other&x=1", target)
    assert "id%3Falt%3Dother%26x%3D1" in captured_download_urls[0]
    assert target.read_bytes() == b"vault-payload"

    # SecretRedactionFilter redacts newly added keys
    filt = SecretRedactionFilter()
    rec = logging.LogRecord(
        "sap.test",
        logging.INFO,
        __file__,
        1,
        "Auth event key=%s",
        (),
        None,
    )
    rec.__dict__["totp_secret"] = "JBSWY3DPEHPK3PXP"
    rec.__dict__["access_token"] = "ya29.secret"
    rec.__dict__["quick_secret"] = "dpapi-raw"
    assert filt.filter(rec) is True
    assert rec.__dict__["totp_secret"] == "[REDACTED]"
    assert rec.__dict__["access_token"] == "[REDACTED]"
    assert rec.__dict__["quick_secret"] == "[REDACTED]"


def test_settings_dialog_scrubber_and_ipc_hardening(
    qtbot: QtBot,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SettingsDialog clears password inputs on reject and passes keyfile prompt for Excel."""
    translator = Translator("en")
    settings_svc = SettingsService(tmp_path / "settings.json")
    settings = AppSettings()
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    backup = BackupService(repo, auth, MsOffCryptoExcelExporter())

    dlg = SettingsDialog(translator, settings_svc, settings, auth, backup, session=None)
    qtbot.addWidget(dlg)
    dlg.cur_pw_field.set_text("TypedCurrentPw!123")
    dlg.new_pw_field.set_text("TypedNewPw!123")
    dlg.reject()
    assert dlg.cur_pw_field.text() == ""
    assert dlg.new_pw_field.text() == ""

    # Test Excel keyfile 2FA prompt abort cleanly when keyfile chooser is cancelled
    created = auth.create_vault(tmp_path / "dlg_kf.vault", "DialogMaster#2026!")
    kf = tmp_path / "test.key"
    kf.write_bytes(b"my-keyfile-secret-bytes-0123456789ab")
    try:
        auth.enable_keyfile_2fa(created.session, "DialogMaster#2026!", kf.read_bytes())
        dlg2 = SettingsDialog(
            translator,
            settings_svc,
            settings,
            auth,
            backup,
            session=created.session,
        )
        qtbot.addWidget(dlg2)
        monkeypatch.setattr(
            QMessageBox,
            "exec",
            lambda _self: QMessageBox.StandardButton.Yes,
        )
        monkeypatch.setattr(
            QInputDialog,
            "getText",
            lambda *_a, **_kw: ("DialogMaster#2026!", True),
        )
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a, **_kw: ("", ""))
        dlg2._on_export_excel()
        assert not (tmp_path / "export.xlsx").exists()
    finally:
        auth.lock(created.session)

    # IPC rejects out-of-range port & cleans stale file
    ipc_file = tmp_path / "run" / "ipc.json"
    ipc_file.parent.mkdir(parents=True, exist_ok=True)
    ipc_file.write_text(json.dumps({"port": 70000, "token": "abc"}), encoding="utf-8")
    bridge = SingleInstanceBridge(ipc_path=ipc_file)
    assert bridge.try_send_to_existing(app_id="notepad") is False
    assert not ipc_file.exists()
