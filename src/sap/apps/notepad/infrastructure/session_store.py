"""Local JSON session and draft recovery store isolated under SAP/notepad/sessions."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from sap.apps.notepad.core import SessionSnapshot, SessionTabDraft


def _safe_int(raw: object, default: int = 1) -> int:
    if isinstance(raw, bool):
        return default
    if isinstance(raw, (int, float, str)):
        try:
            return max(1, int(raw))
        except ValueError:
            return default
    return default


class JsonSessionStoreAdapter:
    """Atomically persists open Notepad tabs and unsaved drafts locally."""

    def __init__(self, session_dir: Path) -> None:
        self._session_dir = session_dir.resolve()
        self._session_file = self._session_dir / "session.json"

    @property
    def session_file(self) -> Path:
        """Return path to the persisted JSON session file."""
        return self._session_file

    def load_session(self) -> SessionSnapshot | None:
        """Load persisted session snapshot, returning None if absent or malformed."""
        if not self._session_file.is_file():
            return None
        try:
            raw = json.loads(self._session_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(raw, dict):
            return None

        raw_tabs = raw.get("tabs", [])
        tabs: list[SessionTabDraft] = []
        if isinstance(raw_tabs, list):
            for entry in raw_tabs:
                if not isinstance(entry, dict):
                    continue
                tabs.append(
                    SessionTabDraft(
                        doc_id=str(entry.get("doc_id", "")),
                        title=str(entry.get("title", "Untitled-1.md")),
                        content=str(entry.get("content", "")),
                        file_path=(
                            str(entry["file_path"]) if entry.get("file_path") is not None else None
                        ),
                        saved_content_sha256=str(entry.get("saved_content_sha256", "")),
                        disk_sha256=str(entry.get("disk_sha256", "")),
                        encoding=str(entry.get("encoding", "utf-8")),
                        line_ending=str(entry.get("line_ending", "crlf")),
                        cursor_line=_safe_int(entry.get("cursor_line", 1), 1),
                        cursor_col=_safe_int(entry.get("cursor_col", 1), 1),
                        is_markdown=bool(entry.get("is_markdown", True)),
                        dirty=bool(entry.get("dirty", False)),
                    )
                )

        active_raw = raw.get("active_doc_id")
        return SessionSnapshot(
            active_doc_id=str(active_raw) if active_raw is not None else None,
            tabs=tabs,
            updated_at=str(raw.get("updated_at", "")),
        )

    def save_session(self, snapshot: SessionSnapshot) -> None:
        """Write session snapshot atomically inside the Notepad session directory."""
        self._session_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "active_doc_id": snapshot.active_doc_id,
            "updated_at": snapshot.updated_at,
            "tabs": [
                {
                    "doc_id": tab.doc_id,
                    "title": tab.title,
                    "content": tab.content,
                    "file_path": tab.file_path,
                    "saved_content_sha256": tab.saved_content_sha256,
                    "disk_sha256": tab.disk_sha256,
                    "encoding": tab.encoding,
                    "line_ending": tab.line_ending,
                    "cursor_line": tab.cursor_line,
                    "cursor_col": tab.cursor_col,
                    "is_markdown": tab.is_markdown,
                    "dirty": tab.dirty,
                }
                for tab in snapshot.tabs
            ],
        }
        tmp_path = self._session_dir / f".session.{uuid.uuid4().hex}.tmp"
        try:
            data = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
            with tmp_path.open("wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self._session_file)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

    def clear_session(self) -> None:
        """Delete persisted session file if present."""
        if self._session_file.exists():
            self._session_file.unlink(missing_ok=True)
