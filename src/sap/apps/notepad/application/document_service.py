"""Document lifecycle orchestration service for SAP Notepad (pure Python)."""

from __future__ import annotations

import contextlib
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sap.apps.notepad.core import (
    DocumentStoragePort,
    EncodingKind,
    LineEnding,
    NotepadDocument,
    NotepadError,
    SessionSnapshot,
    SessionTabDraft,
    compute_sha256_hex,
    is_markdown_path,
    normalize_to_lf,
)

_logger = logging.getLogger("sap.notepad")


class DocumentService:
    """Manages open documents, dirty tracking, atomic saves, and session snapshots."""

    def __init__(
        self,
        storage: DocumentStoragePort,
        *,
        default_line_ending: LineEnding = LineEnding.CRLF,
    ) -> None:
        self._storage = storage
        self._default_eol = default_line_ending
        self._documents: dict[str, NotepadDocument] = {}
        self._order: list[str] = []
        self._closed_history: list[SessionTabDraft] = []
        self._untitled_counter = 0

    def list_documents(self) -> list[NotepadDocument]:
        """Return all open documents in tab order."""
        return [self._documents[doc_id] for doc_id in self._order if doc_id in self._documents]

    def get_document(self, doc_id: str) -> NotepadDocument | None:
        """Return open document by ID, if present."""
        return self._documents.get(doc_id)

    def find_by_path(self, file_path: Path) -> NotepadDocument | None:
        """Return existing open document matching the resolved file path, if any."""
        resolved = file_path.resolve()
        for doc in self.list_documents():
            if doc.file_path is not None and doc.file_path.resolve() == resolved:
                return doc
        return None

    def create_untitled(
        self,
        *,
        title_prefix: str = "Untitled",
        is_markdown: bool = True,
    ) -> NotepadDocument:
        """Create and register a new untitled document tab."""
        self._untitled_counter += 1
        ext = ".md" if is_markdown else ".txt"
        title = f"{title_prefix}-{self._untitled_counter}{ext}"
        empty_hash = compute_sha256_hex("")
        doc = NotepadDocument(
            doc_id=uuid.uuid4().hex,
            title=title,
            content="",
            file_path=None,
            saved_content_sha256=empty_hash,
            saved_content_len=0,
            disk_sha256="",
            encoding=EncodingKind.UTF8,
            line_ending=self._default_eol,
            is_markdown=is_markdown,
            dirty=False,
        )
        self._documents[doc.doc_id] = doc
        self._order.append(doc.doc_id)
        return doc

    def open_file(self, path: Path) -> tuple[NotepadDocument, bool]:
        """Open a file from disk or return the existing open tab ``(doc, is_new)``."""
        resolved = path.resolve()
        existing = self.find_by_path(resolved)
        if existing is not None:
            return existing, False

        content, encoding, eol, disk_sha256 = self._storage.read_text_file(resolved)
        doc = NotepadDocument(
            doc_id=uuid.uuid4().hex,
            title=resolved.name,
            content=content,
            file_path=resolved,
            saved_content_sha256=compute_sha256_hex(content),
            saved_content_len=len(content),
            disk_sha256=disk_sha256,
            encoding=encoding,
            line_ending=eol,
            is_markdown=is_markdown_path(resolved),
            dirty=False,
        )
        self._documents[doc.doc_id] = doc
        self._order.append(doc.doc_id)
        return doc, True

    def reload_from_disk(self, doc_id: str) -> NotepadDocument:
        """Reload a file-backed document from disk, replacing its current buffer."""
        doc = self._require_doc(doc_id)
        if doc.file_path is None:
            return doc
        content, encoding, eol, disk_sha256 = self._storage.read_text_file(doc.file_path)
        doc.content = content
        doc.encoding = encoding
        doc.line_ending = eol
        doc.saved_content_sha256 = compute_sha256_hex(content)
        doc.saved_content_len = len(content)
        doc.disk_sha256 = disk_sha256
        doc.dirty = False
        return doc

    def has_external_change(self, doc_id: str) -> bool:
        """Return True if the file on disk has changed outside the editor."""
        doc = self._documents.get(doc_id)
        if doc is None or doc.file_path is None:
            return False
        try:
            current_sha = compute_sha256_hex(doc.file_path.read_bytes())
        except OSError:
            # A missing or unreadable baseline cannot authorize an overwrite.
            return True
        return bool(doc.disk_sha256) and current_sha != doc.disk_sha256

    def acknowledge_external_change(self, doc_id: str) -> None:
        """Keep the editor buffer and update baseline disk hash to avoid re-prompting."""
        doc = self._documents.get(doc_id)
        if doc is None or doc.file_path is None or not doc.file_path.is_file():
            return
        with contextlib.suppress(OSError):
            doc.disk_sha256 = compute_sha256_hex(doc.file_path.read_bytes())

    def update_content(
        self,
        doc_id: str,
        new_content: str,
        *,
        cursor_line: int = 1,
        cursor_col: int = 1,
    ) -> NotepadDocument:
        """Update document text and recompute dirty status accurately."""
        doc = self._require_doc(doc_id)
        normalized = normalize_to_lf(new_content)
        doc.content = normalized
        doc.cursor_line = max(1, cursor_line)
        doc.cursor_col = max(1, cursor_col)
        if doc.saved_content_len >= 0 and len(normalized) != doc.saved_content_len:
            doc.dirty = True
        else:
            is_dirty = compute_sha256_hex(normalized) != doc.saved_content_sha256
            doc.dirty = is_dirty
            if not is_dirty and doc.saved_content_len < 0:
                doc.saved_content_len = len(normalized)
        return doc

    def save_document(
        self,
        doc_id: str,
        target_path: Path | None = None,
    ) -> NotepadDocument:
        """Atomically persist ``doc_id`` to ``target_path`` or its bound file path."""
        doc = self._require_doc(doc_id)
        dest = target_path or doc.file_path
        if dest is None:
            raise ValueError("Cannot save untitled document without a target path")
        resolved = dest.resolve()
        disk_sha256 = self._storage.write_text_file(
            resolved,
            doc.content,
            doc.encoding,
            doc.line_ending,
        )
        doc.file_path = resolved
        doc.title = resolved.name
        doc.is_markdown = is_markdown_path(resolved)
        doc.saved_content_sha256 = compute_sha256_hex(doc.content)
        doc.saved_content_len = len(doc.content)
        doc.disk_sha256 = disk_sha256
        doc.dirty = False
        return doc

    def set_encoding(self, doc_id: str, encoding: EncodingKind) -> NotepadDocument:
        """Change target file encoding and mark dirty if backed by disk."""
        doc = self._require_doc(doc_id)
        if doc.encoding is not encoding:
            doc.encoding = encoding
            if doc.file_path is not None:
                doc.dirty = True
        return doc

    def set_line_ending(self, doc_id: str, line_ending: LineEnding) -> NotepadDocument:
        """Change target line ending and mark dirty if backed by disk."""
        doc = self._require_doc(doc_id)
        if doc.line_ending is not line_ending:
            doc.line_ending = line_ending
            if doc.file_path is not None:
                doc.dirty = True
        return doc

    def set_tab_order(self, doc_ids: list[str]) -> None:
        """Update internal tab order after drag-reordering tabs."""
        valid = [did for did in doc_ids if did in self._documents]
        missing = [did for did in self._order if did not in valid and did in self._documents]
        self._order = valid + missing

    def close_document(self, doc_id: str, *, record_for_reopen: bool = True) -> None:
        """Remove document from active workspace and optionally push onto reopen stack."""
        doc = self._documents.pop(doc_id, None)
        if doc_id in self._order:
            self._order.remove(doc_id)
        if doc is not None and record_for_reopen and (doc.file_path is not None or doc.content):
            self._closed_history.append(self._to_draft(doc))
            self._closed_history = self._closed_history[-20:]

    def reopen_last_closed(self) -> NotepadDocument | None:
        """Reopen the most recently closed file or draft tab."""
        while self._closed_history:
            draft = self._closed_history.pop()
            if draft.file_path is not None:
                path = Path(draft.file_path)
                if path.is_file() and not draft.dirty:
                    doc, _ = self.open_file(path)
                    return doc
            doc = self._from_draft(draft, fresh_id=True)
            self._documents[doc.doc_id] = doc
            self._order.append(doc.doc_id)
            return doc
        return None

    def export_snapshot(self, active_doc_id: str | None) -> SessionSnapshot:
        """Build a serializable SessionSnapshot preserving open tabs and unsaved drafts."""
        tabs = [self._to_draft(doc) for doc in self.list_documents()]
        return SessionSnapshot(
            active_doc_id=active_doc_id,
            tabs=tabs,
            updated_at=datetime.now(UTC).isoformat(),
        )

    def restore_snapshot(
        self,
        snapshot: SessionSnapshot,
    ) -> tuple[list[NotepadDocument], str | None]:
        """Restore open tabs and drafts from a persisted SessionSnapshot."""
        self._documents.clear()
        self._order.clear()
        restored: list[NotepadDocument] = []

        for draft in snapshot.tabs:
            if draft.file_path and not draft.dirty:
                path = Path(draft.file_path)
                if path.is_file():
                    try:
                        doc, _ = self.open_file(path)
                        doc.doc_id = draft.doc_id or doc.doc_id
                        # Re-key cleanly if draft ID differed
                        old_id = next(
                            (k for k, v in self._documents.items() if v is doc),
                            doc.doc_id,
                        )
                        if old_id != doc.doc_id:
                            self._documents.pop(old_id, None)
                            self._documents[doc.doc_id] = doc
                            self._order = [doc.doc_id if x == old_id else x for x in self._order]
                        doc.cursor_line = max(1, draft.cursor_line)
                        doc.cursor_col = max(1, draft.cursor_col)
                        restored.append(doc)
                        continue
                    except (NotepadError, OSError) as exc:
                        _logger.debug("Skipping unrestorable Notepad file draft: %s", exc)
                else:
                    # Clean file vanished from disk since last run -> skip silently
                    continue

            doc = self._from_draft(draft, fresh_id=False)
            self._documents[doc.doc_id] = doc
            self._order.append(doc.doc_id)
            restored.append(doc)

        active_id = (
            snapshot.active_doc_id
            if snapshot.active_doc_id in self._documents
            else (restored[0].doc_id if restored else None)
        )
        return restored, active_id

    def _require_doc(self, doc_id: str) -> NotepadDocument:
        doc = self._documents.get(doc_id)
        if doc is None:
            raise KeyError(f"Unknown Notepad document ID: {doc_id}")
        return doc

    def _to_draft(self, doc: NotepadDocument) -> SessionTabDraft:
        # Clean disk-backed tabs reload directly from disk, avoiding duplicate JSON content.
        stored_content = "" if (doc.file_path is not None and not doc.dirty) else doc.content
        return SessionTabDraft(
            doc_id=doc.doc_id,
            title=doc.title,
            content=stored_content,
            file_path=str(doc.file_path) if doc.file_path is not None else None,
            saved_content_sha256=doc.saved_content_sha256,
            disk_sha256=doc.disk_sha256,
            encoding=doc.encoding.value,
            line_ending=doc.line_ending.storage_key,
            cursor_line=doc.cursor_line,
            cursor_col=doc.cursor_col,
            is_markdown=doc.is_markdown,
            dirty=doc.dirty,
        )

    def _from_draft(self, draft: SessionTabDraft, *, fresh_id: bool) -> NotepadDocument:
        try:
            encoding = EncodingKind(draft.encoding)
        except ValueError:
            encoding = EncodingKind.UTF8
        eol = LineEnding.from_storage_key(draft.line_ending)
        doc_id = uuid.uuid4().hex if fresh_id or not draft.doc_id else draft.doc_id
        path = Path(draft.file_path) if draft.file_path else None
        content = normalize_to_lf(draft.content)
        dirty = (
            draft.dirty
            or (path is None and bool(content))
            or (compute_sha256_hex(content) != draft.saved_content_sha256)
        )
        return NotepadDocument(
            doc_id=doc_id,
            title=draft.title or "Untitled-1.md",
            content=content,
            file_path=path,
            saved_content_sha256=draft.saved_content_sha256 or compute_sha256_hex(""),
            saved_content_len=-1 if dirty else len(content),
            disk_sha256=draft.disk_sha256,
            encoding=encoding,
            line_ending=eol,
            cursor_line=max(1, draft.cursor_line),
            cursor_col=max(1, draft.cursor_col),
            is_markdown=draft.is_markdown,
            dirty=dirty,
        )
