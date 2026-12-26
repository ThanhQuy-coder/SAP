"""Enhanced QPlainTextEdit code/Markdown editor with highlighter, smart editing, and zoom."""

from __future__ import annotations

import re
from collections.abc import Callable

from PySide6.QtCore import QMimeData, QRect, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QTextBlockFormat,
    QTextCursor,
    QTextFormat,
    QWheelEvent,
)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from sap.apps.notepad.core import (
    FindMatch,
    apply_wrap_format,
    compute_smart_newline,
    find_fenced_code_block,
    format_markdown_document,
    parse_markdown_line,
    renumber_ordered_lists,
    toggle_bullet_lines,
    toggle_heading_lines,
    toggle_numbered_lines,
    toggle_quote_lines,
    toggle_task_lines,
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
    zoom_delta_requested = Signal(int)
    image_paste_requested = Signal(object)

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
        line_spacing: float = 1.6,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("CodeEditor")
        self._theme_name = theme_name
        self._base_font_family = font_family
        self._base_font_size = max(8, min(32, font_size))
        self._font_size = self._base_font_size
        self._zoom_percent = 100
        self._delegate_zoom = False
        self._tab_size = max(2, min(8, tab_size))
        self._show_line_numbers = show_line_numbers
        self._compact_gutter_hidden = False
        self._compact_padding = False
        self._line_spacing = round(max(1.0, min(2.0, float(line_spacing))), 2)
        self._markdown_mode = markdown_mode
        self._auto_pair = auto_pair
        self._search_matches: list[FindMatch] = []
        self._active_match_idx: int = -1
        self._cached_match_selections: list[QTextEdit.ExtraSelection] = []
        self._match_cache_theme: str = theme_name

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
            line_spacing=self._line_spacing,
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
        self._rebuild_match_selections()
        self._refresh_extra_selections()

    def _apply_editor_font(self, point_size: float) -> None:
        safe_family = re.sub(r"[\"'`;{}\r\n]", "", self._base_font_family).strip() or "Consolas"
        font = QFont(safe_family)
        font.setPointSizeF(point_size)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)
        self.document().setDefaultFont(font)
        # Override app-level QWidget font-size in dark/light QSS without dropping theme colors.
        self.setStyleSheet(
            f'QPlainTextEdit#CodeEditor {{ font-family: "{safe_family}", monospace; '
            f"font-size: {point_size:.1f}pt; }}"
        )
        self.ensurePolished()

    def apply_editor_preferences(
        self,
        *,
        font_family: str,
        font_size: int,
        tab_size: int,
        word_wrap: bool,
        show_line_numbers: bool,
        auto_pair: bool = True,
        line_spacing: float | None = None,
    ) -> None:
        """Apply font, tab width, wrap mode, auto-pairing, line spacing, and gutter visibility."""
        self._base_font_family = font_family
        self._base_font_size = max(8, min(32, font_size))
        scaled_pt = max(6.0, min(48.0, self._base_font_size * self._zoom_percent / 100.0))
        self._font_size = max(8, min(32, round(scaled_pt)))
        self._tab_size = max(2, min(8, tab_size))
        self._show_line_numbers = show_line_numbers
        self._auto_pair = auto_pair
        if line_spacing is not None:
            self._line_spacing = round(max(1.0, min(2.0, float(line_spacing))), 2)

        self._apply_editor_font(scaled_pt)
        self.document().setDocumentMargin(6 if self._compact_padding else 14)
        self._apply_tab_stop_distance()
        self.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth
            if word_wrap
            else QPlainTextEdit.LineWrapMode.NoWrap
        )
        self._apply_line_spacing_to_document()
        self._line_number_area.setVisible(show_line_numbers and not self._compact_gutter_hidden)
        self._update_line_number_area_width()
        self._line_number_area.update()

    @property
    def line_spacing(self) -> float:
        """Return active proportional line spacing multiplier (1.0..2.0)."""
        return self._line_spacing

    def set_line_spacing(self, spacing: float) -> None:
        """Apply proportional line spacing without modifying document dirty state or undo stack."""
        self._line_spacing = round(max(1.0, min(2.0, float(spacing))), 2)
        self._apply_line_spacing_to_document()

    def setPlainText(self, text: str) -> None:
        """Set editor text and immediately apply the configured line spacing."""
        super().setPlainText(text)
        self._apply_line_spacing_to_document()

    def set_compact_gutter_hidden(self, hidden: bool) -> None:
        """Temporarily hide line number gutter when window is extremely narrow."""
        if self._compact_gutter_hidden == hidden:
            return
        self._compact_gutter_hidden = hidden
        self._line_number_area.setVisible(
            self._show_line_numbers and not self._compact_gutter_hidden
        )
        self._update_line_number_area_width()
        self._line_number_area.update()

    def set_compact_padding(self, compact: bool) -> None:
        """Tighten internal document margin when window is in compact mini mode."""
        if self._compact_padding == compact:
            return
        self._compact_padding = compact
        self.document().setDocumentMargin(6 if compact else 14)

    def _apply_line_spacing_to_document(self) -> None:
        doc = self.document()
        was_modified = doc.isModified()
        fmt = QTextBlockFormat()
        fmt.setLineHeight(
            float(round(self._line_spacing * 100.0)),
            int(QTextBlockFormat.LineHeightTypes.ProportionalHeight.value),
        )
        self.blockSignals(True)
        try:
            cursor = QTextCursor(doc)
            cursor.select(QTextCursor.SelectionType.Document)
            cursor.mergeBlockFormat(fmt)
        finally:
            doc.setModified(was_modified)
            self.blockSignals(False)
        self._update_line_number_area_width()
        self._line_number_area.update()
        self.viewport().update()

    def set_delegate_zoom(self, delegate: bool) -> None:
        """Control whether Ctrl+Wheel emits zoom_delta_requested without local step."""
        self._delegate_zoom = delegate

    def set_zoom_percent(self, percent: int) -> None:
        """Apply synchronized percentage zoom (50%..250%) relative to base font size."""
        clamped = max(50, min(250, int(percent)))
        self._zoom_percent = clamped
        scaled_pt = max(6.0, min(48.0, self._base_font_size * clamped / 100.0))
        self._font_size = max(8, min(32, round(scaled_pt)))
        self._apply_editor_font(scaled_pt)
        self._apply_tab_stop_distance()
        self._update_line_number_area_width()
        self.zoom_changed.emit(clamped)

    def set_font_size(self, size: int) -> None:
        """Set editor font size clamped between 8pt and 32pt."""
        clamped = max(8, min(32, size))
        if clamped == self._font_size:
            return
        self._font_size = clamped
        self._apply_editor_font(float(clamped))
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
        if updated != full_text:
            # Apply minimal local diff to preserve scroll position and undo clarity
            p_len = 0
            max_p = min(len(full_text), len(updated))
            while p_len < max_p and full_text[p_len] == updated[p_len]:
                p_len += 1
            s_len = 0
            max_s = min(len(full_text) - p_len, len(updated) - p_len)
            while (
                s_len < max_s
                and full_text[len(full_text) - 1 - s_len] == updated[len(updated) - 1 - s_len]
            ):
                s_len += 1
            cursor.beginEditBlock()
            cursor.setPosition(p_len)
            cursor.setPosition(len(full_text) - s_len, QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(updated[p_len : len(updated) - s_len])
            cursor.endEditBlock()
        next_cursor = self.textCursor()
        next_cursor.setPosition(new_start)
        next_cursor.setPosition(new_end, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(next_cursor)

    def toggle_heading(self, level: int) -> None:
        """Toggle Markdown ATX heading ``#``..``######`` on active line(s)."""
        self._transform_selected_lines(lambda lines: toggle_heading_lines(lines, level))

    def toggle_task_at_cursor(self) -> None:
        """Toggle `- [ ]` <-> `- [x]` or convert line(s) to task checklist cleanly."""
        self._transform_selected_lines(toggle_task_lines)

    def exit_code_block_or_toggle_task(self) -> None:
        """Exit fenced code block when inside one, or toggle task checklist otherwise."""
        if self._markdown_mode:
            lines = self.toPlainText().splitlines()
            blk_num = self.textCursor().blockNumber()
            inside, _open_idx, close_idx, _prefix = find_fenced_code_block(lines, blk_num)
            if inside:
                doc = self.document()
                work = self.textCursor()
                work.beginEditBlock()
                if close_idx is not None:
                    close_blk = doc.findBlockByNumber(close_idx)
                    work.setPosition(close_blk.position() + len(close_blk.text()))
                    work.insertText("\n")
                else:
                    last_blk = doc.lastBlock()
                    work.setPosition(last_blk.position() + len(last_blk.text()))
                    work.insertText("\n```\n")
                work.endEditBlock()
                self.setTextCursor(work)
                return
        self.toggle_task_at_cursor()

    def toggle_quote(self) -> None:
        """Toggle ``> `` quote layer across active line(s) preserving Tab indentation."""
        self._transform_selected_lines(toggle_quote_lines)

    def toggle_bullet_list(self) -> None:
        """Toggle ``- `` bullet prefix across active line(s) without stacking markers."""
        self._transform_selected_lines(toggle_bullet_lines)

    def toggle_numbered_list(self) -> None:
        """Toggle sequential ``1. 2. 3.`` list markers across active line(s)."""
        self._transform_selected_lines(toggle_numbered_lines, renumber_after=True)

    def toggle_line_prefix(self, prefix: str) -> None:
        """Toggle or apply a line prefix safely across selected line(s)."""
        if prefix == "> ":
            self.toggle_quote()
            return
        if prefix == "- ":
            self.toggle_bullet_list()
            return
        if prefix == "1. ":
            self.toggle_numbered_list()
            return

        def _apply(lines: list[str]) -> list[str]:
            return [ln[len(prefix) :] if ln.startswith(prefix) else f"{prefix}{ln}" for ln in lines]

        self._transform_selected_lines(_apply)

    def insert_code_block(self) -> None:
        """Insert or unwrap a clean multi-line fenced Markdown code block."""
        cursor = self.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n")
        doc = self.document()

        if selected:
            sel_start = cursor.selectionStart()
            sel_end = cursor.selectionEnd()
            start_cur = QTextCursor(doc)
            start_cur.setPosition(sel_start)
            end_cur = QTextCursor(doc)
            end_cur.setPosition(sel_end)
            before_on_line = start_cur.block().text()[: start_cur.positionInBlock()]
            after_on_line = end_cur.block().text()[end_cur.positionInBlock() :]
            lead = "\n" if before_on_line.strip() else ""
            trail = "\n" if after_on_line.strip() else ""
            inner = selected.strip("\n")
            snippet = f"{lead}```\n{inner}\n```{trail}"
            cursor.beginEditBlock()
            cursor.setPosition(sel_start)
            cursor.setPosition(sel_end, QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(snippet)
            cursor.endEditBlock()
            self.setTextCursor(cursor)
            return

        lines = self.toPlainText().splitlines()
        blk_num = cursor.blockNumber()
        inside, open_idx, close_idx, _prefix = find_fenced_code_block(lines, blk_num)
        if inside and open_idx is not None:
            work = self.textCursor()
            work.beginEditBlock()
            if close_idx is not None and close_idx < doc.blockCount():
                c_blk = doc.findBlockByNumber(close_idx)
                c_cur = QTextCursor(c_blk)
                if close_idx > 0:
                    prev_blk = doc.findBlockByNumber(close_idx - 1)
                    c_cur.setPosition(prev_blk.position() + len(prev_blk.text()))
                    c_cur.setPosition(
                        c_blk.position() + len(c_blk.text()), QTextCursor.MoveMode.KeepAnchor
                    )
                else:
                    c_cur.setPosition(c_blk.position())
                    c_cur.setPosition(
                        c_blk.position() + len(c_blk.text()) + 1, QTextCursor.MoveMode.KeepAnchor
                    )
                c_cur.removeSelectedText()
            o_blk = doc.findBlockByNumber(open_idx)
            o_cur = QTextCursor(o_blk)
            if o_blk.next().isValid():
                o_cur.setPosition(o_blk.position())
                o_cur.setPosition(o_blk.next().position(), QTextCursor.MoveMode.KeepAnchor)
            else:
                o_cur.select(QTextCursor.SelectionType.BlockUnderCursor)
            o_cur.removeSelectedText()
            work.endEditBlock()
            return

        block = cursor.block()
        line_text = block.text()
        parsed = parse_markdown_line(line_text)
        prefix = f"{parsed.indent}{parsed.quote_prefix}"
        cursor.beginEditBlock()
        if line_text.strip():
            cursor.setPosition(block.position() + len(line_text))
            block_txt = f"\n{prefix}```\n{prefix}\n{prefix}\n{prefix}```"
            cursor.insertText(block_txt)
            cursor.setPosition(
                block.position() + len(line_text) + 1 + len(prefix) + 4 + len(prefix)
            )
        else:
            cursor.setPosition(block.position())
            cursor.setPosition(block.position() + len(line_text), QTextCursor.MoveMode.KeepAnchor)
            block_txt = f"{prefix}```\n{prefix}\n{prefix}\n{prefix}```"
            cursor.insertText(block_txt)
            cursor.setPosition(block.position() + len(prefix) + 4 + len(prefix))
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    def insert_link(self) -> None:
        """Insert a Markdown `[title](https://)` link template wrapping selection cleanly."""
        cursor = self.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n")
        pos = cursor.selectionStart()
        cursor.beginEditBlock()
        if selected and selected.strip().startswith(("http://", "https://", "mailto:")):
            url_val = selected.strip()
            snippet = f"[link]({url_val})"
            cursor.insertText(snippet)
            cursor.setPosition(pos + 1)
            cursor.setPosition(pos + 5, QTextCursor.MoveMode.KeepAnchor)
        else:
            label = selected or "link"
            snippet = f"[{label}](https://)"
            cursor.insertText(snippet)
            url_start = pos + len(label) + 3
            cursor.setPosition(url_start)
            cursor.setPosition(url_start + len("https://"), QTextCursor.MoveMode.KeepAnchor)
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    def insert_table(self) -> None:
        """Insert a clean 2-column GFM Markdown table on proper blank-line boundaries."""
        cursor = self.textCursor()
        block = cursor.block()
        line_text = block.text()
        parsed = parse_markdown_line(line_text)
        prefix = f"{parsed.indent}{parsed.quote_prefix}"
        rows = (
            f"{prefix}| Column 1 | Column 2 |\n"
            f"{prefix}| :--- | :--- |\n"
            f"{prefix}| Value 1 | Value 2 |\n"
        )
        lead = "\n" if line_text.strip() else ""
        if lead and block.previous().isValid() and block.previous().text().strip():
            lead = "\n\n"
        elif not lead and block.previous().isValid() and block.previous().text().strip():
            lead = "\n"
        cursor.beginEditBlock()
        if line_text.strip():
            cursor.setPosition(block.position() + len(line_text))
        cursor.insertText(f"{lead}{rows}")
        cursor.endEditBlock()
        self.setTextCursor(cursor)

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

    def format_markdown_text(self) -> bool:
        """Auto-format the full Markdown buffer as a single undoable edit step."""
        if not self._markdown_mode:
            return False
        original = self.toPlainText()
        formatted = format_markdown_document(original)
        if formatted == original:
            return False

        old_cursor = self.textCursor()
        old_line = old_cursor.blockNumber()
        old_col = old_cursor.positionInBlock()
        vscroll = self.verticalScrollBar().value()

        work = self.textCursor()
        work.beginEditBlock()
        work.select(QTextCursor.SelectionType.Document)
        work.insertText(formatted)
        fmt = QTextBlockFormat()
        fmt.setLineHeight(
            float(round(self._line_spacing * 100.0)),
            int(QTextBlockFormat.LineHeightTypes.ProportionalHeight.value),
        )
        work.select(QTextCursor.SelectionType.Document)
        work.mergeBlockFormat(fmt)
        work.endEditBlock()
        self._update_line_number_area_width()
        self._line_number_area.update()
        self.viewport().update()

        doc = self.document()
        target_blk = doc.findBlockByNumber(max(0, min(doc.blockCount() - 1, old_line)))
        if target_blk.isValid():
            restored = self.textCursor()
            restored.setPosition(
                target_blk.position() + min(old_col, max(0, target_blk.length() - 1))
            )
            self.setTextCursor(restored)
        self.verticalScrollBar().setValue(vscroll)
        return True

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
        self._rebuild_match_selections()
        self._refresh_extra_selections()

    def clear_search_highlights(self) -> None:
        """Remove search highlights cleanly."""
        self._search_matches = []
        self._active_match_idx = -1
        self._rebuild_match_selections()
        self._refresh_extra_selections()

    def line_number_area_width(self) -> int:
        """Compute left gutter width in pixels based on document line count."""
        if not self._show_line_numbers or self._compact_gutter_hidden:
            return 0
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 22 + self.fontMetrics().horizontalAdvance("9") * digits

    def paint_line_numbers(self, event: QPaintEvent) -> None:
        """Paint 1-based line numbers into the left gutter widget."""
        if not self._show_line_numbers or self._compact_gutter_hidden:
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
            delta = 10 if event.angleDelta().y() > 0 else -10
            if not self._delegate_zoom:
                self.set_zoom_percent(self._zoom_percent + delta)
            self.zoom_delta_requested.emit(delta)
            event.accept()
            return
        super().wheelEvent(event)

    def insertFromMimeData(self, source: QMimeData) -> None:
        """Intercept clipboard images in Markdown mode and delegate atomic asset save."""
        if (
            self._markdown_mode
            and source.hasImage()
            and not (source.hasText() and source.text().strip())
        ):
            raw = source.imageData()
            img = raw if isinstance(raw, QImage) else QImage(raw)
            if not img.isNull():
                self.image_paste_requested.emit(img)
                return
        super().insertFromMimeData(source)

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
            and mods in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier)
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
        blk_num = block.blockNumber()
        prev_block = block.previous()
        prev_in_fence = prev_block.isValid() and prev_block.userState() == 1
        cur_state = block.userState()
        if self._highlighter.is_enabled() and cur_state != -1 and prev_in_fence == (cur_state == 1):
            inside_code = cur_state == 1
        else:
            lines = self.toPlainText().splitlines()
            inside_code, _open_idx, _close_idx, _prefix = find_fenced_code_block(lines, blk_num)
        line_text = block.text()
        if not line_text:
            # After exiting an empty list item, advance exactly one block.
            cursor.insertBlock()
            self.setTextCursor(cursor)
            return True

        parsed_before = parse_markdown_line(line_text)
        prefix = QTextCursor(cursor)
        prefix.movePosition(QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor)
        prefix_slice = prefix.selectedText()

        handled, insert_txt, clear_line = compute_smart_newline(
            prefix_slice,
            inside_code_block=inside_code,
        )
        if not handled:
            return False

        cursor.beginEditBlock()
        if clear_line:
            # Remove the marker only, preserving any text after the caret.
            cursor.movePosition(
                QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor
            )
            cursor.removeSelectedText()
            cursor.endEditBlock()
            self.setTextCursor(cursor)
            if parsed_before.list_kind == "ordered":
                self._apply_ordered_list_renumbering()
            return True

        cursor.insertText(insert_txt)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        if not inside_code and parsed_before.list_kind == "ordered":
            self._apply_ordered_list_renumbering()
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

        block_text = cursor.block().text()
        pos_in_blk = cursor.positionInBlock()
        next_char = block_text[pos_in_blk : pos_in_blk + 1]
        prev_char = block_text[pos_in_blk - 1 : pos_in_blk] if pos_in_blk > 0 else ""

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

    def _transform_selected_lines(
        self,
        transform: Callable[[list[str]], list[str]],
        *,
        renumber_after: bool = False,
    ) -> None:
        cursor = self.textCursor()
        doc = self.document()
        start = min(cursor.selectionStart(), cursor.selectionEnd())
        end = max(cursor.selectionStart(), cursor.selectionEnd())
        work = self.textCursor()
        work.setPosition(start)
        start_blk = work.blockNumber()
        work.setPosition(end)
        if end > start and work.positionInBlock() == 0:
            end_blk = max(start_blk, work.blockNumber() - 1)
        else:
            end_blk = work.blockNumber()

        raw_lines = [doc.findBlockByNumber(i).text() for i in range(start_blk, end_blk + 1)]
        updated_lines = transform(raw_lines)

        first_blk = doc.findBlockByNumber(start_blk)
        last_blk = doc.findBlockByNumber(end_blk)
        work.beginEditBlock()
        work.setPosition(first_blk.position())
        work.setPosition(
            last_blk.position() + len(last_blk.text()),
            QTextCursor.MoveMode.KeepAnchor,
        )
        work.insertText("\n".join(updated_lines))
        work.endEditBlock()
        self.setTextCursor(work)
        if renumber_after:
            self._apply_ordered_list_renumbering()

    def _apply_ordered_list_renumbering(self, *, reset_at_line: int | None = None) -> None:
        """Renumber ordered lists cleanly while preserving the current cursor block/column."""
        doc = self.document()
        lines: list[str] = []
        blk = doc.firstBlock()
        while blk.isValid():
            lines.append(blk.text())
            blk = blk.next()
        updated = renumber_ordered_lists(lines, reset_at_line=reset_at_line)
        if updated == lines:
            return

        cur = self.textCursor()
        cur_blk_num = cur.blockNumber()
        cur_col = cur.positionInBlock()
        old_line = lines[cur_blk_num] if 0 <= cur_blk_num < len(lines) else ""
        new_line = updated[cur_blk_num] if 0 <= cur_blk_num < len(updated) else old_line
        col_delta = len(new_line) - len(old_line)

        work = self.textCursor()
        work.beginEditBlock()
        blk = doc.firstBlock()
        for old_txt, new_txt in zip(lines, updated, strict=True):
            next_blk = blk.next()
            if old_txt != new_txt and blk.isValid():
                line_cur = QTextCursor(blk)
                line_cur.setPosition(blk.position())
                line_cur.setPosition(
                    blk.position() + len(old_txt),
                    QTextCursor.MoveMode.KeepAnchor,
                )
                line_cur.insertText(new_txt)
            blk = next_blk
        work.endEditBlock()

        dest_blk = doc.findBlockByNumber(cur_blk_num)
        if dest_blk.isValid():
            moved = self.textCursor()
            next_col = max(0, min(len(dest_blk.text()), cur_col + col_delta))
            moved.setPosition(dest_blk.position() + next_col)
            self.setTextCursor(moved)

    def _handle_tab_indent(self, *, unindent: bool) -> None:
        cursor = self.textCursor()
        ordered_touched = False
        reset_line: int | None = None

        if not cursor.hasSelection() and not unindent:
            block = cursor.block()
            line_text = block.text()
            pos_in_block = cursor.positionInBlock()
            leading_len = len(line_text) - len(line_text.lstrip(" \t"))
            is_list_line = self._markdown_mode and bool(_LIST_OR_QUOTE_LINE_RE.match(line_text))
            parsed = parse_markdown_line(line_text)
            if pos_in_block <= leading_len or is_list_line:
                work = self.textCursor()
                work.beginEditBlock()
                work.setPosition(block.position())
                work.insertText("\t")
                work.endEditBlock()
                moved = self.textCursor()
                moved.setPosition(block.position() + pos_in_block + 1)
                self.setTextCursor(moved)
                if self._markdown_mode and parsed.list_kind == "ordered":
                    self._apply_ordered_list_renumbering(reset_at_line=block.blockNumber())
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
            parsed = parse_markdown_line(block.text())
            if parsed.list_kind == "ordered":
                ordered_touched = True
                if reset_line is None and not unindent:
                    reset_line = blk_num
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
        if self._markdown_mode and ordered_touched:
            self._apply_ordered_list_renumbering(reset_at_line=reset_line)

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

    def _rebuild_match_selections(self) -> None:
        self._match_cache_theme = self._theme_name
        if not self._search_matches:
            self._cached_match_selections = []
            return
        palette = get_palette(self._theme_name)
        match_bg = QColor(palette.warning)
        match_bg.setAlpha(75)
        active_bg = QColor(palette.accent)
        active_bg.setAlpha(150)

        doc = self.document()
        cached: list[QTextEdit.ExtraSelection] = []
        for idx, match in enumerate(self._search_matches):
            sel = QTextEdit.ExtraSelection()
            sel_cursor = QTextCursor(doc)
            sel_cursor.setPosition(match.start)
            sel_cursor.setPosition(match.end, QTextCursor.MoveMode.KeepAnchor)
            sel.cursor = sel_cursor
            sel.format.setBackground(active_bg if idx == self._active_match_idx else match_bg)
            cached.append(sel)
        self._cached_match_selections = cached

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

        if self._cached_match_selections:
            if self._match_cache_theme != self._theme_name:
                self._rebuild_match_selections()
            selections.extend(self._cached_match_selections)

        self.setExtraSelections(selections)
