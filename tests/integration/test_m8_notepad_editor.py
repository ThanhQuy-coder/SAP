"""Integration tests for M8 SAP Notepad multi-tab UI, Find/Replace, and Vault isolation."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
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
from sap.apps.notepad.core import EncodingKind, LineEnding
from sap.apps.notepad.presentation import NotepadModule
from sap.core.exceptions import ClipboardError
from sap.core.models import EntryCategory
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper, Win32SessionMonitor
from sap.platform import MainShellWindow
from sap.platform.vault_module import VaultModule
from sap.presentation.i18n import Translator


def test_notepad_multi_tab_find_replace_save_and_session_restore(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Notepad opens .txt/.md, runs Regex Find/Replace, saves atomically, and restores drafts."""
    settings_svc = SettingsService(tmp_path / "config" / "settings.json")
    settings = AppSettings(language="vi", theme="dark")
    settings_svc.save(settings)
    translator = Translator("vi")
    session_dir = tmp_path / "notepad_sessions"

    md_file = tmp_path / "meeting.md"
    md_file.write_bytes(b"# Meeting\r\nAction item 1\r\nAction item 2\r\n")
    txt_file = tmp_path / "notes.txt"
    txt_file.write_bytes(b"\xef\xbb\xbfUTF8 BOM text\n")

    mod = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=session_dir,
    )
    qtbot.addWidget(mod)
    mod.show()
    QApplication.processEvents()

    try:
        view = mod.workspace_view
        assert view.tabs.count() == 1  # Initial untitled tab

        # Opening a file replaces the solitary pristine untitled tab
        view.open_files([md_file, txt_file])
        assert view.tabs.count() == 2
        cur_doc = view.current_document()
        assert cur_doc is not None
        assert cur_doc.file_path == txt_file.resolve()
        assert cur_doc.encoding is EncodingKind.UTF8_BOM

        # Switch back to meeting.md and run Regex Find & Replace All
        view.tabs.setCurrentIndex(0)
        QApplication.processEvents()
        md_doc = view.current_document()
        assert md_doc is not None
        assert md_doc.file_path == md_file.resolve()
        assert md_doc.line_ending is LineEnding.CRLF

        view.open_find(show_replace=True)
        view.find_bar.regex_btn.setChecked(True)
        view.find_bar.find_edit.setText(r"item \d")
        QApplication.processEvents()
        assert view.find_bar.count_lbl.text() == "1 / 2"

        view.replace_all("task")
        assert "Action task" in md_doc.content
        assert md_doc.dirty is True
        badge = mod.badge_state()
        assert badge is not None
        assert badge.tone == "dirty"

        # Save atomically to disk and confirm CRLF preserved
        assert view.save_current_tab() is True
        assert md_doc.dirty is False
        assert mod.badge_state() is None
        assert b"\r\nAction task\r\n" in md_file.read_bytes()

        # Create an unsaved draft tab, flush session, and restore into fresh NotepadModule
        draft = view.new_tab()
        editor = view.current_editor()
        assert editor is not None
        editor.setPlainText("# Unsaved Restart Draft\nSurvives close!")
        assert draft.dirty is True
        view.flush_session()
    finally:
        mod.close()

    mod2 = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=session_dir,
    )
    qtbot.addWidget(mod2)
    try:
        docs = mod2.document_service.list_documents()
        assert len(docs) == 3
        assert any(
            d.content == "# Unsaved Restart Draft\nSurvives close!" and d.dirty for d in docs
        )
        assert any(d.file_path == md_file.resolve() for d in docs)
        assert any(d.file_path == txt_file.resolve() for d in docs)
    finally:
        mod2.close()


def test_shell_with_real_notepad_and_vault_isolates_lock_and_shortcuts(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Real NotepadModule + VaultModule coexist in MainShellWindow with strict lock isolation."""
    vault_path = tmp_path / "m8_iso.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries_svc = EntryService(repo)
    clipboard_svc = ClipboardService(InMemoryClipboardAdapter())
    backup_svc = BackupService(repo)
    settings_svc = SettingsService(tmp_path / "config" / "settings.json")
    translator = Translator("vi")
    session_mon = Win32SessionMonitor()

    master_pw = "Silver-Pines-Notepad-2026!"
    created = auth.create_vault(vault_path, master_pw)
    entries_svc.create_entry(
        created.session,
        title="Work VPN",
        category=EntryCategory.WORK,
        username="dev@sap.local",
        password="VpnSecretPassword#88",
    )
    auth.lock(created.session)

    settings = AppSettings(
        language="vi",
        theme="dark",
        platform=PlatformSettings(startup_module="notepad", last_active_module="notepad"),
    )
    shell = MainShellWindow(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
    )
    qtbot.addWidget(shell)

    notepad_mod = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "notepad_sessions",
        parent=shell,
    )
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
    shell.register_module(notepad_mod)
    shell.register_module(vault_mod)
    shell.activate_initial_module()
    shell.show()
    QApplication.processEvents()

    try:
        assert shell.active_module_id == "notepad"
        editor = notepad_mod.workspace_view.current_editor()
        assert editor is not None
        editor.setPlainText("# Sprint Notes\nKeep me open when Vault locks!")

        # Unlock Vault, return to Notepad, then fire emergency lock
        shell.activate_module("vault")
        vault_mod.unlock_view.path_edit.setText(str(vault_path))
        vault_mod.unlock_view.pw_field.set_text(master_pw)
        vault_mod.unlock_view.unlock_btn.click()
        qtbot.waitUntil(lambda: vault_mod.is_unlocked, timeout=5000)

        shell.activate_module("notepad")
        session = vault_mod.session
        assert session is not None
        clipboard_svc.copy_secret("test-only")
        with patch.object(clipboard_svc._clipboard, "clear", side_effect=ClipboardError("busy")):
            shell.lock_vault_emergency()
        assert session.is_locked
        assert clipboard_svc.has_pending_secret
        assert vault_mod._clipboard_timer.isActive()
        vault_mod._on_clipboard_tick()
        assert not clipboard_svc.has_pending_secret
        assert clipboard_svc._clipboard.read_text() == ""

        assert vault_mod.is_unlocked is False
        assert shell.active_module_id == "notepad"
        assert editor.toPlainText() == "# Sprint Notes\nKeep me open when Vault locks!"
        assert all(
            sc.context() == Qt.ShortcutContext.WidgetWithChildrenShortcut
            for sc in notepad_mod.workspace_view._shortcuts
        )
    finally:
        shell.close()
