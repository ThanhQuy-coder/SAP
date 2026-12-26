"""Integration tests for Round 2 combinatorial Markdown, Code Block, Explorer, and Icon."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtWidgets import QApplication, QMessageBox, QTreeWidgetItem
from pytestqt.qtbot import QtBot

from sap.application import AppSettings, SettingsService
from sap.apps.notepad.application import WorkspaceService
from sap.apps.notepad.core import scan_workspace_tree
from sap.apps.notepad.infrastructure import MarkdownItRenderer
from sap.apps.notepad.presentation import NotepadModule
from sap.apps.notepad.presentation.editor_widget import PlainCodeEditor
from sap.platform.win32_assoc import (
    InMemoryRegistryBackend,
    is_open_with_registered,
    register_open_with_sap,
    unregister_open_with_sap,
)
from sap.presentation.i18n import Translator


def _send_key(
    widget: PlainCodeEditor,
    key: Qt.Key,
    modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
    text: str = "",
) -> None:
    ev = QKeyEvent(QKeyEvent.Type.KeyPress, key, modifiers, text)
    QApplication.sendEvent(widget, ev)


def test_editor_combinatorial_list_quote_task_tab_link_table_and_highlighter(
    qtbot: QtBot,
) -> None:
    """Combinatorial edits preserve layers, auto-renumber lists, and highlight cleanly."""
    ed = PlainCodeEditor(theme_name="dark", markdown_mode=True)
    qtbot.addWidget(ed)
    ed.show()

    # 1. Start plain line -> Bullet -> Task -> Quote -> Tab -> Shift+Tab -> Numbered
    ed.setPlainText("Core feature")
    c = ed.textCursor()
    c.setPosition(4)
    ed.setTextCursor(c)

    ed.toggle_bullet_list()
    assert ed.toPlainText() == "- Core feature"

    ed.toggle_task_at_cursor()
    assert ed.toPlainText() == "- [ ] Core feature"

    ed.toggle_task_at_cursor()
    assert ed.toPlainText() == "- [x] Core feature"

    ed.toggle_quote()
    assert ed.toPlainText() == "> - [x] Core feature"

    _send_key(ed, Qt.Key.Key_Tab)
    assert ed.toPlainText() == "\t> - [x] Core feature"

    _send_key(ed, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
    assert ed.toPlainText() == "> - [x] Core feature"

    ed.toggle_numbered_list()
    assert ed.toPlainText() == "> 1. Core feature"

    ed.toggle_heading(2)
    assert ed.toPlainText() == "> ## Core feature"

    ed.toggle_heading(2)
    assert ed.toPlainText() == "> Core feature"

    # 2. Numbered list auto-renumbering on Enter in middle + empty Enter exit + Tab indent
    ed.setPlainText("1. Alpha\n2. Beta\n3. Gamma")
    cur = ed.textCursor()
    blk_beta = ed.document().findBlockByNumber(1)
    cur.setPosition(blk_beta.position() + len(blk_beta.text()))
    ed.setTextCursor(cur)

    _send_key(ed, Qt.Key.Key_Return)
    assert ed.toPlainText() == "1. Alpha\n2. Beta\n3. \n4. Gamma"

    # Pressing Enter on the empty "3. " exits the list cleanly and renumbers Gamma back to 3.
    _send_key(ed, Qt.Key.Key_Return)
    assert ed.toPlainText() == "1. Alpha\n2. Beta\n\n3. Gamma"

    # Tab indent on "2. Beta" turns it into nested "1. Beta" and shifts "3. Gamma" to "2. Gamma"
    ed.setPlainText("1. Alpha\n2. Beta\n3. Gamma")
    blk2 = ed.document().findBlockByNumber(1)
    c2 = ed.textCursor()
    c2.setPosition(blk2.position() + len(blk2.text()))
    ed.setTextCursor(c2)
    _send_key(ed, Qt.Key.Key_Tab)
    assert ed.toPlainText() == "1. Alpha\n\t1. Beta\n2. Gamma"

    _send_key(ed, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
    assert ed.toPlainText() == "1. Alpha\n2. Beta\n3. Gamma"

    # 3. Link, Table, Wrap & Highlighter collision test (code/URL protect from italic `_`/`*`)
    ed.setPlainText("> ## Section *italic* `snake_case_code` [docs](https://a.local/x_y_z)")
    c_end = ed.textCursor()
    c_end.setPosition(len(ed.toPlainText()))
    ed.setTextCursor(c_end)
    ed.insert_link()
    assert "[link](https://)" in ed.toPlainText()

    ed.insert_table()
    full_txt = ed.toPlainText()
    assert "| Column 1 | Column 2 |" in full_txt

    # Verify highlighter protects inline code & link URL from getting italic font applied
    first_blk = ed.document().findBlockByNumber(0)
    layout = first_blk.layout()
    formats = layout.formats()
    text_line = first_blk.text()
    code_start = text_line.index("`snake_case_code`")
    url_start = text_line.index("[docs](https://a.local/x_y_z)")
    code_ranges = [
        r for r in formats if r.start <= code_start < r.start + r.length and r.format.fontItalic()
    ]
    assert code_ranges == []
    url_ranges = [
        r
        for r in formats
        if r.start <= url_start + 12 < r.start + r.length
        and r.format.foreground().color() != QColor()
    ]
    assert len(url_ranges) >= 1

    # Verify final combined buffer renders cleanly with zero malformed tags
    rendered_html = MarkdownItRenderer().render_html(full_txt, theme_name="light")
    assert '<table class="md-table"' in rendered_html
    assert "<code>snake_case_code</code>" in rendered_html


def test_code_block_multiline_insert_enter_indent_and_ctrl_enter_exit(qtbot: QtBot) -> None:
    """Code Block makes multi-line fence, keeps indent on Enter, exits with Ctrl+Enter."""
    ed = PlainCodeEditor(theme_name="dark", markdown_mode=True)
    qtbot.addWidget(ed)
    ed.show()

    # Empty document: creates multi-line fenced code block with cursor inside empty body line
    ed.setPlainText("")
    ed.insert_code_block()
    lines = ed.toPlainText().split("\n")
    assert len(lines) >= 4
    assert lines[0] == "```"
    assert lines[-1] == "```"
    assert ed.textCursor().blockNumber() == 1

    # Typing indented list-like syntax + Enter inside fenced block preserves indent, no `- `
    ed.textCursor().insertText("    - literal_flag")
    _send_key(ed, Qt.Key.Key_Return)
    blk2_text = ed.document().findBlockByNumber(2).text()
    assert blk2_text == "    "

    # Ctrl+Enter inside fenced block exits cleanly below closing fence
    ed.exit_code_block_or_toggle_task()
    assert ed.textCursor().blockNumber() > lines.index("```", 1)

    # Clicking Code Block on an existing text line inserts the fenced block on a new line below
    ed.setPlainText("Header paragraph")
    cur = ed.textCursor()
    cur.setPosition(6)
    ed.setTextCursor(cur)
    ed.insert_code_block()
    assert ed.toPlainText().startswith("Header paragraph\n```\n")
    assert ed.toPlainText().endswith("\n```")

    # Selecting multi-line snippet wraps cleanly inside fences, then unwrapping removes fences
    ed.setPlainText("x = 1\ny = 2")
    ed.selectAll()
    ed.insert_code_block()
    assert ed.toPlainText() == "```\nx = 1\ny = 2\n```"
    cur_in = ed.textCursor()
    cur_in.setPosition(5)
    ed.setTextCursor(cur_in)
    ed.insert_code_block()
    assert "```" not in ed.toPlainText()
    assert "x = 1" in ed.toPlainText()


def test_sidebar_file_explorer_up_f2_delete_and_non_md_external_launch(
    qtbot: QtBot,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sidebar File Explorer navigates, renames (F2), trashes, and opens external files."""
    ws_root = tmp_path / "explorer_root"
    sub_dir = ws_root / "projects"
    sub_dir.mkdir(parents=True)
    md_file = sub_dir / "plan.md"
    md_file.write_text("# Sprint Plan\nDetails\n", encoding="utf-8")
    png_file = sub_dir / "diagram.png"
    png_file.write_bytes(b"\x89PNG\r\n\x1a\n")

    # Core scan_workspace_tree keeps include_all_files=False by default for legacy tests
    assert all(n.name != "diagram.png" for n in scan_workspace_tree(sub_dir))
    assert any(
        n.name == "diagram.png" for n in scan_workspace_tree(sub_dir, include_all_files=True)
    )

    trashed: list[Path] = []
    launched_external: list[Path] = []

    def fake_trash(path: Path) -> None:
        trashed.append(path)
        path.unlink()

    def fake_external(path: Path) -> bool:
        launched_external.append(path)
        return True

    ws_svc = WorkspaceService(trash_fn=fake_trash)
    settings_svc = SettingsService(tmp_path / "config" / "settings.json")
    settings = AppSettings(language="en", theme="light")
    translator = Translator("en")

    mod = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "sessions",
        workspace_service=ws_svc,
        open_external_cb=fake_external,
    )
    qtbot.addWidget(mod)
    mod.show()

    try:
        view = mod.workspace_view
        view.set_sidebar_visible(True)
        sidebar = view.sidebar
        sidebar.set_root_folder(ws_root)

        # Navigate into subfolder on double-click / activation
        sub_item = _find_item_by_name(sidebar.file_tree.invisibleRootItem(), "projects")
        assert sub_item is not None
        sidebar._on_tree_item_activated(sub_item, 0)
        assert sidebar.root_folder == sub_dir.resolve()
        assert sidebar.up_folder_btn.isEnabled() is True

        # Non-md file shows in explorer; single click does NOT launch external app, activate DOES
        png_item = _find_item_by_name(sidebar.file_tree.invisibleRootItem(), "diagram.png")
        assert png_item is not None
        sidebar._on_tree_item_clicked(png_item, 0)
        assert launched_external == []
        sidebar._on_tree_item_activated(png_item, 0)
        assert launched_external == [png_file.resolve()]

        # Open plan.md, trigger F2 inline rename commit, and verify open tab updates
        plan_item = _find_item_by_name(sidebar.file_tree.invisibleRootItem(), "plan.md")
        assert plan_item is not None
        sidebar._on_tree_item_clicked(plan_item, 0)
        QApplication.processEvents()
        doc = view.current_document()
        assert doc is not None and doc.title == "plan.md"

        sidebar.file_tree.setCurrentItem(plan_item)
        plan_item.setText(0, "plan_v2.md")
        new_plan = sub_dir / "plan_v2.md"
        assert new_plan.is_file()
        assert doc.file_path == new_plan.resolve()
        assert doc.title == "plan_v2.md"
        assert "plan_v2.md" in view.tabs.tabText(view.tabs.currentIndex())

        # Navigate Up 1 Level back to ws_root and confirm subfolder "projects" is selected
        assert sidebar.navigate_up_folder() is True
        assert sidebar.root_folder == ws_root.resolve()
        cur_item = sidebar.file_tree.currentItem()
        assert cur_item is not None and cur_item.text(0) == "projects"

        # Navigate back into projects and delete diagram.png via confirmation -> Recycle Bin fn
        sidebar.set_root_folder(sub_dir)
        png_item_2 = _find_item_by_name(sidebar.file_tree.invisibleRootItem(), "diagram.png")
        assert png_item_2 is not None
        sidebar.file_tree.setCurrentItem(png_item_2)
        monkeypatch.setattr(
            QMessageBox,
            "question",
            lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
        )
        assert sidebar.delete_selected() is True
        assert trashed == [png_file.resolve()]
        assert not png_file.exists()
    finally:
        mod.close()


def test_explorer_context_menu_registers_app_sap_icon() -> None:
    """HKCU Open-With registration writes Icon value alongside command and cleans both."""
    backend = InMemoryRegistryBackend()
    register_open_with_sap(
        label="Open with SAP Notepad",
        launch_command='"C:\\SAP\\SAP.exe" "%1"',
        icon_location="C:\\SAP\\SAP.exe,0",
        backend=backend,
    )
    assert is_open_with_registered(backend=backend)
    assert (
        backend.get_named_value(
            r"Software\Classes\SystemFileAssociations\.md\shell\SAPNotepad",
            "Icon",
        )
        == "C:\\SAP\\SAP.exe,0"
    )
    unregister_open_with_sap(backend=backend)
    assert backend.values == {}
    assert backend.named_values == {}


def _find_item_by_name(parent: QTreeWidgetItem, name: str) -> QTreeWidgetItem | None:
    for idx in range(parent.childCount()):
        child = parent.child(idx)
        if child is None:
            continue
        if child.text(0) == name:
            return child
    return None


@pytest.mark.parametrize(("marker", "next_marker"), [("- ", "- "), ("1. ", "2. ")])
def test_three_enters_after_list_item(qtbot: QtBot, marker: str, next_marker: str) -> None:
    """Continue, remove the empty marker, then move to the third line."""
    ed = PlainCodeEditor(theme_name="dark", markdown_mode=True)
    qtbot.addWidget(ed)
    if marker == "- ":
        ed.toggle_bullet_list()
    else:
        ed.toggle_numbered_list()
    ed.insertPlainText("Alpha")
    first = marker + "Alpha"
    for suffix, row in [("\n" + next_marker, 1), ("\n", 1), ("\n\n", 2)]:
        _send_key(ed, Qt.Key.Key_Return, text="\r")
        assert ed.toPlainText() == first + suffix
        assert ed.textCursor().blockNumber() == row
        assert not ed.textCursor().hasSelection()
