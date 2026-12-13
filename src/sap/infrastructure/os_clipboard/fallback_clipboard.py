"""In-memory fallback clipboard adapter for testing and non-Windows hosts."""

from __future__ import annotations

import threading


class InMemoryClipboardAdapter:
    """Thread-safe in-memory clipboard double implementing ``ClipboardPort``."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._text = ""
        self.last_flags: dict[str, int] = {}

    def set_secret_text(self, text: str) -> None:
        """Store secret text and record simulated OS privacy flags."""
        with self._lock:
            self._text = text
            self.last_flags = {
                "ExcludeClipboardContentFromMonitorProcessing": 1,
                "CanIncludeInClipboardHistory": 0,
                "CanUploadToCloudClipboard": 0,
            }

    def read_text(self) -> str:
        """Return current simulated clipboard text."""
        with self._lock:
            return self._text

    def clear(self) -> None:
        """Clear simulated clipboard text."""
        with self._lock:
            self._text = ""
            self.last_flags = {}
