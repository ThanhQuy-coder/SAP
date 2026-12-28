"""Pure-Python domain models for SAP Work Scheduler."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum


class TaskPriority(StrEnum):
    """Priority levels for scheduled work items."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

    @classmethod
    def from_str(cls, raw: str) -> TaskPriority:
        """Parse priority string safely with MEDIUM fallback."""
        try:
            return cls(raw.strip().lower())
        except ValueError:
            return cls.MEDIUM


class TaskRecurrence(StrEnum):
    """Supported recurrence schedules."""

    ONCE = "once"
    DAILY = "daily"
    WEEKDAYS = "weekdays"
    WEEKLY = "weekly"

    @classmethod
    def from_str(cls, raw: str) -> TaskRecurrence:
        """Parse recurrence string safely with ONCE fallback."""
        try:
            return cls(raw.strip().lower())
        except ValueError:
            return cls.ONCE


class TaskSortOrder(StrEnum):
    """Supported sort orders for the Work Scheduler task list."""

    DEFAULT = "default"
    DATE_ASC = "date_asc"
    DATE_DESC = "date_desc"

    @classmethod
    def from_str(cls, raw: str) -> TaskSortOrder:
        """Parse sort order string safely with DEFAULT fallback."""
        try:
            return cls(raw.strip().lower())
        except ValueError:
            return cls.DEFAULT


def parse_iso_datetime(raw: str) -> datetime:
    """Parse an ISO-8601 timestamp into a timezone-aware local datetime."""
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    local_tz = datetime.now().astimezone().tzinfo or UTC
    if dt.tzinfo is None:
        return dt.replace(tzinfo=local_tz)
    return dt.astimezone(local_tz)


def format_iso_datetime(dt: datetime) -> str:
    """Serialize a datetime into an ISO-8601 string with local timezone offset."""
    if dt.tzinfo is None:
        local_tz = datetime.now().astimezone().tzinfo or UTC
        dt = dt.replace(tzinfo=local_tz)
    return dt.isoformat(timespec="seconds")


@dataclass(slots=True)
class ScheduledTask:
    """One scheduled work reminder optionally linked to a local Markdown note."""

    task_id: str
    title: str
    notes: str
    due_at: str  # Empty for an unscheduled to-do.
    priority: TaskPriority = TaskPriority.MEDIUM
    recurrence: TaskRecurrence = TaskRecurrence.ONCE
    linked_md_path: str = ""
    completed: bool = False
    completed_at: str | None = None
    snoozed_until: str | None = None
    last_notified_at: str | None = None
    created_at: str = ""
    updated_at: str = ""

    def effective_trigger_dt(self) -> datetime | None:
        """Return active trigger datetime (snoozed_until if later than due_at)."""
        if not self.due_at:
            return None
        due_dt = parse_iso_datetime(self.due_at)
        if self.snoozed_until:
            try:
                snooze_dt = parse_iso_datetime(self.snoozed_until)
                if snooze_dt > due_dt:
                    return snooze_dt
            except ValueError:
                pass
        return due_dt

    def to_dict(self) -> dict[str, object]:
        """Serialize task into a JSON-compatible dict."""
        return {
            "task_id": self.task_id,
            "title": self.title,
            "notes": self.notes,
            "due_at": self.due_at,
            "priority": self.priority.value,
            "recurrence": self.recurrence.value,
            "linked_md_path": self.linked_md_path,
            "completed": self.completed,
            "completed_at": self.completed_at,
            "snoozed_until": self.snoozed_until,
            "last_notified_at": self.last_notified_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> ScheduledTask:
        """Deserialize a ScheduledTask safely from a JSON dict."""
        due_raw = str(data.get("due_at", "")).strip()
        if "due_at" not in data:
            raise ValueError("Missing due_at")
        if due_raw:
            parse_iso_datetime(due_raw)

        title = str(data.get("title", "")).strip()
        if not title:
            raise ValueError("Missing title")

        task_id = str(data.get("task_id", "")).strip()
        if not task_id:
            raise ValueError("Missing task_id")

        completed_raw = data.get("completed_at")
        snoozed_raw = data.get("snoozed_until")
        notified_raw = data.get("last_notified_at")

        return cls(
            task_id=task_id,
            title=title,
            notes=str(data.get("notes", "")),
            due_at=due_raw,
            priority=TaskPriority.from_str(str(data.get("priority", "medium"))),
            recurrence=TaskRecurrence.from_str(str(data.get("recurrence", "once"))),
            linked_md_path=str(data.get("linked_md_path", "")).strip(),
            completed=bool(data.get("completed", False)),
            completed_at=str(completed_raw) if completed_raw else None,
            snoozed_until=str(snoozed_raw) if snoozed_raw else None,
            last_notified_at=str(notified_raw) if notified_raw else None,
            created_at=str(data.get("created_at", due_raw)),
            updated_at=str(data.get("updated_at", due_raw)),
        )


@dataclass(frozen=True, slots=True)
class DashboardCounts:
    """Aggregated counts displayed on the Scheduler KPI summary strip."""

    today: int
    upcoming: int
    overdue: int
    completed: int
    total_active: int
    todo: int = 0
