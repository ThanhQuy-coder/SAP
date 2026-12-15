"""Enhanced QPlainTextEdit code/Markdown editor with highlighter, smart editing, and zoom."""

from __future__ import annotations

import re
from collections.abc import Callable

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QTextCursor,
    QTextFormat,
    QWheelEvent,
)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from sap.apps.notepad.core import (
    FindMatch,
    apply_wrap_format,
    compute_smart_newline,
    toggle_heading_prefix,
    toggle_task_checkbox,
)
from sap.apps.notepad.presentation.markdown_highlighter import MarkdownSyntaxHighlighter
from sap.presentation.themes import get_palette

_OPEN_TO_CLOSE: dict[str, str] = {
    "(": ")",
    "[": "]",
    "{": "}",
    '"': '"',
    "`": "`",
    "*": "*",
}
_CLOSING_CHARS = frozenset(_OPEN_TO_CLOSE.values())
_SYMMETRIC_PAIRS = frozenset({'"', "`", "*"})
_LIST_OR_QUOTE_LINE_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|>\s*)")


class _LineNumberArea(QWidget):
    """Left gutter widget rendering 1-based line numbers synchronized with PlainCodeEditor."""

    def __init__(self, editor: PlainCodeEditor) -> None:
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event: QPaintEvent) -> None:
        self._editor.paint_line_numbers(event)


class PlainCodeEditor(QPlainTextEdit):
    """QPlainTextEdit enhanced with Markdown syntax highlighting, smart lists, and zoom."""

    cursor_coords_changed = Signal(int, int)
    zoom_changed = Signal(int)

    def __init__(
        self,
        *,
        theme_name: str = "dark",
        font_family: str = "Consolas",
        font_size: int = 11,
        tab_size: int = 4,
        word_wrap: bool = True,
        show_line_numbers: bool = True,
        markdown_mode: bool = True,
        auto_pair: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("CodeEditor")
        self._theme_name = theme_name
        self._base_font_family = font_family
        self._font_size = font_size
        self._tab_size = max(2, min(8, tab_size))
        self._show_line_numbers = show_line_numbers
        self._markdown_mode = markdown_mode
        self._auto_pair = auto_pair
        self._search_matches: list[FindMatch] = []
        self._active_match_idx: int = -1

        self._line_number_area = _LineNumberArea(self)
        self._highlighter = MarkdownSyntaxHighlighter(self.document(), theme_name=theme_name)
        self._highlighter.set_enabled(markdown_mode)

        self.apply_editor_preferences(
            font_family=font_family,
            font_size=font_size,
            tab_size=tab_size,
            word_wrap=word_wrap,
            show_line_numbers=show_line_numbers,
            auto_pair=auto_pair,
        )

        self.blockCountChanged.connect(lambda _cnt: self._update_line_number_area_width())
        self.updateRequest.connect(self._update_line_number_area)
        self.cursorPositionChanged.connect(self._on_cursor_moved)

        self._update_line_number_area_width()
        self._refresh_extra_selections()

    def set_markdown_mode(self, enabled: bool) -> None:
        """Toggle Markdown syntax highlighting and smart list continuation."""
        self._markdown_mode = enabled
        self._highlighter.set_enabled(enabled)

    def set_theme(self, theme_name: str) -> None:
        """Update gutter, highlighter, current line, and search highlight colors."""
        self._theme_name = theme_name
        self._highlighter.set_theme(theme_name)
        self._line_number_area.update()
        self._refresh_extra_selections()

    def apply_editor_preferences(
        self,
        *,
        font_family: str,
        font_size: int,
        tab_size: int,
        word_wrap: bool,
        show_line_numbers: bool,
        auto_pair: bool = True,
    ) -> None:
        """Apply font, tab width, wrap mode, auto-pairing, and gutter visibility."""
        self._base_font_family = font_family
        self._font_size = max(8, min(32, font_size))
        self._tab_size = max(2, min(8, tab_size))
        self._show_line_numbers = show_line_numbers
        self._auto_pair = auto_pair

        font = QFont(self._base_font_family, self._font_size)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)
        self.document().setDocumentMargin(14)
        self._apply_tab_stop_distance()
        self.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth
            if word_wrap
            else QPlainTextEdit.LineWrapMode.NoWrap
        )
        self._line_number_area.setVisible(show_line_numbers)
        self._update_line_number_area_width()
        self._line_number_area.update()

    def set_font_size(self, size: int) -> None:
        """Set editor font size clamped between 8pt and 32pt."""
        clamped = max(8, min(32, size))
        if clamped == self._font_size:
            return
        self._font_size = clamped
        font = self.font()
        font.setPointSize(clamped)
        self.setFont(font)
        self._apply_tab_stop_distance()
        self._update_line_number_area_width()
        self.zoom_changed.emit(clamped)

    def _apply_tab_stop_distance(self) -> None:
        """Use Word-like deep tab stop (~1.27 cm / 48px at default font size)."""
        space_px = max(4.0, float(self.fontMetrics().horizontalAdvance(" ")))
        word_px = 48.0 * (self._font_size / 11.0) * (self._tab_size / 4.0)
        self.setTabStopDistance(max(word_px, space_px * self._tab_size))

    def indent_lines(self) -> None:
        """Indent active line or selection by one Word-style Tab stop."""
        self._handle_tab_indent(unindent=False)

    def outdent_lines(self) -> None:
        """Outdent active line or selection by one Tab or up to tab_size spaces."""
        self._handle_tab_indent(unindent=True)

    def adjust_zoom(self, delta: int) -> None:
        """Zoom editor font size by ``delta`` points."""
        self.set_font_size(self._font_size + delta)

    def wrap_selection(
        self,
        prefix: str,
        suffix: str | None = None,
        *,
        placeholder: str = "text",
    ) -> None:
        """Wrap or unwrap the active selection with Markdown inline delimiters."""
        cursor = self.textCursor()
        full_text = self.toPlainText()
        sel_start = cursor.selectionStart()
        sel_end = cursor.selectionEnd()
        updated, new_start, new_end = apply_wrap_format(
            full_text,
            sel_start,
            sel_end,
            prefix,
            suffix,
            placeholder=placeholder,
        )
        # Apply minimal diff via edit block to keep Undo clean
        cursor.beginEditBlock()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(updated)
        cursor.endEditBlock()
        next_cursor = self.textCursor()
        next_cursor.setPosition(new_start)
        next_cursor.setPosition(new_end, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(next_cursor)

    def toggle_heading(self, level: int) -> None:
        """Toggle Markdown ATX heading ``#``..``######`` on the active line."""
        self._transform_current_line(lambda line: toggle_heading_prefix(line, level))

    def toggle_task_at_cursor(self) -> None:
        """Toggle `- [ ]` <-> `- [x]` on the active line."""
        self._transform_current_line(toggle_task_checkbox)

    def toggle_line_prefix(self, prefix: str) -> None:
        """Toggle or apply a line prefix (e.g. `> `, `- `, `1. `) on the current line."""

        def _apply(line: str) -> str:
            if line.startswith(prefix):
                return line[len(prefix) :]
            return f"{prefix}{line}"

        self._transform_current_line(_apply)

    def insert_code_block(self) -> None:
        """Insert a fenced Markdown code block wrapping the selection if present."""
        cursor = self.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n")
        cursor.beginEditBlock()
        if selected:
            cursor.insertText(f"```\n{selected}\n```")
        else:
            start_pos = cursor.position()
            cursor.insertText("```\n\n```")
            cursor.setPosition(start_pos + 4)
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    def insert_link(self) -> None:
        """Insert a Markdown `[title](https://)` link template wrapping selection."""
        cursor = self.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n")
        label = selected or "link"
        snippet = f"[{label}](https://)"
        pos = cursor.selectionStart()
        cursor.insertText(snippet)
        # Select `https://` or place cursor at URL end
        url_start = pos + len(label) + 3
        cursor.setPosition(url_start)
        cursor.setPosition(url_start + len("https://"), QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cursor)

    def insert_table(self) -> None:
        """Insert a clean 2-column GFM Markdown table template."""
        snippet = "\n| Column 1 | Column 2 |\n| :--- | :--- |\n| Value 1 | Value 2 |\n"
        self.textCursor().insertText(snippet)

    def move_lines(self, delta: int) -> None:
        """Move current line up (delta=-1) or down (delta=+1)."""
        cursor = self.textCursor()
        doc = self.document()
        blk_num = cursor.blockNumber()
        target_num = blk_num + delta
        if target_num < 0 or target_num >= doc.blockCount():
            return

        cur_blk = doc.findBlockByNumber(blk_num)
        tgt_blk = doc.findBlockByNumber(target_num)
        cur_txt = cur_blk.text()
        tgt_txt = tgt_blk.text()
        col = cursor.positionInBlock()

        work = self.textCursor()
        work.beginEditBlock()
        first_blk, second_blk = (tgt_blk, cur_blk) if delta < 0 else (cur_blk, tgt_blk)
        first_txt, second_txt = (cur_txt, tgt_txt) if delta < 0 else (tgt_txt, cur_txt)
        work.setPosition(first_blk.position())
        work.setPosition(
            second_blk.position() + len(second_blk.text()), QTextCursor.MoveMode.KeepAnchor
        )
        work.insertText(f"{first_txt}\n{second_txt}")
        work.endEditBlock()

        dest_blk = doc.findBlockByNumber(target_num)
        new_cursor = self.textCursor()
        new_cursor.setPosition(dest_blk.position() + min(col, len(dest_blk.text())))
        self.setTextCursor(new_cursor)

    def duplicate_line(self) -> None:
        """Duplicate the active line directly below."""
        cursor = self.textCursor()
        block = cursor.block()
        line_text = block.text()
        col = cursor.positionInBlock()
        work = self.textCursor()
        work.beginEditBlock()
        work.setPosition(block.position() + len(line_text))
        work.insertText(f"\n{line_text}")
        work.endEditBlock()
        next_blk = block.next()
        if next_blk.isValid():
            moved = self.textCursor()
            moved.setPosition(next_blk.position() + min(col, len(next_blk.text())))
            self.setTextCursor(moved)

    def jump_to_location(self, line: int, column: int = 1) -> None:
        """Move cursor to 1-based ``(line, column)`` and scroll line into view."""
        doc = self.document()
        block = doc.findBlockByNumber(max(0, min(doc.blockCount() - 1, line - 1)))
        if not block.isValid():
            return
        col_offset = min(max(0, column - 1), max(0, block.length() - 1))
        cursor = self.textCursor()
        cursor.setPosition(block.position() + col_offset)
        self.setTextCursor(cursor)
        self.centerCursor()
        self.setFocus()

    def set_search_highlights(self, matches: list[FindMatch], active_index: int) -> None:
        """Highlight all search matches and emphasize the active match."""
        self._search_matches = matches
        self._active_match_idx = active_index
        self._refresh_extra_selections()

    def clear_search_highlights(self) -> None:
        """Remove search highlights cleanly."""
        self._search_matches = []
        self._active_match_idx = -1
        self._refresh_extra_selections()

    def line_number_area_width(self) -> int:
        """Compute left gutter width in pixels based on document line count."""
        if not self._show_line_numbers:
            return 0
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 22 + self.fontMetrics().horizontalAdvance("9") * digits

    def paint_line_numbers(self, event: QPaintEvent) -> None:
        """Paint 1-based line numbers into the left gutter widget."""
        if not self._show_line_numbers:
            return
        palette = get_palette(self._theme_name)
        is_dark = palette.name == "dark"
        gutter_bg = QColor("#111726" if is_dark else "#f5f7fb")
        divider_col = QColor("#1f2940" if is_dark else "#e2e8f0")

        painter = QPainter(self._line_number_area)
        painter.fillRect(event.rect(), gutter_bg)
        width = self._line_number_area.width()
        painter.setPen(divider_col)
        painter.drawLine(width - 1, event.rect().top(), width - 1, event.rect().bottom())

        current_block_num = self.textCursor().blockNumber()
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        line_h = self.fontMetrics().height()

        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                color = QColor(
                    palette.accent if block_number == current_block_num else palette.text_muted
                )
                painter.setPen(color)
                painter.drawText(
                    0,
                    top,
                    width - 9,
                    line_h,
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    str(block_number + 1),
                )
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            block_number += 1

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Reposition line number gutter on editor resize."""
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_number_area.setGeometry(
            QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height())
        )

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Support Ctrl+Wheel zooming smoothly."""
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = 1 if event.angleDelta().y() > 0 else -1
            self.adjust_zoom(delta)
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Handle Word-like Tab indent, smart Markdown newlines, and delimiter auto-pairing."""
        mods = event.modifiers()
        if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and bool(
            mods & Qt.KeyboardModifier.ControlModifier
        ):
            event.ignore()
            return
        if event.key() == Qt.Key.Key_Tab and not (mods & Qt.KeyboardModifier.ControlModifier):
            self._handle_tab_indent(unindent=False)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Backtab:
            self._handle_tab_indent(unindent=True)
            event.accept()
            return

        if (
            self._markdown_mode
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and mods == Qt.KeyboardModifier.NoModifier
            and self._try_smart_newline()
        ):
            event.accept()
            return

        if self._auto_pair and mods in (
            Qt.KeyboardModifier.NoModifier,
            Qt.KeyboardModifier.ShiftModifier,
        ):
            ch = event.text()
            if ch and self._try_auto_pair(ch):
                event.accept()
                return

        super().keyPressEvent(event)

    def _try_smart_newline(self) -> bool:
        cursor = self.textCursor()
        if cursor.hasSelection():
            return False
        block = cursor.block()
        prefix_slice = block.text()[: cursor.positionInBlock()]
        handled, insert_txt, clear_line = compute_smart_newline(prefix_slice)
        if not handled:
            return False
        cursor.beginEditBlock()
        if clear_line:
            cursor.setPosition(block.position())
            cursor.setPosition(
                block.position() + len(block.text()),
                QTextCursor.MoveMode.KeepAnchor,
            )
            cursor.insertText("")
        else:
            cursor.insertText(insert_txt)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        return True

    def _try_auto_pair(self, ch: str) -> bool:
        cursor = self.textCursor()
        if ch in _OPEN_TO_CLOSE and cursor.hasSelection():
            closing = _OPEN_TO_CLOSE[ch]
            selected = cursor.selectedText().replace("\u2029", "\n")
            start = cursor.selectionStart()
            cursor.insertText(f"{ch}{selected}{closing}")
            cursor.setPosition(start + 1)
            cursor.setPosition(start + 1 + len(selected), QTextCursor.MoveMode.KeepAnchor)
            self.setTextCursor(cursor)
            return True

        doc_text = self.toPlainText()
        pos = cursor.position()
        next_char = doc_text[pos : pos + 1]
        prev_char = doc_text[pos - 1 : pos] if pos > 0 else ""

        # Skip over existing closing delimiter
        if (
            ch in _CLOSING_CHARS
            and next_char == ch
            and (ch not in _SYMMETRIC_PAIRS or prev_char != ch)
        ):
            cursor.movePosition(QTextCursor.MoveOperation.Right)
            self.setTextCursor(cursor)
            return True

        if ch not in _OPEN_TO_CLOSE:
            return False

        # Avoid pairing symmetric delimiters mid-word (e.g. `don't` or `foo*bar`)
        if ch in _SYMMETRIC_PAIRS and prev_char.isalnum():
            return False

        closing = _OPEN_TO_CLOSE[ch]
        cursor.insertText(f"{ch}{closing}")
        cursor.movePosition(QTextCursor.MoveOperation.Left)
        self.setTextCursor(cursor)
        return True

    def _transform_current_line(self, transform: Callable[[str], str]) -> None:
        cursor = self.textCursor()
        block = cursor.block()
        old_text = block.text()
        new_text = transform(old_text)
        cursor.beginEditBlock()
        cursor.setPosition(block.position())
        cursor.setPosition(block.position() + len(old_text), QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(new_text)
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    def _handle_tab_indent(self, *, unindent: bool) -> None:
        cursor = self.textCursor()
        if not cursor.hasSelection() and not unindent:
            block = cursor.block()
            line_text = block.text()
            pos_in_block = cursor.positionInBlock()
            leading_len = len(line_text) - len(line_text.lstrip(" \t"))
            is_list_line = self._markdown_mode and bool(_LIST_OR_QUOTE_LINE_RE.match(line_text))
            if pos_in_block <= leading_len or is_list_line:
                work = self.textCursor()
                work.beginEditBlock()
                work.setPosition(block.position())
                work.insertText("\t")
                work.endEditBlock()
                moved = self.textCursor()
                moved.setPosition(block.position() + pos_in_block + 1)
                self.setTextCursor(moved)
                return
            cursor.insertText("\t")
            return

        start = min(cursor.selectionStart(), cursor.selectionEnd())
        end = max(cursor.selectionStart(), cursor.selectionEnd())

        work = self.textCursor()
        work.beginEditBlock()
        work.setPosition(start)
        start_block = work.blockNumber()
        work.setPosition(end)
        if end > start and work.positionInBlock() == 0:
            end_block = max(start_block, work.blockNumber() - 1)
        else:
            end_block = work.blockNumber()

        doc = self.document()
        for blk_num in range(start_block, end_block + 1):
            block = doc.findBlockByNumber(blk_num)
            if not block.isValid():
                continue
            line_cursor = QTextCursor(block)
            if unindent:
                text = block.text()
                remove_n = 0
                if text.startswith("\t"):
                    remove_n = 1
                else:
                    for ch in text[: self._tab_size]:
                        if ch == " ":
                            remove_n += 1
                        else:
                            break
                if remove_n > 0:
                    line_cursor.movePosition(
                        QTextCursor.MoveOperation.Right,
                        QTextCursor.MoveMode.KeepAnchor,
                        remove_n,
                    )
                    line_cursor.removeSelectedText()
            else:
                line_cursor.insertText("\t")
        work.endEditBlock()

    def _update_line_number_area_width(self) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self._line_number_area.scroll(0, dy)
        else:
            self._line_number_area.update(
                0,
                rect.y(),
                self._line_number_area.width(),
                rect.height(),
            )
        if rect.contains(self.viewport().rect()):
            self._update_line_number_area_width()

    def _on_cursor_moved(self) -> None:
        cursor = self.textCursor()
        line = cursor.blockNumber() + 1
        col = cursor.positionInBlock() + 1
        self.cursor_coords_changed.emit(line, col)
        self._line_number_area.update()
        self._refresh_extra_selections()

    def _refresh_extra_selections(self) -> None:
        palette = get_palette(self._theme_name)
        selections: list[QTextEdit.ExtraSelection] = []

        if not self.isReadOnly():
            line_sel = QTextEdit.ExtraSelection()
            line_color = QColor(palette.bg_elevated)
            line_color.setAlpha(65 if palette.name == "dark" else 100)
            line_sel.format.setBackground(line_color)
            line_sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            line_cursor = self.textCursor()
            line_cursor.clearSelection()
            line_sel.cursor = line_cursor
            selections.append(line_sel)

        match_bg = QColor(palette.warning)
        match_bg.setAlpha(75)
        active_bg = QColor(palette.accent)
        active_bg.setAlpha(150)

        doc = self.document()
        for idx, match in enumerate(self._search_matches):
            sel = QTextEdit.ExtraSelection()
            sel_cursor = QTextCursor(doc)
            sel_cursor.setPosition(match.start)
            sel_cursor.setPosition(match.end, QTextCursor.MoveMode.KeepAnchor)
            sel.cursor = sel_cursor
            sel.format.setBackground(active_bg if idx == self._active_match_idx else match_bg)
            selections.append(sel)

        self.setExtraSelections(selections)
