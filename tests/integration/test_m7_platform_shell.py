"""Integration tests for M7 Multi-App Shell, ModuleRegistry, Command Palette, and Lock Isolation."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QVBoxLayout, QWidget
from pytestqt.qtbot import QtBot

from sap.application import (
    AppSettings,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    PlatformSettings,
    SettingsService,
)
from sap.core.models import EntryCategory
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper, Win32SessionMonitor
from sap.platform import (
    CommandAction,
    CommandPaletteDialog,
    MainShellWindow,
    ModuleBadge,
    ModuleRegistry,
)
from sap.platform.vault_module import VaultModule
from sap.presentation.i18n import Translator


class _DummyWorkModule(QWidget):
    """Minimal AppModulePort double simulating an independent workspace editor."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.editor = QPlainTextEdit(self)
        self.editor.setPlainText("Unsaved quarterly plan notes\n- [ ] Ship M7")
        layout = QVBoxLayout(self)
        layout.addWidget(self.editor)
        self.activated_count = 0
        self.deactivated_count = 0
        self.last_theme = "dark"
        self.last_language = "vi"
        self.custom_command_ran = False

    @property
    def module_id(self) -> str:
        return "notepad"

    @property
    def title_key(self) -> str:
        return "platform.module_notepad"

    @property
    def icon_name(self) -> str:
        return "file_text"

    def widget(self) -> QWidget:
        return self

    def on_activate(self) -> None:
        self.activated_count += 1
        self.editor.setFocus()

    def on_deactivate(self) -> None:
        self.deactivated_count += 1

    def on_theme_changed(self, theme_name: str) -> None:
        self.last_theme = theme_name

    def on_language_changed(self, language: str) -> None:
        self.last_language = language

    def on_settings_updated(self, settings: AppSettings) -> None:
        self.last_theme = settings.theme
        self.last_language = settings.language

    def command_actions(self) -> list[CommandAction]:
        def _run() -> None:
            self.custom_command_ran = True

        return [
            CommandAction(
                action_id="dummy.ping",
                title="Notepad: Ping Workspace",
                callback=_run,
                category="Notepad",
            )
        ]

    def badge_state(self) -> ModuleBadge | None:
        return None

    def can_close(self) -> bool:
        return True

    def shutdown(self) -> None:
        pass


def test_module_registry_enforces_unique_ids() -> None:
    """ModuleRegistry preserves registration order and rejects duplicate module IDs."""
    registry = ModuleRegistry()
    mod_a = _DummyWorkModule()
    registry.register(mod_a)

    assert registry.module_ids() == ["notepad"]
    assert registry.get("notepad") is mod_a
    assert registry.get("missing") is None

    with pytest.raises(ValueError, match="Duplicate module_id"):
        registry.register(_DummyWorkModule())


def test_shell_isolates_vault_lock_from_active_work_module(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Locking Vault via Ctrl+Alt+L or idle clears DEK without disturbing Notepad buffer."""
    vault_path = tmp_path / "shell_iso.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries_svc = EntryService(repo)
    clipboard_svc = ClipboardService(InMemoryClipboardAdapter())
    backup_svc = BackupService(repo, auth, MsOffCryptoExcelExporter())
    settings_svc = SettingsService(tmp_path / "config" / "settings.json")
    translator = Translator("vi")
    session_mon = Win32SessionMonitor()

    master_pw = "Alpine-Cedar-Platform-2026!"
    created = auth.create_vault(vault_path, master_pw)
    entries_svc.create_entry(
        created.session,
        title="Platform Key",
        category=EntryCategory.WORK,
        username="ops@sap.local",
        password="VaultSecretValue#77",
    )
    auth.lock(created.session)

    settings = AppSettings(
        language="vi",
        theme="dark",
        platform=PlatformSettings(startup_module="notepad", last_active_module="notepad"),
    )
    settings_svc.save(settings)

    shell = MainShellWindow(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
    )
    qtbot.addWidget(shell)

    dummy_notepad = _DummyWorkModule(shell)
    vault_mod = VaultModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        auth_service=auth,
        entry_service=entries_svc,
        clipboard_service=clipboard_svc,
        backup_service=backup_svc,
        session_monitor=session_mon,
        parent=shell,
    )
    shell.register_module(dummy_notepad)
    shell.register_module(vault_mod)
    shell.activate_initial_module()
    shell.show()
    QApplication.processEvents()

    try:
        assert shell.active_module_id == "notepad"
        assert dummy_notepad.activated_count == 1
        assert vault_mod.badge_state().tone == "locked"

        # Switch to Vault, unlock, verify badge flips to unlocked
        shell.activate_module("vault")
        assert shell.active_module_id == "vault"
        vault_mod.unlock_view.path_edit.setText(str(vault_path))
        vault_mod.unlock_view.pw_field.set_text(master_pw)
        vault_mod.unlock_view.unlock_btn.click()

        qtbot.waitUntil(lambda: vault_mod.is_unlocked, timeout=5000)
        assert vault_mod.session is not None
        dek_ref = vault_mod.session.require_dek()
        assert vault_mod.badge_state().tone == "unlocked"

        # Switch back to Notepad and simulate user typing in Notepad
        shell.activate_module("notepad")
        assert shell.active_module_id == "notepad"
        dummy_notepad.editor.insertPlainText("\nLine typed while Vault unlocked")
        expected_text = dummy_notepad.editor.toPlainText()

        # Emergency Vault lock (Ctrl+Alt+L / lock_vault_emergency) must NOT disturb Notepad!
        shell.lock_vault_emergency()
        assert vault_mod.is_unlocked is False
        assert dek_ref == bytearray(len(dek_ref))
        assert vault_mod.stack.currentWidget() is vault_mod.unlock_view
        assert vault_mod.badge_state().tone == "locked"
        assert shell.active_module_id == "notepad"
        assert dummy_notepad.editor.toPlainText() == expected_text

        # Theme & Language propagation reaches every registered module
        shell.apply_theme("light")
        assert dummy_notepad.last_theme == "light"
        shell.apply_language("en")
        assert dummy_notepad.last_language == "en"

        # Command Palette filters and executes module commands cleanly
        actions = shell._collect_command_actions()
        palette = CommandPaletteDialog(translator, actions, parent=shell)
        qtbot.addWidget(palette)
        palette.search_edit.setText("Ping Workspace")
        QApplication.processEvents()
        assert palette.list_widget.count() == 1
        palette._execute_current()
        assert palette.selected_action is not None
        palette.selected_action.callback()
        assert dummy_notepad.custom_command_ran is True

        # Scoped Vault shortcuts must NOT fire when focus is inside Notepad
        dummy_notepad.editor.setFocus()
        QApplication.processEvents()
        assert (
            vault_mod.vault_view._sc_search.context()
            == Qt.ShortcutContext.WidgetWithChildrenShortcut
        )
    finally:
        shell.close()
