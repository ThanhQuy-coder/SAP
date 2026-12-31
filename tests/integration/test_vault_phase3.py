"""Vault page boundaries must preserve lock cleanup and command authorization."""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest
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
from sap.apps.vault.presentation.views.create_vault_dialog import CreateVaultDialog
from sap.apps.vault.presentation.views.recovery_dialog import RecoveryDialog
from sap.core.exceptions import ClipboardError
from sap.core.models import EntryCategory
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper
from sap.platform.vault_module import VaultModule
from sap.presentation.i18n import Translator
from sap.presentation.views.main_vault_view import MainVaultView
from sap.presentation.views.settings_dialog import SettingsDialog
from sap.presentation.workers import WorkerRunnable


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


@pytest.fixture
def vault_ui(qtbot: QtBot, tmp_path: Path) -> VaultModule:
    repo = SqliteVaultRepository()
    module = VaultModule(
        translator=Translator("en"),
        settings_service=SettingsService(tmp_path / "settings.json"),
        settings=AppSettings(),
        auth_service=AuthService(repo, wiper=CtypesMemoryWiper()),
        entry_service=EntryService(repo),
        clipboard_service=ClipboardService(InMemoryClipboardAdapter()),
        backup_service=BackupService(repo),
        session_monitor=Mock(),
    )
    qtbot.addWidget(module)
    return module


def test_late_unlock_is_revoked(vault_ui: VaultModule, tmp_path: Path) -> None:
    path = tmp_path / "late.vault"
    path.touch()
    view = vault_ui.unlock_view
    with (
        patch.object(vault_ui._auth, "is_keyfile_required_for_path", return_value=False),
        patch("sap.apps.vault.presentation.views.unlock_view.run_in_background") as run,
    ):
        view.path_edit.setText(str(path))
        view._on_unlock()
        vault_ui.lock_vault()
        view._on_unlock()
        run.assert_called_once()
        path.unlink()
        session = vault_ui._auth.create_vault(path, "Phase-Three-Settings-2026!").session
        run.call_args.kwargs["on_success"](session)
    assert session.is_locked and not vault_ui.is_unlocked
    assert view.unlock_btn.isEnabled() and view._worker is None


@pytest.mark.parametrize("create", [True, False])
@pytest.mark.parametrize("late", [True, False])
def test_lock_revokes_pending_dialog(
    vault_ui: VaultModule, tmp_path: Path, create: bool, late: bool
) -> None:
    result = vault_ui._auth.create_vault(tmp_path / "pending.vault", "Phase-Three-Settings-2026!")
    view = vault_ui.unlock_view
    cls = CreateVaultDialog if create else RecoveryDialog
    dlg = cls(view._translator, view._auth, view._clipboard, parent=view)

    def deliver() -> None:
        if isinstance(dlg, CreateVaultDialog):
            dlg._on_created(result)
        else:
            dlg._on_verified(result.session)

    if late:
        dlg._worker = Mock()
    else:
        deliver()
    QTimer.singleShot(0, vault_ui.lock_vault)
    assert view._exec_dialog(dlg) == QDialog.DialogCode.Rejected
    if late:
        assert not view.unlock_btn.isEnabled()
        deliver()
    assert result.session.is_locked and view.unlock_btn.isEnabled()
    if isinstance(dlg, CreateVaultDialog):
        assert dlg.created_result is None and not dlg.rec_key_edit.text()
    else:
        dlg._on_reset_done("obsolete")
        assert dlg.recovered_session is None and not dlg.new_rec_key_edit.text()


@pytest.mark.parametrize("fail", [True, False])
def test_worker_releases_inputs(fail: bool) -> None:
    worker = WorkerRunnable(Mock(side_effect=ValueError if fail else None), "sample", key="sample")
    worker.run()
    assert worker._fn is None and not worker._args and not worker._kwargs


def test_settings_failure_preserves_idle_lock(vault_ui: VaultModule, tmp_path: Path) -> None:
    session = vault_ui._auth.create_vault(
        tmp_path / "recent.vault", "Phase-Three-Settings-2026!"
    ).session
    with patch.object(vault_ui._settings_svc, "save", side_effect=OSError):
        vault_ui._on_vault_unlocked(session)
    assert vault_ui.is_unlocked and vault_ui._idle_timer.isActive()
    assert vault_ui.stack.currentWidget() is vault_ui.vault_view
    vault_ui.lock_vault()
    assert session.is_locked
