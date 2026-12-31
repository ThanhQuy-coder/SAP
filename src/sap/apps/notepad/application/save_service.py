"""Notepad save decisions, independent of Qt timers, dialogs and file watchers."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

from sap.apps.notepad.application.document_service import DocumentService
from sap.apps.notepad.core import DocumentStorageError, NotepadDocument

WriteScope = Callable[[NotepadDocument], AbstractContextManager[None]]


class SaveStatus(Enum):
    SAVED = auto()
    CONFLICT = auto()
    ERROR = auto()


@dataclass(frozen=True, slots=True)
class SaveResult:
    doc_id: str
    status: SaveStatus


class SaveService:
    """Track unresolved external edits across manual and automatic saves."""

    def __init__(self, documents: DocumentService) -> None:
        self._documents = documents
        self._conflicts: set[str] = set()

    def check_external_change(self, doc_id: str) -> bool:
        changed = self._documents.has_external_change(doc_id)
        if changed:
            self._conflicts.add(doc_id)
        return changed

    def has_conflict(self, doc_id: str) -> bool:
        return doc_id in self._conflicts

    def clear_conflict(self, doc_id: str) -> None:
        self._conflicts.discard(doc_id)

    def save(
        self,
        doc: NotepadDocument,
        target: Path | None = None,
        *,
        write_scope: WriteScope | None = None,
    ) -> SaveResult:
        """Check the original path before formatting or suspending file watchers."""
        try:
            if doc.file_path is not None and (target is None or target.resolve() == doc.file_path):
                # A queued watcher event may arrive after the auto-save timer.
                self.check_external_change(doc.doc_id)
                if self.has_conflict(doc.doc_id):
                    return SaveResult(doc.doc_id, SaveStatus.CONFLICT)
            with write_scope(doc) if write_scope else nullcontext():
                self._documents.save_document(doc.doc_id, target_path=target)
        except (DocumentStorageError, OSError):
            return SaveResult(doc.doc_id, SaveStatus.ERROR)
        self.clear_conflict(doc.doc_id)
        return SaveResult(doc.doc_id, SaveStatus.SAVED)

    def save_dirty_files(self, *, write_scope: WriteScope | None = None) -> list[SaveResult]:
        """Attempt every dirty file even if an earlier tab failed."""
        return [
            self.save(doc, write_scope=write_scope)
            for doc in self._documents.list_documents()
            if doc.dirty and doc.file_path is not None
        ]

    def save_drafts(self, folder: Path) -> list[SaveResult]:
        """Persist untitled edits separately when session restore is disabled."""
        results: list[SaveResult] = []
        for doc in self._documents.list_documents():
            if doc.file_path is None and doc.dirty:
                target = self._unique_autosave_path(folder, doc.title)
                results.append(self.save(doc, target))
        return results

    def ensure_can_close(self, *, session_saved: bool) -> None:
        # A snapshot protects untitled drafts, but never substitutes for a disk save.
        pending = [
            doc.title
            for doc in self._documents.list_documents()
            if doc.dirty and (doc.file_path is not None or not session_saved)
        ]
        if pending:
            raise DocumentStorageError(", ".join(pending))

    @staticmethod
    def _unique_autosave_path(folder: Path, title: str) -> Path:
        # The storage adapter creates the folder when writing the file.
        candidate = folder / title
        if not candidate.exists():
            return candidate
        stem = Path(title).stem
        suffix = Path(title).suffix or ".md"
        idx = 1
        while True:
            alt = folder / f"{stem}_{idx}{suffix}"
            if not alt.exists():
                return alt
            idx += 1
