"""Integration tests verifying M11 multi-app extensibility and Settings controls."""

from __future__ import annotations

from pathlib import Path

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
from sap.apps.notepad.presentation import NotepadModule
from sap.apps.scratchpad.presentation import ScratchpadModule
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper, Win32SessionMonitor
from sap.platform import MainShellWindow
from sap.platform.vault_module import VaultModule
from sap.platform.win32_assoc import InMemoryRegistryBackend, is_open_with_registered
from sap.presentation.i18n import Translator
from sap.presentation.views import SettingsDialog


def test_shell_hosts_third_module_cleanly_and_toggles_visibility(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """ScratchpadModule plugs into MainShellWindow with 0 edits to Notepad or Vault."""
    settings_svc = SettingsService(tmp_path / "settings.json")
    settings = AppSettings(
        language="en",
        theme="dark",
        platform=PlatformSettings(
            startup_module="notepad",
            enabled_modules=["notepad", "vault", "scratchpad"],
        ),
    )
    settings_svc.save(settings)
    translator = Translator("en")

    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries = EntryService(repo)
    backup = BackupService(repo, auth, MsOffCryptoExcelExporter())
    clipboard = ClipboardService(InMemoryClipboardAdapter())

    shell = MainShellWindow(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
    )
    notepad = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "notepad",
        parent=shell,
    )
    vault = VaultModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        auth_service=auth,
        entry_service=entries,
        clipboard_service=clipboard,
        backup_service=backup,
        session_monitor=Win32SessionMonitor(),
        parent=shell,
    )
    scratchpad = ScratchpadModule(
        translator=translator,
        settings=settings,
        parent=shell,
    )

    shell.register_module(notepad)
    shell.register_module(vault)
    shell.register_module(scratchpad)
    shell.activate_initial_module()
    qtbot.addWidget(shell)
    shell.show()

    assert shell.registry.module_ids() == ["notepad", "vault", "scratchpad"]
    assert shell.active_module_id == "notepad"

    shell.activate_module("scratchpad")
    assert shell.active_module_id == "scratchpad"
    scratchpad.input_edit.setPlainText('{"b":2,"a":1}')
    scratchpad.json_fmt_btn.click()
    assert '  "b": 2,' in scratchpad.output_edit.toPlainText()

    # Disabling Scratchpad via Settings falls back gracefully without touching Notepad/Vault
    disabled_settings = AppSettings(
        language="en",
        theme="dark",
        platform=PlatformSettings(
            startup_module="notepad",
            enabled_modules=["notepad", "vault"],
        ),
    )
    shell.apply_settings(disabled_settings)
    assert shell.active_module_id == "notepad"
    assert not shell._rail_slots["scratchpad"].isVisible()
    assert not any(a.action_id.startswith("scratchpad.") for a in shell._collect_command_actions())
    shell.close()


def test_settings_dialog_toggles_scratchpad_and_open_with_backend(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """SettingsDialog toggles Scratchpad module and Windows HKCU Open-With opt-in."""
    settings_svc = SettingsService(tmp_path / "settings.json")
    settings = settings_svc.load()
    translator = Translator("en")
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    backup = BackupService(repo, auth, MsOffCryptoExcelExporter())
    reg_backend = InMemoryRegistryBackend()

    dlg = SettingsDialog(
        translator=translator,
        settings_service=settings_svc,
        current_settings=settings,
        auth_service=auth,
        backup_service=backup,
        registry_backend=reg_backend,
    )
    qtbot.addWidget(dlg)

    assert dlg.enable_scratchpad_chk.isChecked()
    dlg.open_with_register_btn.click()
    assert is_open_with_registered(backend=reg_backend)
    dlg.open_with_unregister_btn.click()
    assert not is_open_with_registered(backend=reg_backend)

    dlg.enable_scratchpad_chk.setChecked(False)
    dlg.save_btn.click()
    reloaded = settings_svc.load()
    assert "scratchpad" not in reloaded.platform.enabled_modules
