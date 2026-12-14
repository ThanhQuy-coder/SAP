"""Integration tests verifying modern Notion/Obsidian UI/UX upgrades for SAP Notepad."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication, QPushButton, QTabBar
from pytestqt.qtbot import QtBot

from sap.application import (
    AppSettings,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
)
from sap.apps.notepad.presentation import NotepadModule
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper, Win32SessionMonitor
from sap.platform import MainShellWindow
from sap.platform.vault_module import VaultModule
from sap.presentation.i18n import Translator


def test_notepad_empty_state_notes_cards_saving_indicator_and_zen_toggle(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Verify Empty State, Note Cards filter, tree filter, Saving/Saved pill, and Zen toggle."""
    ws_dir = tmp_path / "workspace"
    ws_dir.mkdir()
    md_path = ws_dir / "roadmap.md"
    md_path.write_text("# Sprint Goals\nShip Notion-grade UX\n", encoding="utf-8")
    txt_path = ws_dir / "scratch.txt"
    txt_path.write_text("Quick plain memo\n", encoding="utf-8")

    settings_svc = SettingsService(tmp_path / "config" / "settings.json")
    settings = AppSettings(language="vi", theme="dark")
    settings_svc.save(settings)
    translator = Translator("vi")

    mod = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "sessions",
    )
    qtbot.addWidget(mod)
    mod.show()
    QApplication.processEvents()

    try:
        view = mod.workspace_view

        # Open files and verify Note Cards + filters inside Sidebar
        view.open_files([md_path, txt_path])
        view.set_sidebar_visible(True)
        assert view.sidebar.notes_list.count() == 2

        view.sidebar.filter_md_btn.setChecked(True)
        assert view.sidebar.notes_list.count() == 1
        assert "roadmap.md" in view.sidebar.notes_list.item(0).text()

        view.sidebar.filter_all_btn.setChecked(True)
        view.sidebar.notes_search_edit.setText("Quick plain")
        assert view.sidebar.notes_list.count() == 1
        assert "scratch.txt" in view.sidebar.notes_list.item(0).text()
        view.sidebar.notes_search_edit.clear()
        assert view.sidebar.notes_list.count() == 2

        # Clicking Note Card switches back to roadmap.md
        md_card = next(
            view.sidebar.notes_list.item(i)
            for i in range(view.sidebar.notes_list.count())
            if "roadmap.md" in view.sidebar.notes_list.item(i).text()
        )
        view.sidebar._on_note_item_activated(md_card)
        cur_doc = view.current_document()
        assert cur_doc is not None
        assert cur_doc.file_path == md_path.resolve()

        # Zen format ribbon toggle
        assert view.md_toolbar_host.isVisible() is True
        view.format_toggle_btn.click()
        assert view.md_toolbar_host.isVisible() is False
        view.format_toggle_btn.click()
        assert view.md_toolbar_host.isVisible() is True

        # Typing marks dirty -> save flashes Saving... -> settles on Saved
        ed = view.current_editor()
        assert ed is not None
        ed.setPlainText("# Sprint Goals\nUpdated body\n")
        assert view.save_badge.property("saveState") == "dirty"
        assert view.status_bar.state_lbl.property("saveState") == "dirty"

        assert view.save_current_tab() is True
        assert view.save_badge.property("saveState") == "saving"
        qtbot.waitUntil(lambda: view.save_badge.property("saveState") == "saved", timeout=2000)
        assert view.status_bar.state_lbl.property("saveState") == "saved"

        # Tree quick filter hides non-matching file and restores on clear
        view.sidebar.set_root_folder(ws_dir)
        assert view.sidebar.file_tree.topLevelItemCount() == 2
        view.sidebar.tree_filter_edit.setText("roadmap")
        hidden_states: dict[str, bool] = {}
        for i in range(view.sidebar.file_tree.topLevelItemCount()):
            top_item = view.sidebar.file_tree.topLevelItem(i)
            assert top_item is not None
            hidden_states[top_item.text(0)] = top_item.isHidden()
        assert hidden_states == {"roadmap.md": False, "scratch.txt": True}
        view.sidebar.tree_filter_edit.clear()

        # Live Light theme + EN language switch stays consistent
        mod.on_theme_changed("light")
        translator.set_language("en")
        mod.on_language_changed("en")
        assert view.save_badge.text() == "Saved"
        assert view.empty_new_btn.text() == "Create New Note"

        # Closing all tabs via custom tab close button transitions cleanly into Empty State
        while view.tabs.count() > 0:
            close_btn = view.tabs.tabBar().tabButton(0, QTabBar.ButtonPosition.RightSide)
            assert isinstance(close_btn, QPushButton)
            assert close_btn.objectName() == "NpTabCloseBtn"
            close_btn.click()
        QApplication.processEvents()
        assert view.workspace_stack.currentWidget() is view.empty_state
        assert view.md_toolbar_host.isVisible() is False
        assert view.status_bar.state_lbl.text() == "No document open"
        assert view.empty_recent_host.isVisible() is True

        # Creating a note from Empty State returns smoothly to active editor
        view.empty_new_btn.click()
        assert view.tabs.count() == 1
        assert view.workspace_stack.currentWidget() is view.tabs
    finally:
        mod.close()


def test_shell_hides_red_locked_badge_under_vault_nav_button(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Activity Rail must not render the distracting red 'Khóa' badge under Vault."""
    settings_svc = SettingsService(tmp_path / "settings.json")
    settings = AppSettings(language="vi", theme="dark")
    translator = Translator("vi")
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
    shell.register_module(vault)
    qtbot.addWidget(shell)
    shell.show()
    QApplication.processEvents()
    try:
        assert vault.badge_state().tone == "locked"
        assert shell._rail_badges["vault"].isHidden() is True
    finally:
        shell.close()
