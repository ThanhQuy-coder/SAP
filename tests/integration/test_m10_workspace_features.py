"""Integration & unit tests for M10 Work Workspace, Outline, Find in Files, Watcher, and Export."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from sap.application import AppSettings, SettingsService
from sap.apps.notepad.application import WorkspaceService
from sap.apps.notepad.core import (
    DocumentStorageError,
    FindQuery,
    scan_workspace_tree,
    search_workspace_files,
)
from sap.apps.notepad.presentation import NotepadModule
from sap.presentation.i18n import Translator


def test_workspace_scanner_crud_and_500_files_search_cancellation(tmp_path: Path) -> None:
    """WorkspaceService filters ignored dirs, blocks traversal, and searches 500+ files cleanly."""
    ws_dir = tmp_path / "workspace"
    ws_dir.mkdir()
    (ws_dir / ".git").mkdir()
    (ws_dir / ".git" / "config.txt").write_text("SECRET_SHOULD_IGNORE", encoding="utf-8")
    (ws_dir / "node_modules").mkdir()
    (ws_dir / "node_modules" / "pkg.md").write_text("SECRET_SHOULD_IGNORE", encoding="utf-8")
    (ws_dir / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    svc = WorkspaceService()
    sub = svc.create_folder(ws_dir, "docs")
    created_md = svc.create_file(sub, "architecture")
    assert created_md.name == "architecture.md"
    renamed = svc.rename_item(created_md, "overview.md")
    assert renamed.name == "overview.md"

    with pytest.raises(DocumentStorageError):
        svc.create_file(ws_dir, "../escape.md")

    for idx in range(520):
        target = ws_dir / f"note_{idx:03d}.md"
        body = (
            f"# Note {idx}\nTargetKeyword match_id_{idx}\n" if idx % 100 == 0 else "# Note\nBody\n"
        )
        target.write_text(body, encoding="utf-8")

    tree = scan_workspace_tree(ws_dir)
    names = {node.name for node in tree}
    assert ".git" not in names
    assert "node_modules" not in names
    assert "logo.png" not in names
    assert "docs" in names

    matches = search_workspace_files(ws_dir, FindQuery("TargetKeyword"))
    assert len(matches) == 6
    assert all(m.line == 2 for m in matches)

    cancel_ev = threading.Event()
    cancel_ev.set()
    assert search_workspace_files(ws_dir, FindQuery("TargetKeyword"), cancel_event=cancel_ev) == []


def test_notepad_sidebar_outline_find_in_files_watcher_and_exports(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Folder tree, Outline jump, async Find in Files, External Watcher, and HTML/PDF exports."""
    ws_dir = tmp_path / "notes_ws"
    ws_dir.mkdir()
    guide_md = ws_dir / "guide.md"
    guide_md.write_text(
        "# Chapter One\nIntro text\n## Section Alpha\nNeedleToken line\n### Subheading\n",
        encoding="utf-8",
    )
    plain_txt = ws_dir / "todo.txt"
    plain_txt.write_text("Buy milk\nNeedleToken in txt\n", encoding="utf-8")

    settings_svc = SettingsService(tmp_path / "config" / "settings.json")
    settings = AppSettings(language="en", theme="dark")
    translator = Translator("en")

    mod = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "sessions",
    )
    qtbot.addWidget(mod)
    mod.show()
    QApplication.processEvents()

    try:
        view = mod.workspace_view
        view.set_sidebar_visible(True)
        view.sidebar.set_root_folder(ws_dir)
        assert view.sidebar.file_tree.topLevelItemCount() == 2

        # Open guide.md via workspace view and verify Outline populates & jumps
        view.open_files([guide_md])
        view._refresh_outline()
        assert view.sidebar.outline_list.count() == 3
        item_alpha = view.sidebar.outline_list.item(1)
        assert item_alpha is not None
        assert "Section Alpha" in item_alpha.text()
        view.sidebar._on_outline_clicked(item_alpha)
        editor = view.current_editor()
        assert editor is not None
        assert editor.textCursor().blockNumber() + 1 == 3

        # Async Find in Files on QThreadPool finds both guide.md and todo.txt
        view.open_find_in_files()
        view.sidebar.find_files_edit.setText("NeedleToken")
        view.sidebar.run_find_in_files()
        qtbot.waitUntil(lambda: view.sidebar.search_results_list.count() == 2, timeout=5000)

        # Clicking todo.txt match opens todo.txt and jumps to line 2
        todo_item = next(
            view.sidebar.search_results_list.item(i)
            for i in range(2)
            if "todo.txt" in view.sidebar.search_results_list.item(i).text()
        )
        view.sidebar._on_search_result_activated(todo_item)
        cur_doc = view.current_document()
        assert cur_doc is not None
        assert cur_doc.file_path == plain_txt.resolve()
        cur_ed = view.current_editor()
        assert cur_ed is not None
        assert cur_ed.textCursor().blockNumber() + 1 == 2

        # External File Watcher: modify dirty buffer externally -> Keep vs Reload
        cur_ed.setPlainText("User unsaved draft edit")
        plain_txt.write_text("External disk version\n", encoding="utf-8")
        changed_ids = view.check_external_changes()
        assert cur_doc.doc_id in changed_ids
        assert view.external_banner.isVisible() is True

        # Keep buffer dismisses banner without overwriting unsaved user text
        view.keep_active_buffer()
        assert view.external_banner.isVisible() is False
        assert cur_ed.toPlainText() == "User unsaved draft edit"

        # Modify again externally and reload from disk
        plain_txt.write_text("Fresh disk content v2\n", encoding="utf-8")
        assert cur_doc.doc_id in view.check_external_changes()
        view.reload_active_from_disk()
        assert cur_ed.toPlainText() == "Fresh disk content v2\n"
        assert cur_doc.dirty is False

        # Switch back to guide.md and test HTML & PDF export
        view.open_files([guide_md])
        out_html = tmp_path / "exports" / "guide.html"
        out_pdf = tmp_path / "exports" / "guide.pdf"
        assert view.export_current_to_html(out_html) == out_html.resolve()
        assert view.export_current_to_pdf(out_pdf) == out_pdf.resolve()
        assert "<h1>Chapter One</h1>" in out_html.read_text(encoding="utf-8")
        assert out_pdf.read_bytes().startswith(b"%PDF-")
    finally:
        mod.close()
