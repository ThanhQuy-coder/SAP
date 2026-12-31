"""Save policy tests without a Qt event loop."""

from pathlib import Path
from unittest.mock import patch

import pytest

from sap.apps.notepad.application import DocumentService, SaveResult, SaveService, SaveStatus
from sap.apps.notepad.core import DocumentStorageError
from sap.apps.notepad.infrastructure.local_fs import LocalFileStorageAdapter


def test_batch_reports_each_file_and_continues_after_error(tmp_path: Path) -> None:
    storage = LocalFileStorageAdapter()
    docs = DocumentService(storage)
    saves = SaveService(docs)
    paths = [tmp_path / name for name in ("deleted.md", "busy.md", "ok.md")]
    for path in paths:
        path.write_text("before", encoding="utf8")
        doc, _ = docs.open_file(path)
        docs.update_content(doc.doc_id, "after")
    deleted, busy, ok = docs.list_documents()
    paths[0].unlink()
    draft = docs.create_untitled()
    docs.update_content(draft.doc_id, "draft")
    original = docs.save_document

    def write(doc_id: str, target_path: Path | None = None) -> None:
        if doc_id == busy.doc_id:
            raise DocumentStorageError("busy")
        original(doc_id, target_path)

    with patch.object(docs, "save_document", side_effect=write):
        assert saves.save_dirty_files() == [
            SaveResult(deleted.doc_id, SaveStatus.CONFLICT),
            SaveResult(busy.doc_id, SaveStatus.ERROR),
            SaveResult(ok.doc_id, SaveStatus.SAVED),
        ]
    assert not paths[0].exists()
    assert paths[1].read_text(encoding="utf8") == "before"
    assert paths[2].read_text(encoding="utf8") == "after"
    assert deleted.dirty and busy.dirty and draft.dirty and not ok.dirty
    with pytest.raises(DocumentStorageError, match=r"deleted\.md, busy\.md"):
        saves.ensure_can_close(session_saved=True)


def test_drafts_require_snapshot_or_unique_disk_save(tmp_path: Path) -> None:
    docs = DocumentService(LocalFileStorageAdapter())
    saves = SaveService(docs)
    draft = docs.create_untitled()
    docs.update_content(draft.doc_id, "draft")
    saves.ensure_can_close(session_saved=True)
    with pytest.raises(DocumentStorageError):
        saves.ensure_can_close(session_saved=False)
    existing = tmp_path / draft.title
    existing.write_text("preserve", encoding="utf8")
    assert saves.save_drafts(tmp_path) == [SaveResult(draft.doc_id, SaveStatus.SAVED)]
    assert existing.read_text(encoding="utf8") == "preserve"
    assert draft.file_path == existing.with_name(existing.stem + "_1.md")
    assert draft.file_path.read_text(encoding="utf8") == "draft"
    saves.ensure_can_close(session_saved=False)


def test_draft_write_error_keeps_tab_dirty_and_blocks_close(tmp_path: Path) -> None:
    docs = DocumentService(LocalFileStorageAdapter())
    saves = SaveService(docs)
    draft = docs.create_untitled()
    docs.update_content(draft.doc_id, "unsaved")
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("existing", encoding="utf8")
    assert saves.save_drafts(blocked) == [SaveResult(draft.doc_id, SaveStatus.ERROR)]
    assert draft.file_path is None and draft.dirty
    with pytest.raises(DocumentStorageError):
        saves.ensure_can_close(session_saved=False)
    assert blocked.read_text(encoding="utf8") == "existing"
