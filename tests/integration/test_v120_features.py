"""Integration UI tests for SAP v1.2.0 features (JWT/Diff, Zoom, Image Paste, Scheduler)."""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QImage, QTextDocument, QWheelEvent
from PySide6.QtWidgets import QApplication, QFileDialog
from pytestqt.qtbot import QtBot

from sap.application import (
    AppSettings,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
)
from sap.apps.notepad.infrastructure import MarkdownItRenderer
from sap.apps.notepad.presentation import NotepadModule
from sap.apps.scheduler.core import TaskPriority, TaskRecurrence, TaskSortOrder
from sap.apps.scheduler.presentation import SchedulerModule
from sap.apps.scheduler.presentation.task_dialog import TaskEditorDialog
from sap.apps.scratchpad.presentation import ScratchpadModule
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper, Win32SessionMonitor
from sap.platform import MainShellWindow
from sap.platform.vault_module import VaultModule
from sap.platform.win32_assoc import InMemoryRegistryBackend
from sap.presentation.i18n import Translator
from sap.presentation.themes import get_palette, load_stylesheet
from sap.presentation.views import SettingsDialog


def _make_jwt(header: dict[str, object], payload: dict[str, object]) -> str:
    def _enc(obj: dict[str, object]) -> str:
        raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    return f"{_enc(header)}.{_enc(payload)}.testsignature"


def test_scratchpad_jwt_decoder_and_text_diff_tabs(qtbot: QtBot) -> None:
    """ScratchpadModule decodes live JWT (red expired) and escapes HTML in Text Diff."""
    translator = Translator("en")
    settings = AppSettings(language="en", theme="dark")
    mod = ScratchpadModule(translator=translator, settings=settings)
    qtbot.addWidget(mod)
    mod.show()

    now = datetime.now(tz=UTC)
    expired_jwt = _make_jwt(
        {"alg": "HS256", "typ": "JWT"},
        {
            "sub": "user-42",
            "iat": int((now - timedelta(hours=2)).timestamp()),
            "exp": int((now - timedelta(minutes=5)).timestamp()),
        },
    )

    mod.open_tab(1)
    mod.jwt_input_edit.setPlainText(expired_jwt)
    QApplication.processEvents()
    assert '"alg": "HS256"' in mod.jwt_header_edit.toPlainText()
    assert '"sub": "user-42"' in mod.jwt_payload_edit.toPlainText()
    assert "expired" in mod.jwt_status_banner.text().lower()
    assert get_palette("dark").danger in mod.jwt_status_banner.styleSheet()
    assert "(UTC" in mod.jwt_exp_val.text()

    # Text Diff: XSS escaping + Unified / Side-by-Side switching
    mod.open_tab(2)
    mod.diff_left_edit.setPlainText("line1\n<script>alert(1)</script>")
    mod.diff_right_edit.setPlainText("line1\n<b>safe</b>")
    mod._recompute_diff()
    html_side = mod.diff_output_browser.toHtml()
    assert "<script>" not in html_side
    assert "script" in mod.diff_output_browser.toPlainText()

    mod.diff_unified_btn.click()
    QApplication.processEvents()
    assert "--- Original" in mod.diff_output_browser.toPlainText()


def test_notepad_synchronized_zoom_persistence_and_pdf_isolation(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Notepad Zoom synchronizes Editor, Preview, StatusBar, settings.json without altering PDF."""
    translator = Translator("en")
    settings_path = tmp_path / "settings.json"
    settings_svc = SettingsService(settings_path)
    settings = AppSettings(language="en", theme="dark")
    settings.notepad.font_size = 12
    settings.notepad.zoom_percent = 100

    notepad = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "np_sessions",
    )
    qtbot.addWidget(notepad)
    notepad.show()
    view = notepad.workspace_view

    pane = view.current_pane()
    assert pane is not None
    assert view.zoom_percent == 100
    assert view.status_bar.zoom_reset_btn.text() == "100%"

    view.status_bar.zoom_in_btn.click()
    QApplication.processEvents()
    assert view.zoom_percent == 110
    assert view.status_bar.zoom_reset_btn.text() == "110%"

    # Zoom clamped [50..250] and synced across newly created tab
    view.set_zoom_percent(500)
    assert view.zoom_percent == 250
    view.new_tab()
    new_pane = view.current_pane()
    assert new_pane is not None
    new_pane.editor.setPlainText("# Heading\nText")
    assert round(new_pane.editor.font().pointSizeF(), 1) == 30.0

    # Ctrl+Wheel on preview pane scales zoom down cleanly
    wheel_evt = QWheelEvent(
        QPointF(10, 10),
        QPointF(10, 10),
        QPoint(0, 0),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.ControlModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(new_pane.preview.viewport(), wheel_evt)
    assert view.zoom_percent == 240

    # Reset and flush persistence
    view.status_bar.zoom_reset_btn.click()
    assert view.zoom_percent == 100
    view._persist_zoom_setting()
    assert settings_svc.load().notepad.zoom_percent == 100

    # PDF print typography must ignore interactive zoom_percent
    renderer = MarkdownItRenderer()
    pdf_html = renderer.render_html("# Title", theme_name="light", for_pdf=True, zoom_percent=200)
    assert "font-size: 16pt" in pdf_html
    assert "font-size: 13pt" in pdf_html


def test_notepad_local_image_paste_and_offline_security(
    qtbot: QtBot,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ctrl+V image in .md saves ./assets/img_*.png, renders offline, blocks https/traversal."""
    translator = Translator("en")
    settings_svc = SettingsService(tmp_path / "settings.json")
    settings = AppSettings(language="en", theme="dark")

    notepad = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "np_sessions",
    )
    qtbot.addWidget(notepad)
    notepad.show()
    view = notepad.workspace_view

    md_path = tmp_path / "notes" / "meeting.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("# Meeting\n", encoding="utf-8")
    view.open_files([md_path])
    pane = view.current_pane()
    assert pane is not None

    img = QImage(32, 24, QImage.Format.Format_RGBA8888)
    img.fill(0xFF336699)
    mime = QMimeData()
    mime.setImageData(img)
    pane.editor.insertFromMimeData(mime)
    QApplication.processEvents()

    text = pane.editor.toPlainText()
    assert "![](assets/img_" in text
    saved_assets = list((md_path.parent / "assets").glob("img_*.png"))
    assert len(saved_assets) == 1

    # A tab switch must preserve both the image reference and preview base directory.
    original_index = view.tabs.currentIndex()
    view.new_tab()
    view.tabs.setCurrentIndex(original_index)
    assert view.current_pane() is pane
    assert pane.editor.toPlainText() == text
    pane.refresh_preview_now()
    # Preview pane renders safe local asset while blocking https:// and traversal ../
    rel_url = QUrl(f"assets/{saved_assets[0].name}")
    loaded = pane.preview.loadResource(int(QTextDocument.ResourceType.ImageResource), rel_url)
    assert isinstance(loaded, QImage) and not loaded.isNull()

    assert (
        pane.preview.loadResource(
            int(QTextDocument.ResourceType.ImageResource),
            QUrl("https://tracker.invalid/pixel.png"),
        )
        is None
    )
    outside = tmp_path / "outside.png"
    img.save(str(outside))
    assert (
        pane.preview.loadResource(
            int(QTextDocument.ResourceType.ImageResource),
            QUrl("../outside.png"),
        )
        is None
    )

    # Untitled .md tab: canceling Save As aborts paste without creating assets/
    view.new_tab()
    untitled_pane = view.current_pane()
    assert untitled_pane is not None
    untitled_pane.editor.setPlainText("# Draft\n")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_kw: ("", ""))
    untitled_pane.editor.insertFromMimeData(mime)
    assert "![](assets/" not in untitled_pane.editor.toPlainText()

    # Plain .txt file ignores image paste cleanly
    txt_file = tmp_path / "plain.txt"
    txt_file.write_text("hello\n", encoding="utf-8")
    view.open_files([txt_file])
    txt_pane = view.current_pane()
    assert txt_pane is not None
    txt_pane.editor.insertFromMimeData(mime)
    assert "![](assets/" not in txt_pane.editor.toPlainText()
    assert not (tmp_path / "assets").exists()


def test_scheduler_module_dashboard_reminder_open_md_and_vault_lock_isolation(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Scheduler creates/polls tasks, opens linked .md in Notepad, survives Vault lock."""
    translator = Translator("vi")
    settings_svc = SettingsService(tmp_path / "settings.json")
    settings = AppSettings(language="vi", theme="dark")

    shell = MainShellWindow(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
    )
    qtbot.addWidget(shell)

    notepad = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "np_sessions",
    )
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    backup = BackupService(repo)
    vault = VaultModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        auth_service=auth,
        entry_service=EntryService(repo),
        clipboard_service=ClipboardService(InMemoryClipboardAdapter()),
        backup_service=backup,
        session_monitor=Win32SessionMonitor(),
    )

    now_box = [datetime.now().astimezone()]

    def _open_note(path: Path) -> None:
        shell.activate_module("notepad")
        if path.is_file():
            notepad.open_files([path])

    scheduler = SchedulerModule(
        translator=translator,
        settings=settings,
        store_dir=tmp_path / "scheduler_store",
        open_note_cb=_open_note,
        open_md_paths_cb=notepad.open_md_paths,
        now_fn=lambda: now_box[0],
        parent=shell,
    )

    shell.register_module(notepad)
    shell.register_module(vault)
    shell.register_module(scheduler)
    shell.show()

    linked_md = tmp_path / "sprint_plan.md"
    linked_md.write_text("# Sprint Plan\n- Audit Vault\n- Release v1.2.0\n", encoding="utf-8")

    task = scheduler.service.create_task(
        title="Audit & Release",
        due_at=now_box[0] - timedelta(minutes=2),
        notes="Check report before build",
        priority=TaskPriority.HIGH,
        recurrence=TaskRecurrence.ONCE,
        linked_md_path=str(linked_md),
    )

    due = scheduler.check_due_reminders()
    assert [t.task_id for t in due] == [task.task_id]
    badge = scheduler.badge_state()
    assert badge is not None
    assert badge.text == "1"

    # Reminder popup opens linked .md in Notepad cleanly
    popup = scheduler.show_reminder_popup(task)
    assert "Sprint Plan" in popup.md_preview.toPlainText()
    popup.open_md_btn.click()
    QApplication.processEvents()
    assert shell.active_module_id == "notepad"
    active_doc = notepad.workspace_view.current_document()
    assert active_doc is not None and active_doc.file_path == linked_md.resolve()

    # Locking Vault emergency must preserve Scheduler & Notepad active work
    shell.activate_module("scheduler")
    shell.lock_vault_emergency()
    assert shell.active_module_id == "scheduler"
    assert len(scheduler.service.list_tasks()) == 1
    assert notepad.workspace_view.current_document() is not None

    assert scheduler._open_popups == []
    scheduler.shutdown()
    shell.close()


def test_scheduler_visible_and_ctrl4_works_after_v112_settings_upgrade(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Upgrading from V1.1.2 settings shows Scheduler rail icon, supports Ctrl+4, & allows hide."""
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "language": "vi",
                "theme": "dark",
                "platform": {
                    "startup_module": "last_used",
                    "last_active_module": "notepad",
                    "single_instance": True,
                    "enabled_modules": ["notepad", "vault", "scratchpad"],
                },
            }
        ),
        encoding="utf-8",
    )
    settings_svc = SettingsService(settings_path)
    settings = settings_svc.load()
    assert "scheduler" in settings.platform.enabled_modules

    translator = Translator("vi")
    shell = MainShellWindow(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
    )
    qtbot.addWidget(shell)

    notepad = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "np_sessions",
        parent=shell,
    )
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    backup = BackupService(repo)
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
    scratchpad = ScratchpadModule(translator=translator, settings=settings, parent=shell)
    scheduler = SchedulerModule(
        translator=translator,
        settings=settings,
        store_dir=tmp_path / "scheduler_store",
        open_md_paths_cb=notepad.open_md_paths,
        parent=shell,
    )

    shell.register_module(notepad)
    shell.register_module(vault)
    shell.register_module(scratchpad)
    shell.register_module(scheduler)
    shell.activate_initial_module()
    shell.show()

    assert shell._rail_slots["scheduler"].isVisible()
    shell._activate_by_index(3)
    assert shell.active_module_id == "scheduler"

    # Unchecking Scheduler in SettingsDialog persists disabled_modules and hides it on reload
    dlg = SettingsDialog(
        translator,
        settings_svc,
        settings,
        auth,
        backup,
        registry_backend=InMemoryRegistryBackend(),
        parent=shell,
    )
    qtbot.addWidget(dlg)
    assert dlg.enable_scheduler_chk.isChecked()
    dlg.enable_scheduler_chk.setChecked(False)
    dlg.save_btn.click()

    reloaded = settings_svc.load()
    assert reloaded.platform.disabled_modules == ["scheduler"]
    assert "scheduler" not in reloaded.platform.enabled_modules

    shell.apply_settings(reloaded)
    assert not shell._rail_slots["scheduler"].isVisible()

    scheduler.shutdown()
    shell.close()


def test_todo_dialog_and_time_input(qtbot: QtBot) -> None:
    """A to-do needs no time. Scheduled tasks accept picked and typed values."""
    translator = Translator("en")
    dialog = TaskEditorDialog(translator, todo=True)
    qtbot.addWidget(dialog)
    dialog.title_edit.setText("Review")
    assert not dialog.due_edit.isEnabled()
    dialog.save_btn.click()
    assert dialog.form_data is not None and dialog.form_data.due_at == ""

    timed = TaskEditorDialog(translator)
    qtbot.addWidget(timed)
    timed.title_edit.setText("Meeting")
    timed.hour_combo.setCurrentIndex(14)
    timed.minute_combo.setEditText("37")
    timed.save_btn.click()
    assert timed.form_data is not None
    due = timed.form_data.due_at
    assert isinstance(due, datetime)
    assert (due.hour, due.minute) == (14, 37)


def test_scratchpad_preserves_input_when_resized(qtbot: QtBot) -> None:
    """Changing the tool shelf layout must not recreate or transform user data."""
    translator = Translator("en")
    mod = ScratchpadModule(translator=translator, settings=AppSettings())
    qtbot.addWidget(mod)
    mod.resize(1280, 720)
    mod.show()
    mod.input_edit.setPlainText("local draft")
    for width, orientation in (
        (1280, Qt.Orientation.Horizontal),
        (640, Qt.Orientation.Vertical),
        (1280, Qt.Orientation.Horizontal),
    ):
        mod.resize(width, 720)
        QApplication.processEvents()
        assert mod._editor_splits[0].orientation() == orientation
        assert mod.input_edit.toPlainText() == "local draft"
        assert mod.output_edit.isReadOnly()


def test_scheduler_responsive_selection(qtbot: QtBot, tmp_path: Path) -> None:
    """Changing detail visibility preserves the selected task, filter and language."""
    translator = Translator("en")
    mod = SchedulerModule(
        translator=translator,
        settings=AppSettings(),
        store_dir=tmp_path,
        open_note_cb=lambda _: None,
        open_md_paths_cb=list,
    )
    qtbot.addWidget(mod)
    task = mod.service.create_task(title="Review")
    view = mod.dashboard_view
    view.set_bucket("todo")
    mod.resize(800, 700)
    mod.show()
    QApplication.processEvents()
    listing, details = view.workspace_splitter.buttons
    assert view.task_list.isVisible() and not view.detail_card.isVisible()
    details.click()
    assert view.detail_card.isVisible() and view.detail_title_lbl.text() == task.title
    translator.set_language("vi")
    assert listing.text() == translator.t("platform.list")
    listing.click()
    mod.resize(1366, 768)
    QApplication.processEvents()
    assert view.task_list.isVisible() and view.detail_card.isVisible()
    assert view.task_list.currentRow() == 0 and view.task_list.count() == 1
    assert not view.snooze_btn.isVisible()


def test_language_switch_buttons_icon_label_and_live_toggle(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """MainShellWindow lang_rail_btn expands cleanly with globe icon and toggles language."""
    translator = Translator("vi")
    settings_svc = SettingsService(tmp_path / "settings.json")
    settings = AppSettings(language="vi", theme="dark")
    shell = MainShellWindow(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
    )
    qtbot.addWidget(shell)
    shell.resize(1280, 720)
    shell.show()
    QApplication.processEvents()

    assert not shell.lang_rail_btn.icon().isNull()
    assert shell.lang_rail_btn.text() == translator.t("platform.rail_language")
    assert shell.lang_rail_btn.property("expanded") is True

    # Live toggle updates language & button label
    shell.lang_rail_btn.click()
    QApplication.processEvents()
    assert translator.language == "en"
    assert shell.lang_rail_btn.text() == translator.t("platform.rail_language")

    # Narrow window collapses to icon-only while preserving icon & tooltip
    shell.resize(900, 640)
    QApplication.processEvents()
    assert shell.lang_rail_btn.text() == ""
    assert not shell.lang_rail_btn.icon().isNull()
    assert shell.lang_rail_btn.toolTip() == translator.t("platform.cmd_toggle_language")
    shell.close()


def test_scheduler_time_pickers_hover_qss_notes_height_and_date_sort(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """TaskEditorDialog and Dashboard cover wider time pickers, hover QSS, notes & sort."""
    for theme in ("dark", "light"):
        qss = load_stylesheet(theme)
        assert "QComboBox:hover" in qss
        assert "QComboBox::drop-down:hover" in qss
        assert "QDateEdit:hover" in qss
        assert "QComboBox QLineEdit" in qss

    translator = Translator("vi")
    dlg = TaskEditorDialog(translator, theme_name="dark")
    qtbot.addWidget(dlg)
    assert dlg.due_edit.minimumWidth() >= 140
    assert dlg.hour_combo.minimumWidth() >= 80
    assert dlg.minute_combo.minimumWidth() >= 80
    assert dlg.notes_edit.minimumHeight() >= 160
    assert dlg.notes_edit.maximumHeight() > 1000

    dlg.md_path_edit.setText(str(tmp_path / "guide.md"))
    assert dlg.notes_edit.maximumHeight() <= 160
    dlg.md_path_edit.clear()
    assert dlg.notes_edit.minimumHeight() >= 160
    assert dlg.notes_edit.maximumHeight() > 1000

    # Dashboard: dynamic notes height & date sorting on To-do items
    clock = [datetime(2026, 12, 10, 9, 0, 0).astimezone()]
    mod = SchedulerModule(
        translator=translator,
        settings=AppSettings(language="vi", theme="dark"),
        store_dir=tmp_path / "sched_ui",
        open_note_cb=lambda _: None,
        open_md_paths_cb=list,
        now_fn=lambda: clock[0],
    )
    qtbot.addWidget(mod)
    md_file = tmp_path / "linked.md"
    md_file.write_text("# Plan\n- Step 1\n", encoding="utf-8")

    mod.service.create_task(title="Old Todo", notes="Many lines without md")
    clock[0] = clock[0] + timedelta(days=5)
    mod.service.create_task(
        title="New Todo With MD", notes="Short note", linked_md_path=str(md_file)
    )

    view = mod.dashboard_view
    view.set_bucket("todo")
    mod.resize(1366, 768)
    mod.show()
    QApplication.processEvents()

    # Sort ascending: Old Todo (no .md) first
    view.set_sort_order(TaskSortOrder.DATE_ASC)
    titles_asc = [
        view.task_list.item(i).text().splitlines()[0] for i in range(view.task_list.count())
    ]
    assert titles_asc == ["Old Todo", "New Todo With MD"]
    # Select row 0 (Old Todo, without .md) — refresh_tasks preserves prior selection on re-sort
    view.task_list.setCurrentRow(0)
    QApplication.processEvents()
    assert view.detail_notes_val.minimumHeight() >= 200
    assert view.detail_notes_val.maximumHeight() > 1000
    assert "2026-12-10" in view.detail_meta_lbl.text()

    # Sort descending: New Todo With MD first (compact notes height)
    idx_desc = view.sort_combo.findData(TaskSortOrder.DATE_DESC.value)
    assert idx_desc >= 0
    view.sort_combo.setCurrentIndex(idx_desc)
    QApplication.processEvents()
    titles_desc = [
        view.task_list.item(i).text().splitlines()[0] for i in range(view.task_list.count())
    ]
    assert titles_desc == ["New Todo With MD", "Old Todo"]
    view.task_list.setCurrentRow(0)
    QApplication.processEvents()
    assert view.detail_notes_val.maximumHeight() <= 140

    # Retranslation updates sort_combo items cleanly
    vi_desc = view.sort_combo.itemText(idx_desc)
    translator.set_language("en")
    assert view.sort_combo.itemText(idx_desc) != vi_desc
    assert "Newest" in view.sort_combo.itemText(idx_desc)
    mod.shutdown()
