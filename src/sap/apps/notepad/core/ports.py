"""Ports (Protocol interfaces) for the isolated SAP Notepad core."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from sap.apps.notepad.core.models import EncodingKind, LineEnding, SessionSnapshot


@runtime_checkable
class DocumentStoragePort(Protocol):
    """Port for reading and atomically writing local `.txt` / `.md` files."""

    def read_text_file(self, path: Path) -> tuple[str, EncodingKind, LineEnding, str]:
        """Read ``path`` and return ``(content_lf, encoding, line_ending, disk_sha256)``."""
        ...

    def write_text_file(
        self,
        path: Path,
        content: str,
        encoding: EncodingKind,
        line_ending: LineEnding,
    ) -> str:
        """Atomically write ``content`` to ``path`` and return new ``disk_sha256``."""
        ...


@runtime_checkable
class SessionStorePort(Protocol):
    """Port for persisting and restoring Notepad tabs and unsaved drafts locally."""

    def load_session(self) -> SessionSnapshot | None:
        """Load the last persisted Notepad session snapshot, or None if absent/invalid."""
        ...

    def save_session(self, snapshot: SessionSnapshot) -> None:
        """Atomically persist the current Notepad session snapshot."""
        ...

    def clear_session(self) -> None:
        """Remove any persisted Notepad session snapshot."""
        ...


@runtime_checkable
class MarkdownRendererPort(Protocol):
    """Port for rendering Markdown text into sanitized, themed HTML."""

    def render_html(
        self,
        markdown_text: str,
        *,
        theme_name: str,
        zoom_percent: int = 100,
        line_spacing: float = 1.6,
    ) -> str:
        """Render GFM Markdown to sanitized HTML styled for ``dark`` or ``light``."""
        ...
