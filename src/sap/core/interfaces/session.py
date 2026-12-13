"""Port protocol for OS lock/sleep session monitoring."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol


class SessionMonitorPort(Protocol):
    """Monitors OS lock/sleep events and notifies the application to lock."""

    def start(self, on_lock_requested: Callable[[], None]) -> None:
        """Start listening for OS session lock or power suspend notifications."""
        ...

    def stop(self) -> None:
        """Stop monitoring OS session events and release native resources."""
        ...
