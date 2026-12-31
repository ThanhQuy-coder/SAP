"""AppModulePort adapter hosting SAP Work Scheduler inside MainShellWindow."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from sap.apps.scheduler.application import SchedulerService
from sap.apps.scheduler.core import ScheduledTask
from sap.apps.scheduler.infrastructure import JsonTaskStoreAdapter
from sap.apps.scheduler.presentation.reminder_dialog import ReminderPopupDialog
from sap.apps.scheduler.presentation.scheduler_view import SchedulerDashboardView
from sap.platform.app_module import CommandAction, ModuleBadge
from sap.platform.settings_service import AppSettings, default_scheduler_dir
from sap.presentation.i18n import Translator


class SchedulerModule(QWidget):
    """Independent AppModulePort implementation for Windows Work Scheduler."""

    badge_changed = Signal()
    reminder_due = Signal(object)  # ScheduledTask

    def __init__(
        self,
        *,
        translator: Translator,
        settings: AppSettings,
        store_dir: Path | None = None,
        open_note_cb: Callable[[Path], None] | None = None,
        open_md_paths_cb: Callable[[], list[Path]] | None = None,
        now_fn: Callable[[], datetime] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._settings = settings
        self._open_note_cb = open_note_cb
        self._open_popups: list[ReminderPopupDialog] = []

        store = JsonTaskStoreAdapter(
            store_dir if store_dir is not None else default_scheduler_dir()
        )
        self.service = (
            SchedulerService(store, now_fn=now_fn)
            if now_fn is not None
            else SchedulerService(store)
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.dashboard_view = SchedulerDashboardView(
            translator,
            self.service,
            theme_name=settings.theme,
            open_md_paths_cb=open_md_paths_cb,
            parent=self,
        )
        self._storage_notice = QLabel(self)
        self._storage_notice.setWordWrap(True)
        layout.addWidget(self._storage_notice)
        layout.addWidget(self.dashboard_view)
        self.dashboard_view.storage_failed.connect(self._show_storage_error)
        self._storage_notice.hide()
        if self.service.load_failed:
            self.dashboard_view.setEnabled(False)
            self._show_storage_error()

        self.dashboard_view.open_note_requested.connect(self._handle_open_note)
        self.dashboard_view.tasks_changed.connect(self._storage_notice.hide)
        self.dashboard_view.tasks_changed.connect(self.badge_changed.emit)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(5_000)
        self._poll_timer.timeout.connect(self.check_due_reminders)
        if not self.service.load_failed:
            self._poll_timer.start()

    def _show_storage_error(self) -> None:
        key = "scheduler.load_failed" if self.service.load_failed else "scheduler.save_failed"
        self._storage_notice.setText(self._translator.t(key))
        self._storage_notice.show()

    @property
    def module_id(self) -> str:
        """Unique stable identifier for Work Scheduler."""
        return "scheduler"

    @property
    def title_key(self) -> str:
        """i18n translation key for module display name."""
        return "platform.module_scheduler"

    @property
    def icon_name(self) -> str:
        """SVG icon stem under assets/icons."""
        return "calendar_clock"

    def widget(self) -> QWidget:
        """Return root QWidget hosted in MainShellWindow."""
        return self

    def on_activate(self) -> None:
        """Refresh dashboard state when switching to Work Scheduler."""
        self.dashboard_view.refresh_tasks()

    def on_deactivate(self) -> None:
        """Keep background due-reminder polling active while user works elsewhere."""

    def on_theme_changed(self, theme_name: str) -> None:
        """Propagate Dark/Light theme changes to Scheduler Dashboard."""
        self._settings.theme = theme_name
        self.dashboard_view.set_theme(theme_name)

    def on_language_changed(self, language: str) -> None:
        """Keep language synchronized and refresh rail badge."""
        self._settings.language = language
        if not self._storage_notice.isHidden():
            self._show_storage_error()
        self.badge_changed.emit()

    def on_settings_updated(self, settings: AppSettings) -> None:
        """Propagate updated settings snapshot."""
        self._settings = settings
        self.dashboard_view.set_theme(settings.theme)

    def command_actions(self) -> list[CommandAction]:
        """Expose Work Scheduler actions to the global Command Palette."""
        t = self._translator.t
        if self.service.load_failed:
            return []
        cat = t("platform.cmd_category_scheduler")
        return [
            CommandAction(
                action_id="scheduler.new_task",
                title=f"{cat}: {t('scheduler.new_btn')}",
                shortcut="Ctrl+N",
                callback=self.dashboard_view.open_new_task_dialog,
                category=cat,
            ),
            CommandAction(
                action_id="scheduler.filter_today",
                title=f"{cat}: {t('scheduler.filter_today')}",
                callback=lambda: self.dashboard_view.set_bucket("today"),
                category=cat,
            ),
            CommandAction(
                action_id="scheduler.filter_overdue",
                title=f"{cat}: {t('scheduler.filter_overdue')}",
                callback=lambda: self.dashboard_view.set_bucket("overdue"),
                category=cat,
            ),
        ]

    def badge_state(self) -> ModuleBadge | None:
        """Show overdue count pill on Activity Rail when urgent tasks exist."""
        counts = self.service.dashboard_counts()
        if counts.overdue <= 0:
            return None
        return ModuleBadge(
            text=str(counts.overdue),
            tone="dirty",
            tooltip=self._translator.t("scheduler.badge_overdue", count=counts.overdue),
        )

    def can_close(self) -> bool:
        """Always safe to close."""
        return True

    def shutdown(self) -> None:
        """Stop polling timer and close open reminder popups cleanly."""
        self._poll_timer.stop()
        for popup in list(self._open_popups):
            popup.close()
        self._open_popups.clear()

    def check_due_reminders(self) -> list[ScheduledTask]:
        """Poll due tasks, emit ``reminder_due``, and refresh badge/list."""
        if self.service.load_failed:
            return []
        try:
            due = self.service.poll_due_tasks()
        except OSError:
            self._show_storage_error()
            return []
        if due:
            self._storage_notice.hide()
            self.dashboard_view.refresh_tasks()
            self.badge_changed.emit()
            for task in due:
                self.reminder_due.emit(task)
        return due

    def show_reminder_popup(self, task: ScheduledTask) -> ReminderPopupDialog:
        """Open a non-blocking reminder popup linked to the task's Markdown note."""
        dlg = ReminderPopupDialog(
            self._translator,
            task,
            theme_name=self._settings.theme,
            parent=self,
        )
        dlg.open_note_requested.connect(lambda _tid, path: self._handle_open_note(path))
        dlg.complete_requested.connect(lambda tid: self._save_popup(dlg, tid))
        dlg.snooze_requested.connect(lambda tid, minutes: self._save_popup(dlg, tid, minutes))
        dlg.finished.connect(lambda _res, d=dlg: self._discard_popup(d))
        self._open_popups.append(dlg)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def _discard_popup(self, dlg: ReminderPopupDialog) -> None:
        if dlg in self._open_popups:
            self._open_popups.remove(dlg)

    def _save_popup(
        self, dlg: ReminderPopupDialog, task_id: str, minutes: int | None = None
    ) -> None:
        # The popup owns the retry action even when the dashboard is hidden.
        if self.service.get_task(task_id) is not None:
            try:
                if minutes is None:
                    self.service.complete_task(task_id)
                else:
                    self.service.snooze_task(task_id, minutes=minutes)
            except OSError:
                self._show_storage_error()
                dlg.storage_notice.setText(self._storage_notice.text())
                dlg.storage_notice.show()
                return
            self._storage_notice.hide()
            self.dashboard_view.refresh_tasks(select_task_id=task_id)
            self.badge_changed.emit()
        dlg.close()

    def _handle_open_note(self, path_obj: object) -> None:
        if isinstance(path_obj, Path) and self._open_note_cb is not None:
            self._open_note_cb(path_obj)
