"""Atomic JSON persistence adapter and read-only Markdown snippet helper for Scheduler."""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Sequence
from pathlib import Path

from sap.apps.scheduler.core import ScheduledTask


class JsonTaskStoreAdapter:
    """Atomically stores scheduled work tasks in `%LOCALAPPDATA%\\SAP\\scheduler\\tasks.json`."""

    def __init__(self, store_dir: Path) -> None:
        self._dir = store_dir.resolve()
        self._file_path = self._dir / "tasks.json"

    @property
    def file_path(self) -> Path:
        """Return JSON storage path."""
        return self._file_path

    def load_tasks(self) -> list[ScheduledTask]:
        """Load tasks safely, ignoring missing or corrupted entries."""
        if not self._file_path.is_file():
            return []
        try:
            raw = json.loads(self._file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(raw, dict):
            return []
        items = raw.get("tasks")
        if not isinstance(items, list):
            return []
        loaded: list[ScheduledTask] = []
        for entry in items:
            if not isinstance(entry, dict):
                continue
            try:
                loaded.append(ScheduledTask.from_dict({str(k): v for k, v in entry.items()}))
            except (ValueError, TypeError):
                continue
        return loaded

    def save_tasks(self, tasks: Sequence[ScheduledTask]) -> None:
        """Atomically persist all scheduled tasks in the same target directory."""
        self._dir.mkdir(parents=True, exist_ok=True)
        tmp_path = self._dir / f".{self._file_path.name}.{uuid.uuid4().hex}.tmp"
        payload = json.dumps(
            {
                "schema_version": 1,
                "tasks": [task.to_dict() for task in tasks],
            },
            indent=2,
            ensure_ascii=False,
        )
        try:
            with tmp_path.open("w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, self._file_path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)


def write_markdown_task_template(target_path: Path, *, title: str, notes: str = "") -> Path:
    """Atomically create a new Markdown file pre-populated for a scheduled task."""
    resolved = target_path.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = resolved.parent / f".{resolved.name}.{uuid.uuid4().hex}.tmp"
    lines = [f"# {title.strip() or 'Task'}", ""]
    if notes.strip():
        lines.extend([notes.strip(), ""])
    lines.extend(["- [ ] ", ""])
    content = "\n".join(lines)
    try:
        with tmp_path.open("w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, resolved)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    return resolved


def read_markdown_preview_snippet(
    md_path: Path,
    *,
    max_lines: int = 16,
    max_chars: int = 800,
) -> str | None:
    """Read a bounded plaintext snippet from a linked Markdown file without loading big binaries."""
    if not md_path.is_file():
        return None
    try:
        with md_path.open("rb") as fh:
            sample = fh.read(16_384)
    except OSError:
        return None
    if b"\x00" in sample[:512]:
        return None
    text = sample.decode("utf-8", errors="replace").replace("\r\n", "\n")
    lines = text.splitlines()[:max_lines]
    snippet = "\n".join(lines).strip()
    if len(snippet) > max_chars:
        snippet = snippet[:max_chars].rstrip() + "..."
    return snippet
