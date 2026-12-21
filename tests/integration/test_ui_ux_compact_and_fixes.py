"""Integration tests for collapsible ribbon, line spacing, menus, compact UI, and taskbar fix."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from sap import main as sap_main
from sap.application import AppSettings, AuthService, BackupService, SettingsService
from sap.apps.notepad.core import ViewMode
from sap.apps.notepad.infrastructure import MarkdownItRenderer, build_preview_css
from sap.apps.notepad.presentation import NotepadModule
from sap.apps.notepad.presentation.notepad_theme import build_notepad_qss
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.security import CtypesMemoryWiper
from sap.presentation.i18n import Translator
from sap.presentation.themes import load_stylesheet
from sap.presentation.views.settings_dialog import SettingsDialog


def test_notepad_quick_toolbar_collapse_persists(qtbot: QtBot, tmp_path: Path) -> None:
    """Collapsing the Notepad Quick Access ribbon persists across module restarts."""
    settings_svc = SettingsService(tmp_path / "settings.json")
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
        assert view.md_toolbar_host.isVisible() is True
        assert view.format_toggle_btn.isChecked() is True

        view.md_collapse_btn.click()
        assert view.md_toolbar_host.isVisible() is False
        assert view.format_toggle_btn.isChecked() is False
        assert settings_svc.load().notepad.show_format_toolbar is False

        view.format_toggle_btn.click()
        assert view.md_toolbar_host.isVisible() is True
        assert settings_svc.load().notepad.show_format_toolbar is True

        view.format_toggle_btn.click()
        assert settings_svc.load().notepad.show_format_toolbar is False
    finally:
        mod.close()

    reloaded = settings_svc.load()
    mod2 = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=reloaded,
        session_dir=tmp_path / "sessions2",
    )
    qtbot.addWidget(mod2)
    mod2.show()
    QApplication.processEvents()
    try:
        assert mod2.workspace_view.format_toggle_btn.isChecked() is False
        assert mod2.workspace_view.md_toolbar_host.isVisible() is False
    finally:
        mod2.close()


def test_notepad_line_spacing_syncs_editor_preview_and_settings(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Line spacing updates Editor & Preview without dirtying docs and preserves PDF spacing."""
    note_path = tmp_path / "spacing.md"
    note_path.write_text("# Title\n\nLine one\nLine two\n", encoding="utf-8")

    settings_svc = SettingsService(tmp_path / "settings.json")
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
        view.open_files([note_path])
        doc = view.current_document()
        editor = view.current_editor()
        pane = view.current_pane()
        assert doc is not None and editor is not None and pane is not None
        assert doc.dirty is False

        idx_20 = view.md_line_spacing_combo.findData(2.0)
        assert idx_20 >= 0
        view.md_line_spacing_combo.setCurrentIndex(idx_20)
        QApplication.processEvents()

        assert view.line_spacing == 2.0
        assert doc.dirty is False
        assert editor.document().firstBlock().blockFormat().lineHeight() == 200.0
        assert pane.line_spacing == 2.0
        assert settings_svc.load().notepad.line_spacing == 2.0

        preview_css = build_preview_css("dark", for_pdf=False, line_spacing=2.0)
        pdf_css = build_preview_css("light", for_pdf=True, line_spacing=2.0)
        assert "line-height: 2.00;" in preview_css
        assert "line-height: 1.55;" in pdf_css
        rendered = MarkdownItRenderer().render_html(
            "# H\n\ntext", theme_name="dark", line_spacing=1.2
        )
        assert "line-height: 1.20;" in rendered

        # Verify SettingsDialog Notepad tab reads & persists line_spacing cleanly
        repo = SqliteVaultRepository()
        auth = AuthService(repo, wiper=CtypesMemoryWiper())
        backup = BackupService(repo)
        dlg = SettingsDialog(
            translator,
            settings_svc,
            settings_svc.load(),
            auth,
            backup,
            session=None,
        )
        qtbot.addWidget(dlg)
        assert dlg.np_line_spacing_combo.currentData() == 2.0
        idx_14 = dlg.np_line_spacing_combo.findData(1.4)
        assert idx_14 >= 0
        dlg.np_line_spacing_combo.setCurrentIndex(idx_14)
        dlg.save_btn.click()

        updated = settings_svc.load()
        assert updated.notepad.line_spacing == 1.4
        view.apply_settings(updated)
        assert view.line_spacing == 1.4
        assert editor.document().firstBlock().blockFormat().lineHeight() == 140.0
    finally:
        mod.close()


def test_settings_security_tab_hides_inner_controls_when_locked(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """When Vault is locked, Crypto & Backup tab shows ONLY the unlock notice banner."""
    settings_svc = SettingsService(tmp_path / "settings.json")
    translator = Translator("vi")
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    backup = BackupService(repo)

    locked_dlg = SettingsDialog(
        translator,
        settings_svc,
        AppSettings(language="vi", theme="dark"),
        auth,
        backup,
        session=None,
    )
    qtbot.addWidget(locked_dlg)
    locked_dlg.show()
    locked_dlg.tabs.setCurrentWidget(locked_dlg.sec_tab)
    QApplication.processEvents()

    assert locked_dlg.sec_locked_banner.isVisible() is True
    assert locked_dlg.sec_content_host.isVisible() is False
    assert locked_dlg.cipher_combo.isVisible() is False
    assert locked_dlg.reencrypt_btn.isVisible() is False
    assert locked_dlg.pw_group.isVisible() is False
    assert locked_dlg.backup_group.isVisible() is False
    assert locked_dlg.keyfile_group.isVisible() is False
    assert locked_dlg.generate_keyfile_btn.isVisible() is False
    locked_dlg.reject()

    created = auth.create_vault(tmp_path / "v.vault", "Strong-Settings-Vis-2026!")
    unlocked_dlg = SettingsDialog(
        translator,
        settings_svc,
        AppSettings(language="vi", theme="dark"),
        auth,
        backup,
        session=created.session,
    )
    qtbot.addWidget(unlocked_dlg)
    unlocked_dlg.show()
    unlocked_dlg.tabs.setCurrentWidget(unlocked_dlg.sec_tab)
    QApplication.processEvents()
    try:
        assert unlocked_dlg.sec_locked_banner.isVisible() is False
        assert unlocked_dlg.sec_content_host.isVisible() is True
        assert unlocked_dlg.cipher_combo.isVisible() is True
        assert unlocked_dlg.pw_group.isVisible() is True
        assert unlocked_dlg.backup_group.isVisible() is True
        assert unlocked_dlg.keyfile_group.isVisible() is True
    finally:
        unlocked_dlg.reject()
        auth.lock(created.session)


def test_qmenu_hover_styles_defined_for_dark_and_light() -> None:
    """Global and Notepad-scoped stylesheets define crisp QMenu::item:selected hover rules."""
    for theme in ("dark", "light"):
        global_qss = load_stylesheet(theme)
        np_qss = build_notepad_qss(theme)
        assert "QMenu::item:selected" in global_qss
        assert "QMenu::item:selected" in np_qss
        assert "QMenu::separator" in global_qss


def test_shell_responsive_below_350x300_across_modules(
    qtbot: QtBot,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Shell and all modules resize smoothly below 350x300 px and restore on widen."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))
    settings = AppSettings(language="vi", theme="dark")
    settings.platform.startup_module = "notepad"
    settings.notepad.default_view_mode = "split"
    settings.notepad.restore_session = False

    shell = sap_main.build_main_window(headless_clipboard=True, settings=settings)
    qtbot.addWidget(shell)
    shell.resize(960, 640)
    shell.show()
    QApplication.processEvents()
    try:
        notepad = shell.registry.get("notepad")
        assert isinstance(notepad, NotepadModule)
        view = notepad.workspace_view
        view.set_sidebar_visible(True)
        pane = view.current_pane()
        assert pane is not None
        assert pane.view_mode is ViewMode.SPLIT

        # Shrink below 350x300
        shell.resize(320, 260)
        QApplication.processEvents()
        assert shell.width() <= 320
        assert shell.height() <= 260
        assert shell.compact_rail_btn.isVisible() is True
        assert shell.activity_rail.isVisible() is False

        # Compact Notepad hides secondary chrome and collapses Split -> Edit
        assert view.location_bar.isVisible() is False
        assert view.open_btn.isVisible() is False
        assert view.view_segment.isVisible() is False
        assert view.compact_open_act.isVisible() is True
        assert view.compact_find_act.isVisible() is True
        assert view.compact_view_sub_act.isVisible() is True
        assert view.status_bar.isVisible() is False
        assert view.sidebar.isVisible() is False
        current_after_shrink = view.current_pane()
        assert current_after_shrink is not None
        assert current_after_shrink.view_mode is ViewMode.EDIT
        assert current_after_shrink.editor.line_number_area_width() == 0

        # Compact rail toggle reveals and hides navigation rail
        shell.compact_rail_btn.click()
        assert shell.activity_rail.isVisible() is True
        shell.compact_rail_btn.click()
        assert shell.activity_rail.isVisible() is False

        # Even smaller down to 280x220
        shell.resize(280, 220)
        QApplication.processEvents()
        assert shell.width() <= 280
        assert shell.height() <= 220

        # Switching across Vault / Scratchpad / Scheduler must not expand minimum width
        for mod_id in ("vault", "scratchpad", "scheduler", "notepad"):
            shell.activate_module(mod_id)
            QApplication.processEvents()
            assert shell.width() <= 320
            assert shell.height() <= 260

        # Widen back to normal desktop size -> everything restores cleanly
        shell.resize(960, 640)
        QApplication.processEvents()
        assert shell.compact_rail_btn.isVisible() is False
        assert shell.activity_rail.isVisible() is True
        assert view.location_bar.isVisible() is True
        assert view.open_btn.isVisible() is True
        assert view.view_segment.isVisible() is True
        assert view.status_bar.isVisible() is True
        assert view.compact_open_act.isVisible() is False
        assert pane.view_mode is ViewMode.SPLIT
        assert pane.editor.line_number_area_width() > 0
    finally:
        shell.close()


def test_windows_app_user_model_id_skipped_when_frozen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Frozen SAP.exe skips AUMID override to prevent duplicate taskbar icons."""
    mock_set_aumid = MagicMock()
    fake_windll = SimpleNamespace(
        shell32=SimpleNamespace(SetCurrentProcessExplicitAppUserModelID=mock_set_aumid)
    )
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "windll", fake_windll, raising=False)

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    sap_main._set_windows_app_user_model_id()
    mock_set_aumid.assert_not_called()

    monkeypatch.setattr(sys, "frozen", False, raising=False)
    sap_main._set_windows_app_user_model_id()
    mock_set_aumid.assert_called_once_with("SAP.WorkPlatform.Desktop")


def test_notepad_format_button_undo_and_format_on_save(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Format button & Format on Save align Markdown cleanly with single-step Ctrl+Z undo."""
    md_path = tmp_path / "messy.md"
    messy = "#   Title\n|a|bb|\n|---|---|\n|111|2|\n"
    md_path.write_text(messy, encoding="utf-8")

    txt_path = tmp_path / "plain.txt"
    txt_path.write_text("#   keep raw text", encoding="utf-8")

    settings_svc = SettingsService(tmp_path / "settings.json")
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
        view.open_files([md_path, txt_path])

        # Plaintext tabs must NOT be reformatted
        assert view.format_current_document() is False
        plain_editor = view.current_editor()
        assert plain_editor is not None
        assert plain_editor.toPlainText() == "#   keep raw text"

        # Switch back to messy.md and format via Quick Access Toolbar button
        view.tabs.setCurrentIndex(0)
        editor = view.current_editor()
        assert editor is not None
        view.md_format_btn.click()
        formatted = editor.toPlainText()
        assert "| a   | bb  |" in formatted
        assert "| 111 | 2   |" in formatted

        # Single-step Undo restores original messy buffer
        editor.undo()
        assert editor.toPlainText() == messy

        # Opt-in Format on manual Save via SettingsDialog
        repo = SqliteVaultRepository()
        auth = AuthService(repo, wiper=CtypesMemoryWiper())
        backup = BackupService(repo)
        dlg = SettingsDialog(
            translator,
            settings_svc,
            settings_svc.load(),
            auth,
            backup,
            session=None,
        )
        qtbot.addWidget(dlg)
        assert dlg.np_format_on_save_chk.isChecked() is False
        dlg.np_format_on_save_chk.setChecked(True)
        dlg.save_btn.click()

        updated = settings_svc.load()
        assert updated.notepad.format_on_save is True
        view.apply_settings(updated)
        assert view.save_current_tab() is True
        assert "| a   | bb  |" in md_path.read_text(encoding="utf-8")
    finally:
        mod.close()


def test_v130_bilingual_release_notes_convention() -> None:
    """Release notes doc follows English-only title and EN-before-VI bilingual body."""
    notes_path = Path(__file__).resolve().parents[2] / "docs" / "releases" / "v1.3.0.md"
    assert notes_path.is_file()
    text = notes_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert lines[0].startswith("# SAP v1.3.0")
    assert all(ord(ch) < 128 or ch in "\u2014\u2013\u00b7\u2022" for ch in lines[0])
    en_idx = text.find("## English")
    vi_idx = text.find("## Tiếng Việt")
    assert 0 <= en_idx < vi_idx
