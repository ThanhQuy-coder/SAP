"""Regression checks for rejected saves, conflicting edits and unreadable stores."""

from pathlib import Path
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox
from pytestqt.qtbot import QtBot

from sap.application import AppSettings, SettingsService
from sap.apps.notepad.core import DocumentStorageError
from sap.apps.notepad.presentation import NotepadModule
from sap.apps.scheduler.application import SchedulerService
from sap.apps.scheduler.infrastructure import JsonTaskStoreAdapter
from sap.apps.scheduler.presentation.scheduler_module import SchedulerModule
from sap.presentation.i18n import Translator


@pytest.mark.parametrize(
    "raw", ["{", "[]", '{"tasks": [null]}', '{"schema_version": 2, "tasks": []}']
)
def test_scheduler_preserves_unreadable_store(tmp_path: Path, raw: str, qtbot: QtBot) -> None:
    path = tmp_path / "tasks.json"
    path.write_text(raw, encoding="utf8")
    mod = SchedulerModule(translator=Translator("en"), settings=AppSettings(), store_dir=tmp_path)
    qtbot.addWidget(mod)
    assert not mod.dashboard_view.isEnabled()
    assert not mod.command_actions()
    with pytest.raises(OSError):
        mod.service.create_task(title="blocked")
    assert mod.service.list_tasks() == []
    assert path.read_text(encoding="utf8") == raw


def test_scheduler_failed_commit_preserves_memory_and_disk(tmp_path: Path) -> None:
    store = JsonTaskStoreAdapter(tmp_path)
    service = SchedulerService(store)
    task = service.create_task(title="original", due_at="2020-01-01T12:00:00")
    with patch.object(store, "save_tasks", side_effect=OSError("full")):
        with pytest.raises(OSError):
            service.create_task(title="lost")
        with pytest.raises(OSError):
            service.complete_task(task.task_id)
        with pytest.raises(OSError):
            service.delete_task(task.task_id)
        with pytest.raises(OSError):
            service.poll_due_tasks()
    assert service.list_tasks() == store.load_tasks() == [task]
    assert len(service.poll_due_tasks()) == 1


def test_notepad_conflict_and_failed_close(qtbot: QtBot, tmp_path: Path) -> None:
    settings = AppSettings()
    settings.notepad.auto_save = True
    mod = NotepadModule(
        translator=Translator("en"),
        settings=settings,
        settings_service=SettingsService(tmp_path / "settings.json"),
        session_dir=tmp_path / "sessions",
    )
    qtbot.addWidget(mod)
    view = mod.workspace_view
    path = tmp_path / "note.md"
    path.write_text("original", encoding="utf8")
    view.open_files([path])
    editor = view.current_editor()
    assert editor is not None
    editor.setPlainText("local")
    path.write_text("external", encoding="utf8")
    with patch.object(QMessageBox, "warning") as warning:
        assert view.run_auto_save() == 0
        assert not mod.can_close()
        assert path.read_text(encoding="utf8") == "external"
        view.keep_active_buffer()
        with patch.object(view._doc_svc, "save_document", side_effect=DocumentStorageError("full")):
            assert not mod.can_close()
        assert warning.call_count == 2
    assert editor.toPlainText() == "local"
    assert mod.can_close()
    assert path.read_text(encoding="utf8") == "local"


def test_partial_scheduler_reload_blocks_writes_until_recovery(tmp_path: Path) -> None:
    store = JsonTaskStoreAdapter(tmp_path)
    service = SchedulerService(store)
    original = service.create_task(title="first")
    raw = store.file_path.read_bytes()
    store.save_tasks([original, original])
    service.reload()
    assert service.load_failed
    with pytest.raises(OSError):
        service.delete_task(original.task_id)
    assert service.list_tasks() == [original]
    store.file_path.write_bytes(raw)
    service.reload()
    assert service.delete_task(original.task_id)


def test_save_as_keeps_original_and_rebinds_file_watcher(qtbot: QtBot, tmp_path: Path) -> None:
    mod = NotepadModule(
        translator=Translator("en"),
        settings=AppSettings(),
        settings_service=SettingsService(tmp_path / "settings.json"),
        session_dir=tmp_path / "sessions",
    )
    qtbot.addWidget(mod)
    view = mod.workspace_view
    original = tmp_path / "original.md"
    target = tmp_path / "copy.md"
    original.write_text("old", encoding="utf8")
    view.open_files([original])
    editor = view.current_editor()
    assert editor is not None
    editor.setPlainText("local")
    original.write_text("external", encoding="utf8")
    assert not view.save_current_tab()
    with patch(
        "PySide6.QtWidgets.QFileDialog.getSaveFileName",
        side_effect=[(str(original), ""), (str(target), ""), (str(target), "")],
    ):
        assert not view.save_current_tab_as()
        with (
            patch.object(view._doc_svc, "save_document", side_effect=DocumentStorageError("full")),
            patch.object(QMessageBox, "critical"),
        ):
            assert not view.save_current_tab_as()
        assert original in map(Path, view._watcher.files())
        assert view.save_current_tab_as()
    assert original.read_text(encoding="utf8") == "external"
    assert target.read_text(encoding="utf8") == "local"
    assert target in map(Path, view._watcher.files())
    assert original not in map(Path, view._watcher.files())
    editor.setPlainText("new")
    assert view.save_current_tab()
    assert target.read_text(encoding="utf8") == "new"


@pytest.mark.parametrize("snooze", [True, False])
def test_popup_retries_failed_save(qtbot: QtBot, tmp_path: Path, snooze: bool) -> None:
    mod = SchedulerModule(translator=Translator("en"), settings=AppSettings(), store_dir=tmp_path)
    qtbot.addWidget(mod)
    task = mod.service.create_task(title="retry", due_at="2020-01-01T12:00:00")
    popup = mod.show_reminder_popup(task)
    QApplication.processEvents()

    def submit() -> None:
        if snooze:
            popup._on_snooze(5)
        else:
            popup._on_done()

    with patch.object(JsonTaskStoreAdapter, "save_tasks", side_effect=OSError):
        submit()
    assert popup.isVisible() and popup.storage_notice.isVisible()
    assert mod.service.get_task(task.task_id) == task
    submit()
    QApplication.processEvents()
    assert popup not in mod._open_popups
    saved = SchedulerService(JsonTaskStoreAdapter(tmp_path)).get_task(task.task_id)
    assert saved is not None
    assert saved.snoozed_until if snooze else saved.completed_at
