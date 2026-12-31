"""Application service orchestrating Work Scheduler CRUD, recurrence, snooze, and polling."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta

from sap.apps.scheduler.core import (
    DashboardCounts,
    ScheduledTask,
    TaskPriority,
    TaskRecurrence,
    TaskSortOrder,
    TaskStorePort,
    compute_dashboard_counts,
    compute_next_occurrence,
    filter_and_sort_tasks,
    format_iso_datetime,
    is_task_due_for_notification,
    parse_iso_datetime,
)


def _local_now() -> datetime:
    return datetime.now().astimezone()


def _format_due(value: datetime | str) -> str:
    """An empty string explicitly removes a schedule. Omitted updates preserve it."""
    if value == "":
        return ""
    return format_iso_datetime(value if isinstance(value, datetime) else parse_iso_datetime(value))


class SchedulerService:
    """Use-case service managing scheduled tasks and due notification polling."""

    def __init__(
        self,
        store: TaskStorePort,
        *,
        now_fn: Callable[[], datetime] = _local_now,
    ) -> None:
        self._store = store
        self._now_fn = now_fn
        self._tasks: dict[str, ScheduledTask] = {}
        self.load_failed = False
        self.reload()

    def reload(self) -> None:
        """Reload persisted tasks from storage."""
        try:
            tasks = self._store.load_tasks()
        except (OSError, ValueError, TypeError, OverflowError):
            self.load_failed = True
            return
        self._tasks = {task.task_id: task for task in tasks}
        self.load_failed = False

    def _commit(self, candidate: dict[str, ScheduledTask]) -> None:
        if self.load_failed:
            raise OSError("Refusing to overwrite unreadable task storage")
        # Publish the new snapshot only after the atomic replace succeeds.
        self._store.save_tasks(list(candidate.values()))
        self._tasks = candidate

    def list_tasks(self) -> list[ScheduledTask]:
        """Return shallow copies of all scheduled tasks."""
        return [replace(task) for task in self._tasks.values()]

    def get_task(self, task_id: str) -> ScheduledTask | None:
        """Return a shallow copy of task ``task_id``, or None if absent."""
        task = self._tasks.get(task_id)
        return replace(task) if task is not None else None

    def create_task(
        self,
        *,
        title: str,
        due_at: datetime | str = "",
        notes: str = "",
        priority: TaskPriority = TaskPriority.MEDIUM,
        recurrence: TaskRecurrence = TaskRecurrence.ONCE,
        linked_md_path: str = "",
    ) -> ScheduledTask:
        """Create and atomically persist a new scheduled work task."""
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Task title cannot be empty")
        due_iso = _format_due(due_at)
        now_iso = format_iso_datetime(self._now_fn())
        task = ScheduledTask(
            task_id=str(uuid.uuid4()),
            title=clean_title,
            notes=notes.strip(),
            due_at=due_iso,
            priority=priority,
            recurrence=recurrence if due_iso else TaskRecurrence.ONCE,
            linked_md_path=linked_md_path.strip(),
            completed=False,
            completed_at=None,
            snoozed_until=None,
            last_notified_at=None,
            created_at=now_iso,
            updated_at=now_iso,
        )
        self._commit({**self._tasks, task.task_id: task})
        return replace(task)

    def update_task(
        self,
        task_id: str,
        *,
        title: str | None = None,
        due_at: datetime | str | None = None,
        notes: str | None = None,
        priority: TaskPriority | None = None,
        recurrence: TaskRecurrence | None = None,
        linked_md_path: str | None = None,
    ) -> ScheduledTask:
        """Update an existing task and reset snooze/notification when schedule changes."""
        existing = self._tasks.get(task_id)
        if existing is None:
            raise KeyError(f"Unknown task_id: {task_id}")

        new_title = existing.title if title is None else title.strip()
        if not new_title:
            raise ValueError("Task title cannot be empty")

        new_due = existing.due_at if due_at is None else _format_due(due_at)
        due_changed = new_due != existing.due_at
        new_recurrence = existing.recurrence if recurrence is None else recurrence

        updated = replace(
            existing,
            title=new_title,
            notes=existing.notes if notes is None else notes.strip(),
            due_at=new_due,
            priority=existing.priority if priority is None else priority,
            recurrence=new_recurrence if new_due else TaskRecurrence.ONCE,
            linked_md_path=(
                existing.linked_md_path if linked_md_path is None else linked_md_path.strip()
            ),
            snoozed_until=None if due_changed else existing.snoozed_until,
            last_notified_at=None if due_changed else existing.last_notified_at,
            updated_at=format_iso_datetime(self._now_fn()),
        )
        self._commit({**self._tasks, task_id: updated})
        return replace(updated)

    def delete_task(self, task_id: str) -> bool:
        """Delete a task permanently and persist immediately."""
        candidate = self._tasks.copy()
        removed = candidate.pop(task_id, None)
        if removed is None:
            return False
        self._commit(candidate)
        return True

    def complete_task(self, task_id: str) -> ScheduledTask:
        """Complete a one-time task or advance a recurring task to its next occurrence."""
        existing = self._tasks.get(task_id)
        if existing is None:
            raise KeyError(f"Unknown task_id: {task_id}")

        now = self._now_fn()
        now_iso = format_iso_datetime(now)
        next_dt = None
        if existing.due_at:
            next_dt = compute_next_occurrence(
                parse_iso_datetime(existing.due_at),
                existing.recurrence,
                after=now,
            )
        if next_dt is not None:
            updated = replace(
                existing,
                due_at=format_iso_datetime(next_dt),
                completed=False,
                completed_at=now_iso,
                snoozed_until=None,
                last_notified_at=None,
                updated_at=now_iso,
            )
        else:
            updated = replace(
                existing,
                completed=True,
                completed_at=now_iso,
                snoozed_until=None,
                updated_at=now_iso,
            )
        self._commit({**self._tasks, task_id: updated})
        return replace(updated)

    def reopen_task(self, task_id: str) -> ScheduledTask:
        """Mark a completed task active again."""
        existing = self._tasks.get(task_id)
        if existing is None:
            raise KeyError(f"Unknown task_id: {task_id}")
        now_iso = format_iso_datetime(self._now_fn())
        updated = replace(
            existing,
            completed=False,
            completed_at=None,
            last_notified_at=None,
            updated_at=now_iso,
        )
        self._commit({**self._tasks, task_id: updated})
        return replace(updated)

    def snooze_task(self, task_id: str, minutes: int = 15) -> ScheduledTask:
        """Defer task reminder by ``minutes`` from current local time."""
        existing = self._tasks.get(task_id)
        if existing is None:
            raise KeyError(f"Unknown task_id: {task_id}")
        if not existing.due_at:
            return replace(existing)
        clamped = max(1, min(1440, int(minutes)))
        now = self._now_fn()
        target = now + timedelta(minutes=clamped)
        updated = replace(
            existing,
            completed=False,
            snoozed_until=format_iso_datetime(target),
            last_notified_at=None,
            updated_at=format_iso_datetime(now),
        )
        self._commit({**self._tasks, task_id: updated})
        return replace(updated)

    def poll_due_tasks(self) -> list[ScheduledTask]:
        """Return tasks newly due at ``now_fn()`` and mark them notified atomically."""
        now = self._now_fn()
        now_iso = format_iso_datetime(now)
        due_list: list[ScheduledTask] = []
        candidate = self._tasks.copy()

        for task_id, task in list(self._tasks.items()):
            if is_task_due_for_notification(task, now=now):
                marked = replace(task, last_notified_at=now_iso)
                candidate[task_id] = marked
                due_list.append(replace(marked))

        if due_list:
            self._commit(candidate)
        return due_list

    def dashboard_counts(self) -> DashboardCounts:
        """Return KPI counts across all persisted tasks."""
        return compute_dashboard_counts(list(self._tasks.values()), now=self._now_fn())

    def filtered_tasks(
        self,
        bucket: str = "all",
        query: str = "",
        sort_by: TaskSortOrder | str = TaskSortOrder.DEFAULT,
    ) -> list[ScheduledTask]:
        """Return sorted tasks filtered by dashboard bucket, search query, and sort order."""
        return filter_and_sort_tasks(
            list(self._tasks.values()),
            bucket=bucket,
            query=query,
            sort_by=sort_by,
            now=self._now_fn(),
        )
