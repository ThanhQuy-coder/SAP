"""Vault page boundaries must preserve lock cleanup and command authorization."""

from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QMessageBox
from pytestqt.qtbot import QtBot

from sap.application import (
    AppSettings,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
)
from sap.core.exceptions import ClipboardError
from sap.core.models import EntryCategory
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper
from sap.platform.vault_module import VaultModule
from sap.presentation.i18n import Translator
from sap.presentation.views.main_vault_view import MainVaultView
from sap.presentation.views.settings_dialog import SettingsDialog


def test_lock_during_settings_with_busy_clipboard_and_late_results(
    qtbot: QtBot, tmp_path: Path
) -> None:
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    session = auth.create_vault(tmp_path / "phase3.vault", "Phase-Three-Settings-2026!").session
    entries = EntryService(repo)
    entries.create_entry(
        session, title="Sample", category=EntryCategory.WEB, password="sample", notes="private"
    )
    adapter = InMemoryClipboardAdapter()
    clipboard = ClipboardService(adapter)
    settings = AppSettings()
    service = SettingsService(tmp_path / "settings.json")
    translator = Translator("en")
    backup = BackupService(repo)
    module = VaultModule(
        translator=translator,
        settings_service=service,
        settings=settings,
        auth_service=auth,
        entry_service=entries,
        clipboard_service=clipboard,
        backup_service=backup,
        session_monitor=Mock(),
    )
    qtbot.addWidget(module)
    module._on_vault_unlocked(session)
    view = module.vault_view
    assert view.table.rowCount() == 1
    assert view.detail_notes_val.toPlainText() == "private"
    dialog = SettingsDialog(
        translator, service, settings, auth, backup, session=session, parent=module
    )
    dialog.tabs.setCurrentWidget(dialog.sec_tab)
    dialog.cur_pw_field.set_text("temporary")
    dialog.new_pw_field.set_text("new temporary")
    dialog._set_busy(True)
    view.copy_pw_btn.click()
    assert clipboard.has_pending_secret
    with patch.object(adapter, "clear", side_effect=ClipboardError("busy")):
        QTimer.singleShot(0, module.lock_vault)
        assert module._track_and_exec_dialog(dialog) == QDialog.DialogCode.Rejected
    assert session.is_locked and module.session is None
    assert not module._open_dialogs
    assert dialog.cur_pw_field.text() == dialog.new_pw_field.text() == ""
    assert view.table.rowCount() == 0
    assert view.detail_pw_field.text() == view.detail_notes_val.toPlainText() == ""
    assert module._clipboard_timer.isActive()
    adapter.set_secret_text("unrelated")
    module._on_clipboard_tick()
    assert adapter.read_text() == "unrelated"
    assert not clipboard.has_pending_secret
    with (
        patch.object(QMessageBox, "information") as info,
        patch.object(dialog.export_toast, "show_export_success") as toast,
    ):
        dialog._on_pw_changed("stale")
        dialog._on_reencrypt_done(None)
        dialog._on_keyfile_updated(enabled=True)
        dialog._notify_export_done("settings.export_vault_done", tmp_path / "backup.vault")
        info.assert_not_called()
        toast.assert_not_called()
    assert not dialog.reencrypt_btn.isEnabled()
    module.shutdown()


def test_lock_while_confirming_trash_cancels_command(qtbot: QtBot, tmp_path: Path) -> None:
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    session = auth.create_vault(tmp_path / "commands.vault", "Phase-Three-Commands-2026!").session
    entries = EntryService(repo)
    entries.create_entry(session, title="Example", category=EntryCategory.WEB, password="sample")

    def lock_during_prompt(_prompt: str) -> bool:
        auth.lock(session)
        view.set_session(None)
        return True

    view = MainVaultView(Translator("en"), entries, verify_action_cb=lock_during_prompt)
    qtbot.addWidget(view)
    view.set_session(session)
    with patch.object(entries, "soft_delete_entry") as delete:
        view.trash_btn.click()
        delete.assert_not_called()
    assert session.is_locked
    assert view.table.rowCount() == 0
