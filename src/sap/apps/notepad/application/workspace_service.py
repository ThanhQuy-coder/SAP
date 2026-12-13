"""Workspace folder tree and multi-file search service for SAP Notepad."""

from __future__ import annotations

import threading
from pathlib import Path

from sap.apps.notepad.core import (
    DocumentStorageError,
    FindQuery,
    WorkspaceFileNode,
    WorkspaceSearchMatch,
    scan_workspace_tree,
    search_workspace_files,
)


def _validate_child_name(name: str) -> str:
    clean = name.strip()
    if not clean or "/" in clean or "\\" in clean or clean in {".", ".."}:
        raise DocumentStorageError("Invalid file or folder name")
    return clean


class WorkspaceService:
    """Manages local document workspace folders, safe file creation, and Find in Files."""

    def load_tree(self, root: Path) -> list[WorkspaceFileNode]:
        """Return recursive filtered `.txt`/`.md` tree under ``root``."""
        return scan_workspace_tree(root.resolve())

    def create_file(self, folder: Path, filename: str) -> Path:
        """Create an empty `.md`/`.txt` file inside ``folder`` safely."""
        clean = _validate_child_name(filename)
        if not Path(clean).suffix:
            clean = f"{clean}.md"
        target = (folder / clean).resolve()
        if target.parent != folder.resolve():
            raise DocumentStorageError("Invalid workspace relative file path")
        if target.exists():
            raise DocumentStorageError(f"File already exists: {clean}")
        try:
            target.write_text("", encoding="utf-8")
        except OSError as exc:
            raise DocumentStorageError(f"Failed to create file: {clean}") from exc
        return target

    def create_folder(self, parent: Path, folder_name: str) -> Path:
        """Create a subdirectory inside ``parent`` safely."""
        clean = _validate_child_name(folder_name)
        target = (parent / clean).resolve()
        if target.parent != parent.resolve():
            raise DocumentStorageError("Invalid workspace folder path")
        try:
            target.mkdir(parents=False, exist_ok=False)
        except OSError as exc:
            raise DocumentStorageError(f"Failed to create folder: {clean}") from exc
        return target

    def rename_item(self, target: Path, new_name: str) -> Path:
        """Rename a file or subfolder within the same parent directory."""
        clean = _validate_child_name(new_name)
        dest = (target.parent / clean).resolve()
        if dest.parent != target.parent.resolve():
            raise DocumentStorageError("Invalid target name")
        if dest.exists():
            raise DocumentStorageError(f"Target already exists: {clean}")
        try:
            target.rename(dest)
        except OSError as exc:
            raise DocumentStorageError(f"Failed to rename: {clean}") from exc
        return dest

    def search_in_files(
        self,
        root: Path,
        query: FindQuery,
        *,
        cancel_event: threading.Event | None = None,
    ) -> list[WorkspaceSearchMatch]:
        """Execute Find-in-Files across `.txt`/`.md` files inside ``root``."""
        return search_workspace_files(root, query, cancel_event=cancel_event)
