"""Check shell and tool behavior after extracting the phase 4 widgets."""

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QDialog
from pytestqt.qtbot import QtBot

from sap.application import AppSettings, SettingsService
from sap.apps.scheduler.core import TaskPriority, TaskRecurrence
from sap.apps.scheduler.presentation.scheduler_module import SchedulerModule
from sap.apps.scheduler.presentation.task_dialog import TaskFormData
from sap.apps.scratchpad.presentation.scratchpad_module import ScratchpadModule
from sap.platform.shell_window import MainShellWindow
from sap.presentation.i18n import Translator


def test_tray_menu_shortcuts_and_notification_routing(qtbot: QtBot, tmp_path: Path) -> None:
    translator = Translator("en")
    settings = AppSettings(language="en")
    # Keep the real Qt actions but replace only the OS tray during offscreen tests.
    with (
        patch("sap.platform.shell_tray.os") as os_stub,
        patch("sap.platform.shell_tray.QSystemTrayIcon") as icon,
    ):
        os_stub.environ = {}
        icon.isSystemTrayAvailable.return_value = True
        icon.return_value.isVisible.return_value = True
        shell = MainShellWindow(
            translator=translator,
            settings=settings,
            settings_service=SettingsService(tmp_path / "settings.json"),
        )
        qtbot.addWidget(shell)
        scheduler = SchedulerModule(
            translator=translator, settings=settings, store_dir=tmp_path / "tasks"
        )
        shell.register_module(ScratchpadModule(translator=translator, settings=settings))
        shell.register_module(scheduler)
        shell.activate_module("scratchpad")
        keys = {sc.key().toString(): sc for sc in shell._shortcuts}
        assert len(keys) == len(shell._shortcuts) == 8
        keys["Ctrl+2"].activated.emit()
        assert shell.active_module_id == "scheduler"
        keys["Ctrl+1"].activated.emit()
        assert shell.active_module_id == "scratchpad"
        action = shell._tray._tray_scheduler_act
        assert action is not None and action.isVisible()
        for language in ("vi", "en"):
            shell.apply_language(language)
            assert action.text() == translator.t("platform.module_scheduler")
        action.trigger()
        assert shell.active_module_id == "scheduler"
        callback = Mock()
        shell.show_system_notification("Title", "Message", on_clicked=callback)
        icon.return_value.showMessage.assert_called_once()
        shell._tray._on_tray_message_clicked()
        shell._tray._on_tray_message_clicked()
        callback.assert_called_once_with()
        shell.quit_application()
        icon.return_value.hide.assert_called_once()


def test_scratchpad_live_language_and_timer_shutdown(qtbot: QtBot) -> None:
    translator = Translator("en")
    module = ScratchpadModule(translator=translator, settings=AppSettings(language="en"))
    qtbot.addWidget(module)
    module.open_tab(1)
    module.jwt_input_edit.setPlainText("invalid")
    module.open_tab(2)
    module.diff_left_edit.setPlainText("one")
    module.diff_right_edit.setPlainText("two")
    module.diff_unified_btn.click()
    qtbot.waitUntil(lambda: "two" in module.diff_output_browser.toPlainText())
    for language, theme in (("vi", "light"), ("en", "dark")):
        translator.set_language(language)
        module.on_theme_changed(theme)
        assert module.jwt_input_lbl.text() == translator.t("scratchpad.jwt_input_label")
        assert module.diff_left_lbl.text() == translator.t("scratchpad.diff_left_label")
        assert module.jwt_input_edit.toPlainText() == "invalid"
        assert module.diff_unified_btn.isChecked()
        assert "two" in module.diff_output_browser.toPlainText()
    module.diff_left_edit.setPlainText("pending")
    assert module.diff_tab._diff_timer.isActive()
    module.shutdown()
    assert not module.diff_tab._diff_timer.isActive()


def test_task_form_create_edit_cancel_and_reminder(qtbot: QtBot, tmp_path: Path) -> None:
    translator = Translator("en")
    scheduler = SchedulerModule(translator=translator, settings=AppSettings(), store_dir=tmp_path)
    qtbot.addWidget(scheduler)
    view = scheduler.dashboard_view
    view.set_bucket("todo")
    data = TaskFormData("first", "", "notes", TaskPriority.HIGH, TaskRecurrence.ONCE, "")
    with patch("sap.apps.scheduler.presentation.task_form.TaskEditorDialog") as dialog:
        form = dialog.return_value
        form.exec.return_value = QDialog.DialogCode.Accepted
        form.form_data = data
        view.open_new_task_dialog()
        assert dialog.call_args.kwargs["todo"]
        task = scheduler.service.list_tasks()[0]
        form.form_data = replace(
            data, title="scheduled", due_at=datetime.now().astimezone() - timedelta(minutes=1)
        )
        view.edit_btn.click()
        assert dialog.call_args.kwargs["existing"].task_id == task.task_id
        assert view._active_bucket == "all"
        assert view.detail_title_lbl.text() == "scheduled"
        form.exec.return_value = QDialog.DialogCode.Rejected
        view.open_new_task_dialog()
        assert len(scheduler.service.list_tasks()) == 1
    for language in ("vi", "en"):
        translator.set_language(language)
        assert view.detail_notes_lbl.text() == translator.t("scheduler.field_notes")
        assert view.detail_notes_val.toPlainText() == "notes"
    assert [item.task_id for item in scheduler.check_due_reminders()] == [task.task_id]
    assert scheduler.check_due_reminders() == []
    scheduler.shutdown()
