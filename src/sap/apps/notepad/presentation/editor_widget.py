"""Enhanced QPlainTextEdit code/Markdown editor with line numbers, zoom, and highlights."""

from __future__ import annotations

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

from sap.apps.notepad.core import FindMatch
from sap.presentation.themes import get_palette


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
    """QPlainTextEdit enhanced with line numbers, active-line tint, search highlights, and zoom."""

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
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("CodeEditor")
        self._theme_name = theme_name
        self._base_font_family = font_family
        self._font_size = font_size
        self._tab_size = max(2, min(8, tab_size))
        self._show_line_numbers = show_line_numbers
        self._search_matches: list[FindMatch] = []
        self._active_match_idx: int = -1

        self._line_number_area = _LineNumberArea(self)

        self.apply_editor_preferences(
            font_family=font_family,
            font_size=font_size,
            tab_size=tab_size,
            word_wrap=word_wrap,
            show_line_numbers=show_line_numbers,
        )

        self.blockCountChanged.connect(lambda _cnt: self._update_line_number_area_width())
        self.updateRequest.connect(self._update_line_number_area)
        self.cursorPositionChanged.connect(self._on_cursor_moved)

        self._update_line_number_area_width()
        self._refresh_extra_selections()

    def set_theme(self, theme_name: str) -> None:
        """Update gutter, current line, and search highlight colors for Dark/Light theme."""
        self._theme_name = theme_name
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
    ) -> None:
        """Apply font, tab width, wrap mode, and gutter visibility."""
        self._base_font_family = font_family
        self._font_size = max(8, min(32, font_size))
        self._tab_size = max(2, min(8, tab_size))
        self._show_line_numbers = show_line_numbers

        font = QFont(self._base_font_family, self._font_size)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)
        space_px = max(4.0, float(self.fontMetrics().horizontalAdvance(" ")))
        self.setTabStopDistance(space_px * self._tab_size)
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
        space_px = max(4.0, float(self.fontMetrics().horizontalAdvance(" ")))
        self.setTabStopDistance(space_px * self._tab_size)
        self._update_line_number_area_width()
        self.zoom_changed.emit(clamped)

    def adjust_zoom(self, delta: int) -> None:
        """Zoom editor font size by ``delta`` points."""
        self.set_font_size(self._font_size + delta)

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
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def paint_line_numbers(self, event: QPaintEvent) -> None:
        """Paint 1-based line numbers into the left gutter widget."""
        if not self._show_line_numbers:
            return
        palette = get_palette(self._theme_name)
        painter = QPainter(self._line_number_area)
        painter.fillRect(event.rect(), QColor(palette.bg_secondary))

        current_block_num = self.textCursor().blockNumber()
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        width = self._line_number_area.width()
        line_h = self.fontMetrics().height()

        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                color = (
                    QColor(palette.text_primary)
                    if block_number == current_block_num
                    else QColor(palette.text_muted)
                )
                painter.setPen(color)
                painter.drawText(
                    0,
                    top,
                    width - 6,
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
        """Handle soft-tab / Shift+Tab multi-line indentation cleanly."""
        if event.key() == Qt.Key.Key_Tab and not (
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self._handle_tab_indent(unindent=False)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Backtab:
            self._handle_tab_indent(unindent=True)
            event.accept()
            return
        super().keyPressEvent(event)

    def _handle_tab_indent(self, *, unindent: bool) -> None:
        cursor = self.textCursor()
        indent = " " * self._tab_size
        if not cursor.hasSelection() and not unindent:
            cursor.insertText(indent)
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
                line_cursor.insertText(indent)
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
            line_color.setAlpha(150 if palette.name == "dark" else 190)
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
