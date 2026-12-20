"""Regression security tests for SAP Vault security audit fixes."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
from pytestqt.qtbot import QtBot

from sap.application import (
    AppSettings,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
    write_generated_keyfile,
)
from sap.core.exceptions import StorageError
from sap.core.models import CipherAlgorithm, EntryCategory, SlotType
from sap.infrastructure.cloud import GoogleDriveSyncAdapter
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper, SecretRedactionFilter
from sap.platform.ipc import SingleInstanceBridge
from sap.presentation.i18n import Translator
from sap.presentation.views.create_vault_dialog import CreateVaultDialog
from sap.presentation.views.generator_dialog import GeneratorDialog
from sap.presentation.views.recovery_dialog import RecoveryDialog
from sap.presentation.views.settings_dialog import SettingsDialog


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


def test_auth_rollback_safety_and_atomic_dek_rotation(
    tmp_path: Path,
) -> None:
    """Failed replace_all_crypto preserves memory; DEK rotation updates cleanly."""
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

        new_pw = "AfterRotate#Strong2026!"
        new_recovery = auth.change_master_password(
            session,
            master_pw,
            new_pw,
            rotate_dek=True,
        )
        assert new_recovery is not None
        rotated_entry = entry_svc.get_entry(session, entry.entry_id)
        assert rotated_entry is not None
        assert rotated_entry.record_version == orig_ver + 1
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

    # SecretRedactionFilter redacts sensitive keys (including legacy keys for defense in depth)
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


def test_settings_dialog_scrubber_keyfile_ui_and_ipc_hardening(
    qtbot: QtBot,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SettingsDialog scrubs passwords, manages Keyfile 2FA cleanly, and IPC validates port."""
    translator = Translator("en")
    settings_svc = SettingsService(tmp_path / "settings.json")
    settings = AppSettings()
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    backup = BackupService(repo)

    dlg = SettingsDialog(translator, settings_svc, settings, auth, backup, session=None)
    qtbot.addWidget(dlg)
    dlg.cur_pw_field.set_text("TypedCurrentPw!123")
    dlg.new_pw_field.set_text("TypedNewPw!123")
    dlg.reject()
    assert dlg.cur_pw_field.text() == ""
    assert dlg.new_pw_field.text() == ""

    # Generate, enable, cancel-password-change, and disable Keyfile 2FA via SettingsDialog
    kf_path = tmp_path / "settings_test.key"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_kw: (str(kf_path), ""))
    dlg._on_generate_keyfile()
    assert kf_path.is_file()
    assert len(kf_path.read_bytes()) == 64

    created = auth.create_vault(tmp_path / "dlg_kf.vault", "DialogMaster#2026!")
    try:
        dlg2 = SettingsDialog(
            translator,
            settings_svc,
            settings,
            auth,
            backup,
            session=created.session,
        )
        qtbot.addWidget(dlg2)
        assert dlg2.enable_keyfile_btn.isEnabled() is True
        assert dlg2.disable_keyfile_btn.isEnabled() is False

        monkeypatch.setattr(QMessageBox, "exec", lambda _self: QMessageBox.StandardButton.Yes)
        monkeypatch.setattr(
            QMessageBox, "information", lambda *_a, **_kw: QMessageBox.StandardButton.Ok
        )
        monkeypatch.setattr(
            QInputDialog,
            "getText",
            lambda *_a, **_kw: ("DialogMaster#2026!", True),
        )
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a, **_kw: (str(kf_path), ""))
        dlg2._on_enable_keyfile()
        qtbot.waitUntil(
            lambda: auth.is_keyfile_enabled() and dlg2.disable_keyfile_btn.isEnabled(),
            timeout=5000,
        )
        assert dlg2.enable_keyfile_btn.isEnabled() is False

        # Disable Keyfile 2FA via UI
        dlg2._on_disable_keyfile()
        qtbot.waitUntil(
            lambda: (not auth.is_keyfile_enabled()) and dlg2.enable_keyfile_btn.isEnabled(),
            timeout=5000,
        )
        assert dlg2.disable_keyfile_btn.isEnabled() is False
    finally:
        auth.lock(created.session)

    # Confirm write_generated_keyfile works standalone too
    extra_kf = write_generated_keyfile(tmp_path / "extra.key")
    assert extra_kf.is_file()

    # IPC rejects out-of-range port & cleans stale file
    ipc_file = tmp_path / "run" / "ipc.json"
    ipc_file.parent.mkdir(parents=True, exist_ok=True)
    ipc_file.write_text(json.dumps({"port": 70000, "token": "abc"}), encoding="utf-8")
    bridge = SingleInstanceBridge(ipc_path=ipc_file)
    assert bridge.try_send_to_existing(app_id="notepad") is False
    assert not ipc_file.exists()
