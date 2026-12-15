"""Workspace folder tree, file operations, and multi-file search service for SAP Notepad."""

from __future__ import annotations

import shutil
import threading
from collections.abc import Callable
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
    """Manages local document workspace folders, safe file CRUD, and Find in Files."""

    def __init__(self, *, trash_fn: Callable[[Path], None] | None = None) -> None:
        self._trash_fn = trash_fn

    def load_tree(self, root: Path, *, include_all_files: bool = True) -> list[WorkspaceFileNode]:
        """Return recursive filtered folder tree under ``root``."""
        return scan_workspace_tree(root.resolve(), include_all_files=include_all_files)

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

    def delete_item(self, target: Path, *, root_folder: Path | None = None) -> None:
        """Delete a file or subfolder via Recycle Bin handler (or disk removal fallback)."""
        resolved = target.resolve()
        if not resolved.exists():
            raise DocumentStorageError(f"Target does not exist: {resolved.name}")
        if resolved.parent == resolved:
            raise DocumentStorageError("Refusing to delete filesystem root")
        if root_folder is not None:
            root_resolved = root_folder.resolve()
            if resolved == root_resolved or not resolved.is_relative_to(root_resolved):
                raise DocumentStorageError("Target is outside active workspace folder")

        try:
            if self._trash_fn is not None:
                self._trash_fn(resolved)
            elif resolved.is_dir():
                shutil.rmtree(resolved)
            else:
                resolved.unlink()
        except OSError as exc:
            raise DocumentStorageError(f"Failed to delete: {resolved.name}") from exc

    def search_in_files(
        self,
        root: Path,
        query: FindQuery,
        *,
        cancel_event: threading.Event | None = None,
    ) -> list[WorkspaceSearchMatch]:
        """Execute Find-in-Files across `.txt`/`.md` files inside ``root``."""
        return search_workspace_files(root, query, cancel_event=cancel_event)
