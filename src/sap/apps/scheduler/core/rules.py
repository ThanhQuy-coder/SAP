"""Pure-Python scheduling, recurrence, classification, and filtering rules."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sap.apps.scheduler.core.models import (
    DashboardCounts,
    ScheduledTask,
    TaskPriority,
    TaskRecurrence,
    TaskSortOrder,
    parse_iso_datetime,
)

_PRIORITY_RANK: dict[TaskPriority, int] = {
    TaskPriority.HIGH: 0,
    TaskPriority.MEDIUM: 1,
    TaskPriority.LOW: 2,
}


def compute_next_occurrence(
    due_dt: datetime,
    recurrence: TaskRecurrence,
    *,
    after: datetime,
) -> datetime | None:
    """Return the next scheduled datetime strictly after ``after``, or None if ONCE."""
    if recurrence is TaskRecurrence.ONCE:
        return None

    candidate = due_dt
    if recurrence is TaskRecurrence.DAILY:
        while candidate <= after:
            candidate += timedelta(days=1)
        return candidate

    if recurrence is TaskRecurrence.WEEKDAYS:
        while candidate <= after or candidate.weekday() >= 5:
            candidate += timedelta(days=1)
        return candidate

    if recurrence is TaskRecurrence.WEEKLY:
        while candidate <= after:
            candidate += timedelta(days=7)
        return candidate

    return None


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt
    local_tz = datetime.now().astimezone().tzinfo or UTC
    return dt.replace(tzinfo=local_tz)


def classify_task(task: ScheduledTask, *, now: datetime) -> str:
    """Classify a task into ``completed | todo | overdue | today | upcoming``."""
    if task.completed:
        return "completed"

    ref_now = _ensure_aware(now)
    trigger = task.effective_trigger_dt()
    if trigger is None:
        return "todo"
    trigger = trigger.astimezone(ref_now.tzinfo)
    if trigger <= ref_now:
        return "overdue"
    if trigger.date() == ref_now.date():
        return "today"
    return "upcoming"


def is_task_due_for_notification(task: ScheduledTask, *, now: datetime) -> bool:
    """Return True if an active task reached its trigger instant and was not yet notified."""
    if task.completed:
        return False
    ref_now = _ensure_aware(now)
    trigger = task.effective_trigger_dt()
    if trigger is None:
        return False
    trigger = trigger.astimezone(ref_now.tzinfo)
    if trigger > ref_now:
        return False
    if not task.last_notified_at:
        return True
    try:
        last_notified = parse_iso_datetime(task.last_notified_at).astimezone(ref_now.tzinfo)
        return last_notified < trigger
    except ValueError:
        return True


def compute_dashboard_counts(
    tasks: Sequence[ScheduledTask],
    *,
    now: datetime,
) -> DashboardCounts:
    """Compute KPI counters for the Work Scheduler dashboard."""
    todo = 0
    today = 0
    upcoming = 0
    overdue = 0
    completed = 0
    for task in tasks:
        bucket = classify_task(task, now=now)
        if bucket == "completed":
            completed += 1
        elif bucket == "overdue":
            overdue += 1
        elif bucket == "today":
            today += 1
        elif bucket == "todo":
            todo += 1
        else:
            upcoming += 1
    return DashboardCounts(
        today=today,
        upcoming=upcoming,
        overdue=overdue,
        completed=completed,
        todo=todo,
        total_active=todo + today + upcoming + overdue,
    )


def _task_sort_datetime(task: ScheduledTask) -> datetime:
    trigger = task.effective_trigger_dt()
    if trigger is not None:
        return trigger
    for raw in (task.created_at, task.updated_at):
        if raw:
            try:
                return parse_iso_datetime(raw)
            except ValueError:
                continue
    return datetime.min.replace(tzinfo=UTC)


def filter_and_sort_tasks(
    tasks: Sequence[ScheduledTask],
    *,
    bucket: str = "all",
    query: str = "",
    sort_by: TaskSortOrder | str = TaskSortOrder.DEFAULT,
    now: datetime,
) -> list[ScheduledTask]:
    """Filter tasks by bucket (all/todo/today/upcoming/overdue/completed) and sort order."""
    needle = query.strip().casefold()
    matched: list[ScheduledTask] = []

    for task in tasks:
        cls_bucket = classify_task(task, now=now)
        if bucket != "all":
            if bucket == "today":
                if cls_bucket not in {"today", "overdue"}:
                    continue
            elif cls_bucket != bucket:
                continue

        if needle:
            haystack = f"{task.title} {task.notes} {task.linked_md_path}".casefold()
            if needle not in haystack:
                continue
        matched.append(task)

    order = sort_by if isinstance(sort_by, TaskSortOrder) else TaskSortOrder.from_str(sort_by)
    if order is TaskSortOrder.DATE_ASC:
        matched.sort(
            key=lambda item: (
                _task_sort_datetime(item).astimezone(UTC),
                _PRIORITY_RANK.get(item.priority, 1),
                item.title.casefold(),
            )
        )
        return matched

    if order is TaskSortOrder.DATE_DESC:
        matched.sort(
            key=lambda item: (
                -_task_sort_datetime(item).timestamp(),
                _PRIORITY_RANK.get(item.priority, 1),
                item.title.casefold(),
            )
        )
        return matched

    def _sort_key(item: ScheduledTask) -> tuple[int, datetime, int, str]:
        cls_bucket = classify_task(item, now=now)
        state_order = {
            "overdue": 0,
            "today": 1,
            "upcoming": 2,
            "todo": 3,
            "completed": 4,
        }.get(cls_bucket, 2)
        return (
            state_order,
            item.effective_trigger_dt() or datetime.max.replace(tzinfo=UTC),
            _PRIORITY_RANK.get(item.priority, 1),
            item.title.casefold(),
        )

    matched.sort(key=_sort_key)
    return matched
