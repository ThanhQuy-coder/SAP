"""Presentation exports for SAP Work Scheduler."""

from sap.apps.scheduler.presentation.reminder_dialog import ReminderPopupDialog
from sap.apps.scheduler.presentation.scheduler_module import SchedulerModule
from sap.apps.scheduler.presentation.scheduler_view import SchedulerDashboardView
from sap.apps.scheduler.presentation.task_dialog import TaskEditorDialog, TaskFormData

__all__ = [
    "ReminderPopupDialog",
    "SchedulerDashboardView",
    "SchedulerModule",
    "TaskEditorDialog",
    "TaskFormData",
]
