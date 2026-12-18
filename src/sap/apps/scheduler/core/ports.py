"""Port protocols for SAP Work Scheduler persistence."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from sap.apps.scheduler.core.models import ScheduledTask


@runtime_checkable
class TaskStorePort(Protocol):
    """Persistence contract for local work scheduler tasks."""

    def load_tasks(self) -> list[ScheduledTask]:
        """Load persisted scheduled tasks from local storage."""
        ...

    def save_tasks(self, tasks: Sequence[ScheduledTask]) -> None:
        """Persist the full list of scheduled tasks atomically."""
        ...
