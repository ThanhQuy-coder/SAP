"""Port protocol for OS clipboard operations."""

from __future__ import annotations

from typing import Protocol


class ClipboardPort(Protocol):
    """Abstracts OS clipboard reading, secret writing, and clearing."""

    def set_secret_text(self, text: str) -> None:
        """Place secret text onto the clipboard with OS history/cloud exclusions."""
        ...

    def read_text(self) -> str:
        """Return the current Unicode text on the clipboard, or empty string."""
        ...

    def clear(self) -> None:
        """Clear the OS clipboard contents."""
        ...
