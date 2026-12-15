"""Tests for app icon, HelpDialog, Settings notice, Word Tab, Auto-Save, Explorer, List/PDF."""

from __future__ import annotations

import struct
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon, QKeyEvent, QTextDocument
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from sap.application import (
    AppSettings,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    NotepadSettings,
    SettingsService,
)
from sap.apps.notepad.infrastructure import MarkdownItRenderer
from sap.apps.notepad.infrastructure.exporters import _normalize_pdf_typography
from sap.apps.notepad.presentation import NotepadModule
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.resources import resource_path
from sap.infrastructure.security import CtypesMemoryWiper, Win32SessionMonitor
from sap.main import _resolve_app_icon
from sap.platform import HelpDialog, MainShellWindow
from sap.platform.vault_module import VaultModule
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon
from sap.presentation.views import SettingsDialog


def test_app_icon_and_help_dialog_bilingual_rendering(qtbot: QtBot, tmp_path: Path) -> None:
    """App uses square multi-size app_sap.ico, shell exposes Help, and HelpDialog renders vi/en."""
    icon_file = resource_path("assets/icons/app_sap.ico")
    assert icon_file.is_file()
    raw_ico = icon_file.read_bytes()
    reserved, img_type, layer_count = struct.unpack_from("<HHH", raw_ico, 0)
    assert reserved == 0 and img_type == 1 and layer_count >= 6
    layer_sizes: set[tuple[int, int]] = set()
    for idx in range(layer_count):
        bw, bh, _colors, _reserved, _planes, bit_count, size, offset = struct.unpack_from(
            "<BBBBHHII", raw_ico, 6 + idx * 16
        )
        w = 256 if bw == 0 else bw
        h = 256 if bh == 0 else bh
        assert w == h
        assert offset + size <= len(raw_ico)
        if raw_ico[offset : offset + 8] != b"\x89PNG\r\n\x1a\n":
            dib_size, dib_width, dib_height, planes, dib_bit_count, compression = (
                struct.unpack_from("<IiiHHI", raw_ico, offset)
            )
            assert dib_size >= 40 and dib_width == w and dib_height == 2 * h
            assert planes == 1 and bit_count == dib_bit_count == 32 and compression == 0
            xor_stride = ((w * bit_count + 31) // 32) * 4
            mask_stride = ((w + 31) // 32) * 4
            assert size >= dib_size + (xor_stride + mask_stride) * h
        layer_sizes.add((w, h))
    assert {(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)} <= layer_sizes
    qt_sizes = {(s.width(), s.height()) for s in QIcon(str(icon_file)).availableSizes()}
    assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= qt_sizes
    assert not _resolve_app_icon().isNull()

    settings_svc = SettingsService(tmp_path / "settings.json")
    settings = AppSettings(language="vi", theme="dark")
    translator = Translator("vi")

    shell = MainShellWindow(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
    )
    qtbot.addWidget(shell)
    try:
        assert not shell.windowIcon().isNull()
        assert not shell.help_rail_btn.icon().isNull()
        actions = shell._collect_command_actions()
        assert any(a.action_id == "shell.open_help" for a in actions)

        help_dlg = HelpDialog(translator, theme_name="light", parent=shell)
        qtbot.addWidget(help_dlg)
        help_dlg.show()
        QApplication.processEvents()
        assert help_dlg.tabs.count() == 5
        vi_title = help_dlg.windowTitle()
        translator.set_language("en")
        assert help_dlg.windowTitle() != vi_title
        help_dlg.set_theme("dark")
        assert not help_dlg.close_btn.icon().isNull()
    finally:
        shell.close()


def test_settings_locked_vault_notice_and_autosave_bounds(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Locked Vault keeps Crypto tab scrollable with clear notice and saves 3-5s auto_save."""
    settings_svc = SettingsService(tmp_path / "settings.json")
    settings = AppSettings(language="vi", theme="light")
    translator = Translator("vi")
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    backup = BackupService(repo, auth, MsOffCryptoExcelExporter())

    dlg = SettingsDialog(
        translator,
        settings_svc,
        settings,
        auth,
        backup,
        session=None,
    )
    qtbot.addWidget(dlg)
    dlg.show()
    dlg.tabs.setCurrentWidget(dlg.sec_tab)
    QApplication.processEvents()

    assert dlg.sec_tab.isEnabled() is True
    assert dlg.sec_locked_banner.isVisible() is True
    assert dlg.sec_unlock_btn.isEnabled() is True
    assert dlg.pw_group.isEnabled() is False
    assert dlg.backup_group.isEnabled() is False
    assert dlg.reencrypt_btn.isEnabled() is False

    unlock_clicks: list[bool] = []
    dlg.unlock_vault_requested.connect(lambda: unlock_clicks.append(True))
    dlg.sec_unlock_btn.click()
    assert unlock_clicks == [True]

    # Verify auto_save settings persist cleanly and bound interval to 3..5s
    dlg2 = SettingsDialog(
        translator,
        settings_svc,
        settings,
        auth,
        backup,
        session=None,
    )
    qtbot.addWidget(dlg2)
    assert dlg2.np_auto_save_interval_spin.minimum() == 3
    assert dlg2.np_auto_save_interval_spin.maximum() == 5
    dlg2.np_auto_save_chk.setChecked(False)
    dlg2.np_auto_save_interval_spin.setValue(5)
    dlg2.save_btn.click()

    reloaded = settings_svc.load()
    assert reloaded.notepad.auto_save is False
    assert reloaded.notepad.auto_save_interval_seconds == 5

    clamped = NotepadSettings(auto_save_interval_seconds=99)
    assert clamped.auto_save_interval_seconds == 5
    clamped_low = NotepadSettings(auto_save_interval_seconds=1)
    assert clamped_low.auto_save_interval_seconds == 3


def test_settings_vault_export_shows_floating_toast(qtbot: QtBot, tmp_path: Path) -> None:
    """Exporting a .vault backup from Settings triggers non-blocking FloatingToast."""
    vault_path = tmp_path / "src.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    created = auth.create_vault(vault_path, "Strong-Export-Toast-2026!")
    backup = BackupService(repo, auth, MsOffCryptoExcelExporter())
    settings_svc = SettingsService(tmp_path / "settings.json")
    translator = Translator("en")

    dlg = SettingsDialog(
        translator,
        settings_svc,
        AppSettings(language="en", theme="dark"),
        auth,
        backup,
        session=created.session,
    )
    qtbot.addWidget(dlg)
    dlg.show()
    QApplication.processEvents()
    try:
        assert dlg.sec_locked_banner.isVisible() is False
        assert dlg.pw_group.isEnabled() is True

        exported = tmp_path / "out.vault"
        dlg._notify_export_done("settings.export_vault_done", exported)
        assert dlg.export_toast.isVisible() is True
        assert "out.vault" in dlg.export_toast.message_label.text()
    finally:
        dlg.reject()
        auth.lock(created.session)


def test_markdown_list_spacing_task_ui_word_indent_and_pdf_typography() -> None:
    """Lists use 48px (~1.27cm) gap, tasks omit bullet dots, and PDF uses 16/14/13pt."""
    renderer = MarkdownItRenderer()
    md = (
        "# Heading One\n\n"
        "## Heading Two\n\n"
        "### Heading Three\n\n"
        "Normal body paragraph\n\n"
        "\tWord indented paragraph\n\n"
        "- Bullet item\n\n"
        "1. Ordered item\n\n"
        "- [ ] Open task\n"
        "- [x] Done task\n"
    )
    preview_html = renderer.render_html(md, theme_name="light", for_pdf=False)
    assert '<td width="48" valign="top" class="md-list-marker">' in preview_html
    assert 'class="md-task-list"' in preview_html
    assert "<ul>" not in preview_html
    assert '<p class="md-indent-1">Word indented paragraph</p>' in preview_html
    assert "&#9744;" in preview_html
    assert "&#9745;" in preview_html

    pdf_html = renderer.render_html(md, theme_name="dark", for_pdf=True)
    assert "font-size: 16pt;" in pdf_html
    assert "font-size: 14pt;" in pdf_html
    assert "font-size: 13pt;" in pdf_html

    doc = QTextDocument()
    doc.setDefaultFont(QFont("Segoe UI", 13))
    doc.setHtml(pdf_html)
    _normalize_pdf_typography(doc)

    sizes: dict[str, float] = {}
    blk = doc.begin()
    while blk.isValid():
        txt = blk.text().strip()
        if txt in {"Heading One", "Heading Two", "Heading Three", "Normal body paragraph"}:
            it = blk.begin()
            if not it.atEnd():
                sizes[txt] = it.fragment().charFormat().font().pointSizeF()
        blk = blk.next()

    assert sizes["Heading One"] == 16.0
    assert sizes["Heading Two"] == 14.0
    assert sizes["Heading Three"] == 14.0
    assert sizes["Normal body paragraph"] == 13.0


def test_notepad_word_tab_icons_explorer_autosave_exit_and_export_toast(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Verify Word Tab, light toolbar icons, Explorer locate, 3-5s autosave, and exit save."""
    # Verify task_check.svg uses currentColor so Light theme icon has dark foreground pixels
    light_task_pm = themed_icon("task_check", "light", size=16).pixmap(16, 16)
    img = light_task_pm.toImage()
    has_dark_pixel = any(
        img.pixelColor(x, y).alpha() > 128 and img.pixelColor(x, y).red() < 100
        for x in range(16)
        for y in range(16)
    )
    assert has_dark_pixel is True

    ws_dir = tmp_path / "notes"
    ws_dir.mkdir()
    note_a = ws_dir / "alpha.md"
    note_a.write_text("# Alpha\n- Item 1\n", encoding="utf-8")
    note_b = ws_dir / "beta.md"
    note_b.write_text("# Beta\nBody\n", encoding="utf-8")

    explorer_calls: list[tuple[Path, bool]] = []

    def _record_explorer(path: Path, select_file: bool) -> bool:
        explorer_calls.append((path, select_file))
        return True

    settings_svc = SettingsService(tmp_path / "config" / "settings.json")
    settings = AppSettings(
        language="vi",
        theme="light",
        notepad=NotepadSettings(
            auto_save=True,
            auto_save_interval_seconds=3,
            restore_session=False,
        ),
    )
    translator = Translator("vi")
    autosave_dir = tmp_path / "autosave"

    mod = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "sessions",
        autosave_dir=autosave_dir,
        open_explorer_cb=_record_explorer,
    )
    qtbot.addWidget(mod)
    mod.show()
    QApplication.processEvents()

    try:
        view = mod.workspace_view
        for btn in (
            view.md_task_btn,
            view.md_link_btn,
            view.md_table_btn,
            view.md_indent_btn,
            view.md_outdent_btn,
            view.locate_btn,
            view.open_explorer_btn,
        ):
            assert not btn.icon().isNull()

        view.open_files([note_a, note_b])
        assert view.tabs.count() == 2

        # Ctrl+Tab cycles tabs cleanly
        doc_b = view.current_document()
        assert doc_b is not None
        assert doc_b.file_path == note_b.resolve()
        view.cycle_tab(1)
        doc_a = view.current_document()
        assert doc_a is not None
        assert doc_a.file_path == note_a.resolve()

        # Word-like Tab indentation on list item & normal line + Shift+Tab outdent
        ed = view.current_editor()
        assert ed is not None
        assert ed.tabStopDistance() >= 48.0
        ed.jump_to_location(2, 4)
        tab_ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier)
        ed.keyPressEvent(tab_ev)
        assert "\t- Item 1" in ed.toPlainText()
        backtab_ev = QKeyEvent(
            QKeyEvent.Type.KeyPress,
            Qt.Key.Key_Backtab,
            Qt.KeyboardModifier.ShiftModifier,
        )
        ed.keyPressEvent(backtab_ev)
        assert "\t- Item 1" not in ed.toPlainText()

        # Location strip & Explorer locate / reveal
        assert str(ws_dir.resolve()) in view.location_path_lbl.text()
        assert view.locate_current_note_folder() is True
        assert view.sidebar.isVisible() is True
        assert view.sidebar.root_folder == ws_dir.resolve()
        view.reveal_current_in_explorer()
        assert explorer_calls[-1] == (note_a.resolve(), True)

        # Toggle Auto-Save off/on and run background autosave
        view.toggle_auto_save()
        assert settings.notepad.auto_save is False
        view.toggle_auto_save()
        assert settings.notepad.auto_save is True
        ed.setPlainText("# Alpha\nAuto saved content\n")
        assert view.run_auto_save() >= 1
        assert "Auto saved content" in note_a.read_text(encoding="utf-8")

        # Export HTML & PDF display floating toast with Open Folder action
        out_pdf = tmp_path / "exports" / "alpha.pdf"
        assert view.export_current_to_pdf(out_pdf) == out_pdf.resolve()
        assert view.export_toast.isVisible() is True
        view.export_toast.open_folder_btn.click()
        assert explorer_calls[-1] == (out_pdf.resolve(), True)
        view.export_toast.dismiss()

        # Dirty disk file + dirty untitled draft both auto-save on close WITHOUT prompting!
        ed.setPlainText("# Alpha\nSaved on exit\n")
        draft = view.new_tab()
        draft_ed = view.current_editor()
        assert draft_ed is not None
        draft_ed.setPlainText("# Untitled Exit Draft\nNever lost")
        assert draft.dirty is True

        assert mod.can_close() is True
        assert "Saved on exit" in note_a.read_text(encoding="utf-8")
        autosaved_files = list(autosave_dir.glob("*.md"))
        assert len(autosaved_files) == 1
        assert "Untitled Exit Draft" in autosaved_files[0].read_text(encoding="utf-8")
    finally:
        mod.close()


def test_shell_unlock_vault_signal_from_locked_settings(qtbot: QtBot, tmp_path: Path) -> None:
    """Clicking Unlock Vault inside locked Settings activates Vault module cleanly."""
    settings_svc = SettingsService(tmp_path / "settings.json")
    settings = AppSettings(language="en", theme="dark")
    translator = Translator("en")
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    backup = BackupService(repo, auth, MsOffCryptoExcelExporter())

    shell = MainShellWindow(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
    )
    notepad = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "np",
        parent=shell,
    )
    vault = VaultModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        auth_service=auth,
        entry_service=EntryService(repo),
        clipboard_service=ClipboardService(InMemoryClipboardAdapter()),
        backup_service=backup,
        session_monitor=Win32SessionMonitor(),
        parent=shell,
    )
    shell.register_module(notepad)
    shell.register_module(vault)
    shell.activate_module("notepad")
    qtbot.addWidget(shell)
    try:
        assert shell.active_module_id == "notepad"
        vault.unlock_requested.emit()
        assert shell.active_module_id == "vault"
    finally:
        shell.close()
