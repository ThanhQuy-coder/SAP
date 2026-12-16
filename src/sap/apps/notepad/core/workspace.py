"""Pure-Python workspace directory scanner and Find-in-Files engine."""

from __future__ import annotations

import os
import threading
from pathlib import Path

from sap.apps.notepad.core.encoding import decode_bytes, is_supported_text_extension
from sap.apps.notepad.core.exceptions import BinaryFileError, InvalidSearchRegexError
from sap.apps.notepad.core.models import FindQuery, WorkspaceFileNode, WorkspaceSearchMatch
from sap.apps.notepad.core.search import compile_find_pattern

IGNORED_WORKSPACE_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        "dist",
        "build",
    }
)


def scan_workspace_tree(
    root: Path,
    *,
    max_entries: int = 3000,
    include_all_files: bool = False,
) -> list[WorkspaceFileNode]:
    """Scan ``root`` recursively for folders and workspace files cleanly."""
    if not root.is_dir():
        return []
    counter = [0]

    def _walk_dir(current: Path) -> list[WorkspaceFileNode]:
        if counter[0] >= max_entries:
            return []
        raw_dirs: list[tuple[str, Path]] = []
        raw_files: list[tuple[str, Path]] = []
        try:
            with os.scandir(current) as it:
                for entry in it:
                    name = entry.name
                    try:
                        if entry.is_dir(follow_symlinks=True):
                            if name not in IGNORED_WORKSPACE_DIRS:
                                raw_dirs.append((name, Path(entry.path)))
                        elif entry.is_file(follow_symlinks=True):
                            path_obj = Path(entry.path)
                            if include_all_files or is_supported_text_extension(path_obj):
                                raw_files.append((name, path_obj))
                    except OSError:
                        continue
        except OSError:
            return []

        raw_dirs.sort(key=lambda item: item[0].casefold())
        raw_files.sort(key=lambda item: item[0].casefold())

        nodes: list[WorkspaceFileNode] = []
        for dir_name, dir_path in raw_dirs:
            if counter[0] >= max_entries:
                break
            counter[0] += 1
            children = tuple(_walk_dir(dir_path))
            nodes.append(
                WorkspaceFileNode(name=dir_name, path=dir_path, is_dir=True, children=children)
            )
        for file_name, file_path in raw_files:
            if counter[0] >= max_entries:
                break
            counter[0] += 1
            nodes.append(WorkspaceFileNode(name=file_name, path=file_path, is_dir=False))
        return nodes

    return _walk_dir(root)


def search_workspace_files(
    root: Path,
    query: FindQuery,
    *,
    cancel_event: threading.Event | None = None,
    max_matches: int = 1000,
    max_file_bytes: int = 2_097_152,
) -> list[WorkspaceSearchMatch]:
    """Search `.txt`/`.md` files under ``root`` with cancellation and binary guards."""
    if not query.pattern or not root.is_dir():
        return []
    regex = compile_find_pattern(query)
    results: list[WorkspaceSearchMatch] = []
    root_resolved = root.resolve()

    for dirpath, dirnames, filenames in os.walk(root_resolved):
        if cancel_event is not None and cancel_event.is_set():
            break
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_WORKSPACE_DIRS)
        for name in sorted(filenames, key=str.casefold):
            if cancel_event is not None and cancel_event.is_set():
                break
            if len(results) >= max_matches:
                return results
            file_path = Path(dirpath) / name
            if not is_supported_text_extension(file_path):
                continue
            try:
                if file_path.stat().st_size > max_file_bytes:
                    continue
                raw = file_path.read_bytes()
                text, _enc, _eol = decode_bytes(raw)
            except (OSError, BinaryFileError, UnicodeDecodeError):
                continue

            rel = file_path.relative_to(root_resolved).as_posix()
            for line_no, line_text in enumerate(text.splitlines(), start=1):
                match = regex.search(line_text)
                if match is None:
                    continue
                snippet = line_text.strip()
                if len(snippet) > 140:
                    snippet = snippet[:137] + "..."
                results.append(
                    WorkspaceSearchMatch(
                        file_path=file_path,
                        relative_path=rel,
                        line=line_no,
                        column=match.start() + 1,
                        snippet=snippet,
                    )
                )
                if len(results) >= max_matches:
                    return results

    if cancel_event is not None and cancel_event.is_set():
        return []
    return results


def validate_workspace_query(query: FindQuery) -> None:
    """Validate regex syntax eagerly before spawning background search."""
    if query.pattern:
        try:
            compile_find_pattern(query)
        except InvalidSearchRegexError:
            raise
