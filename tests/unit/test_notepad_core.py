"""Unit tests for M8 SAP Notepad core domain, search, encoding, and atomic local storage."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

from sap.apps.notepad.application import DocumentService, SessionService
from sap.apps.notepad.core import (
    BinaryFileError,
    DocumentStorageError,
    EncodingKind,
    FindQuery,
    InvalidSearchRegexError,
    LineEnding,
    compute_document_stats,
    decode_bytes,
    encode_text,
    find_all_matches,
    is_markdown_path,
    is_supported_text_extension,
    replace_all_matches,
)
from sap.apps.notepad.infrastructure import JsonSessionStoreAdapter, LocalFileStorageAdapter


def test_encoding_detection_and_roundtrip() -> None:
    """UTF-8, UTF-8-BOM, UTF-16, CP1252, and binary rejection behave deterministically."""
    assert is_markdown_path(Path("notes.md")) is True
    assert is_markdown_path(Path("plain.txt")) is False
    assert is_supported_text_extension(Path("notes.txt")) is True
    assert is_supported_text_extension(Path("guide.markdown")) is True
    assert is_supported_text_extension(Path("image.png")) is False

    bom_bytes = b"\xef\xbb\xbfHello\r\nWorld\r\n"
    text, enc, eol = decode_bytes(bom_bytes)
    assert text == "Hello\nWorld\n"
    assert enc is EncodingKind.UTF8_BOM
    assert eol is LineEnding.CRLF
    assert encode_text(text, enc, eol) == bom_bytes

    utf16_bytes = encode_text("Xin chào\nSAP", EncodingKind.UTF16_LE, LineEnding.LF)
    u_text, u_enc, u_eol = decode_bytes(utf16_bytes)
    assert u_text == "Xin chào\nSAP"
    assert u_enc is EncodingKind.UTF16_LE
    assert u_eol is LineEnding.LF

    utf16_be = encode_text("SAP\nBE", EncodingKind.UTF16_BE, LineEnding.LF)
    be_text, be_enc, be_eol = decode_bytes(utf16_be)
    assert be_text == "SAP\nBE"
    assert be_enc is EncodingKind.UTF16_BE
    assert be_eol is LineEnding.LF

    # Encoding non-cp1252 unicode under CP1252 gracefully falls back to UTF-8 without losing data
    safe_utf8 = encode_text("Tiếng Việt", EncodingKind.CP1252, LineEnding.LF)
    assert safe_utf8.decode("utf-8") == "Tiếng Việt"

    cp_bytes = "Café".encode("cp1252")
    c_text, c_enc, _ = decode_bytes(cp_bytes)
    assert c_text == "Café"
    assert c_enc is EncodingKind.CP1252

    with pytest.raises(BinaryFileError):
        decode_bytes(b"MZ\x90\x00\x03\x00binary")


def test_document_stats_and_regex_find_replace() -> None:
    """Stats and Find/Replace accurately compute coordinates, regex matches, and errors."""
    empty_stats = compute_document_stats("")
    assert (empty_stats.lines, empty_stats.words, empty_stats.chars) == (1, 0, 0)

    sample = "# Title\nAlpha beta alpha\nTask 123 and 456"
    stats = compute_document_stats(sample)
    assert stats.lines == 3
    assert stats.words == 9
    assert stats.reading_minutes == 1

    matches = find_all_matches(sample, FindQuery("alpha", case_sensitive=False, whole_word=True))
    assert [(m.line, m.column) for m in matches] == [(2, 1), (2, 12)]

    regex_matches = find_all_matches(sample, FindQuery(r"\d+", use_regex=True))
    assert [(m.line, m.column) for m in regex_matches] == [(3, 6), (3, 14)]

    # Zero-width regex does not infinite-loop
    assert find_all_matches("abc", FindQuery("a*", use_regex=True)) != []

    assert find_all_matches(sample, FindQuery("")) == []
    assert replace_all_matches(sample, FindQuery(""), "x") == (sample, 0)

    with pytest.raises(InvalidSearchRegexError):
        find_all_matches(sample, FindQuery("[unclosed", use_regex=True))

    with pytest.raises(InvalidSearchRegexError):
        replace_all_matches(sample, FindQuery(r"(\d+)", use_regex=True), r"\99")

    replaced, count = replace_all_matches(
        sample,
        FindQuery(r"\d+", use_regex=True),
        "#",
    )
    assert count == 2
    assert replaced.endswith("Task # and #")


def test_atomic_local_fs_preserves_original_on_replace_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Failed atomic save leaves target file intact and leaves zero temp files behind."""
    storage = LocalFileStorageAdapter()
    target = tmp_path / "work.md"
    storage.write_text_file(target, "Original safe content", EncodingKind.UTF8, LineEnding.LF)

    temp_before = set(Path(tempfile.gettempdir()).iterdir())

    def _fail_replace(_src: object, _dst: object) -> None:
        raise OSError("Simulated disk replace interruption")

    monkeypatch.setattr(os, "replace", _fail_replace)
    with pytest.raises(DocumentStorageError):
        storage.write_text_file(target, "Corrupted overwrite", EncodingKind.UTF8, LineEnding.LF)

    assert target.read_text(encoding="utf-8") == "Original safe content"
    assert [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []
    assert set(Path(tempfile.gettempdir()).iterdir()) == temp_before


def test_document_service_lifecycle_and_session_restore(tmp_path: Path) -> None:
    """DocumentService handles dirty tracking, undo-to-clean, reopen, and draft snapshots."""
    storage = LocalFileStorageAdapter()
    store = JsonSessionStoreAdapter(tmp_path / "sessions")
    session_svc = SessionService(store)
    doc_svc = DocumentService(storage)

    note_file = tmp_path / "daily.txt"
    note_file.write_bytes(b"Initial\r\nLine")

    doc1, is_new = doc_svc.open_file(note_file)
    assert is_new is True
    assert doc1.is_markdown is False
    assert doc1.line_ending is LineEnding.CRLF
    assert doc1.dirty is False

    # Reopening same path returns existing document
    same_doc, is_new_again = doc_svc.open_file(note_file)
    assert same_doc.doc_id == doc1.doc_id
    assert is_new_again is False

    # Edit then revert -> dirty flips True then back to False
    doc_svc.update_content(doc1.doc_id, "Initial\nLine edited")
    assert doc1.dirty is True
    doc_svc.update_content(doc1.doc_id, "Initial\nLine")
    assert doc1.dirty is False

    # Untitled draft + edited file survive snapshot save -> restore
    doc2 = doc_svc.create_untitled(is_markdown=True)
    doc_svc.update_content(doc2.doc_id, "# Draft heading\n- item", cursor_line=2, cursor_col=7)
    doc_svc.update_content(doc1.doc_id, "Modified unsaved file", cursor_line=1, cursor_col=5)

    snap = doc_svc.export_snapshot(active_doc_id=doc2.doc_id)
    session_svc.save(snap)

    restored_svc = DocumentService(storage)
    loaded = session_svc.load()
    assert loaded is not None
    restored_docs, active_id = restored_svc.restore_snapshot(loaded)
    assert len(restored_docs) == 2
    assert active_id == doc2.doc_id
    assert restored_docs[0].content == "Modified unsaved file"
    assert restored_docs[0].dirty is True
    assert restored_docs[1].content == "# Draft heading\n- item"
    assert (restored_docs[1].cursor_line, restored_docs[1].cursor_col) == (2, 7)

    # Close and reopen closed tab
    restored_svc.close_document(doc2.doc_id, record_for_reopen=True)
    reopened = restored_svc.reopen_last_closed()
    assert reopened is not None
    assert reopened.content == "# Draft heading\n- item"
