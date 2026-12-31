"""Check editor and sidebar behavior across their new component boundaries."""

from pathlib import Path
from unittest.mock import patch

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from sap.application import AppSettings, SettingsService
from sap.apps.notepad.application import WorkspaceService
from sap.apps.notepad.presentation import NotepadModule
from sap.apps.notepad.presentation.workspace_sidebar import WorkspaceSidebar
from sap.presentation.i18n import Translator


def test_latest_search_wins_even_when_first_finishes_last(qtbot: QtBot, tmp_path: Path) -> None:
    (tmp_path / "note.md").write_text("first\nsecond", encoding="utf8")
    sidebar = WorkspaceSidebar(Translator("en"), WorkspaceService())
    qtbot.addWidget(sidebar)
    sidebar.set_root_folder(tmp_path)
    with patch(
        "sap.apps.notepad.presentation.controllers.workspace_search.run_in_background"
    ) as run:
        sidebar.find_files_edit.setText("first")
        sidebar.run_find_in_files()
        first = run.call_args
        queued = first.args[0]()
        sidebar.find_files_edit.setText("second")
        sidebar.run_find_in_files()
        last = run.call_args
        assert queued[0].is_set()
        last.kwargs["on_success"](last.args[0]())
        first.kwargs["on_success"](queued)
    assert sidebar.search_results_list.count() == 1
    item = sidebar.search_results_list.item(0)
    assert item is not None and "second" in item.text()


def test_tree_filter_preserves_ancestors_and_matching_folder_children(
    qtbot: QtBot, tmp_path: Path
) -> None:
    folder = tmp_path / "Notes"
    folder.mkdir()
    target = folder / "alpha.md"
    target.touch()
    (folder / "beta.md").touch()
    sidebar = WorkspaceSidebar(Translator("en"), WorkspaceService())
    qtbot.addWidget(sidebar)
    sidebar.set_root_folder(tmp_path)
    tree = sidebar.file_tree
    sidebar.tree_filter_edit.setText("ALPHA")
    assert sidebar.select_path_in_tree(target)
    parent = tree.topLevelItem(0)
    assert parent is not None and parent.isExpanded() and not parent.isHidden()
    sibling = parent.child(1)
    assert sibling is not None and sibling.isHidden()
    sidebar.tree_filter_edit.setText("notes")
    assert not sibling.isHidden()
    sidebar.tree_filter_edit.setText("absent")
    assert parent.isHidden()
    sidebar.tree_filter_edit.clear()
    assert not parent.isHidden()


def test_edit_undo_and_cursor_survive_tab_switch(qtbot: QtBot, tmp_path: Path) -> None:
    module = NotepadModule(
        translator=Translator("en"),
        settings=AppSettings(),
        settings_service=SettingsService(tmp_path / "settings.json"),
        session_dir=tmp_path / "sessions",
    )
    qtbot.addWidget(module)
    view = module.workspace_view
    path = tmp_path / "draft.md"
    path.write_text("label", encoding="utf8")
    view.open_files([path])
    editor = view.current_editor()
    assert editor is not None
    index = view.tabs.currentIndex()
    editor.selectAll()
    editor.insert_link()
    assert editor.textCursor().selectedText() == "https://"
    view.new_tab()
    view.tabs.setCurrentIndex(index)
    assert view.current_editor() is editor
    assert editor.textCursor().selectedText() == "https://"
    QTest.keyClick(editor, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert editor.toPlainText() == "label"
    editor.redo()
    assert editor.toPlainText() == "[label](https://)"


@pytest.mark.parametrize("change", ["folder", "empty", "invalid"])
def test_search_context_invalidates_queued_result(
    qtbot: QtBot, tmp_path: Path, change: str
) -> None:
    (tmp_path / "note.md").write_text("match", encoding="utf8")
    sidebar = WorkspaceSidebar(Translator("en"), WorkspaceService())
    qtbot.addWidget(sidebar)
    sidebar.set_root_folder(tmp_path)
    with patch(
        "sap.apps.notepad.presentation.controllers.workspace_search.run_in_background"
    ) as run:
        sidebar.find_files_edit.setText("match")
        sidebar.run_find_in_files()
        queued = run.call_args.args[0]()
        if change == "folder":
            (tmp_path / "other").mkdir()
            sidebar.set_root_folder(tmp_path / "other")
        elif change == "empty":
            sidebar.find_files_edit.clear()
        else:
            sidebar.ff_regex_btn.setChecked(True)
            sidebar.find_files_edit.setText("[")
            sidebar.run_find_in_files()
        run.call_args.kwargs["on_success"](queued)
    assert queued[0].is_set() and sidebar.search_results_list.count() == 0
    assert bool(sidebar.find_files_status_lbl.text()) == (change == "invalid")
