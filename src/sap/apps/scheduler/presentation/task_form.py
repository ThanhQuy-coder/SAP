"""Submit validated Scheduler forms through one create/edit path."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtWidgets import QDialog, QWidget

from sap.apps.scheduler.application import SchedulerService
from sap.apps.scheduler.core import ScheduledTask
from sap.apps.scheduler.presentation.task_dialog import TaskEditorDialog
from sap.presentation.i18n import Translator


class TaskFormController:
    def __init__(
        self,
        translator: Translator,
        service: SchedulerService,
        open_md_paths_cb: Callable[[], list[Path]] | None,
    ) -> None:
        self._translator = translator
        self._service = service
        self._open_md_paths_cb = open_md_paths_cb

    def run(
        self, parent: QWidget, theme: str, *, existing: ScheduledTask | None, todo: bool
    ) -> ScheduledTask | None:
        dialog = TaskEditorDialog(
            self._translator,
            theme_name=theme,
            existing=existing,
            todo=todo,
            open_md_paths_cb=self._open_md_paths_cb,
            parent=parent,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.form_data is None:
            return None
        data = dialog.form_data
        save = (
            self._service.create_task
            if existing is None
            else partial(self._service.update_task, existing.task_id)
        )
        return save(
            title=data.title,
            due_at=data.due_at,
            notes=data.notes,
            priority=data.priority,
            recurrence=data.recurrence,
            linked_md_path=data.linked_md_path,
        )
