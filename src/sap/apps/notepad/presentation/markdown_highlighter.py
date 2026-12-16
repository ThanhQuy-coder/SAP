"""Theme-aware Markdown syntax highlighter with non-overlapping nested spans."""

from __future__ import annotations

import re

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextDocument

from sap.presentation.themes import get_palette

_FENCE_RE = re.compile(r"^\s*(?:>\s*)*(?:```|~~~)")
_HEADING_RE = re.compile(r"^(\s*(?:>\s*)*)(#{1,6})\s+.*$")
_BOLD_RE = re.compile(r"(\*\*|__)(?=\S)(.+?[*_]*)(?<=\S)\1")
_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\*)(?=\S)(.+?)(?<=\S)\*(?!\*)")
_STRIKE_RE = re.compile(r"~~(?=\S)(.+?)(?<=\S)~~")
_INLINE_CODE_RE = re.compile(r"`+[^`\n]+`+")
_QUOTE_PREFIX_RE = re.compile(r"^\s*(?:>\s*)+")
_TASK_RE = re.compile(r"^(\s*(?:>\s*)*)((?:[-*+]|\d+[.)])\s+\[[ xX]\])(?:\s|$)")
_LIST_RE = re.compile(r"^(\s*(?:>\s*)*)((?:[-*+]|\d+[.)])\s+)")
_LINK_RE = re.compile(r"!?\[([^\]\n]+)\]\(([^\)\n]*)\)")
_RULE_RE = re.compile(r"^\s*(?:>\s*)*(?:---+|\*\*\*+|___+)\s*$")
_TABLE_PIPE_RE = re.compile(r"\|")


def _overlaps(start: int, end: int, ranges: list[tuple[int, int]]) -> bool:
    return any(start < r_end and end > r_start for r_start, r_end in ranges)


class MarkdownSyntaxHighlighter(QSyntaxHighlighter):
    """Syntax highlighter coloring Markdown blocks and nested inline spans cleanly."""

    def __init__(self, document: QTextDocument, *, theme_name: str = "dark") -> None:
        super().__init__(document)
        self._enabled = True
        self._theme_name = theme_name
        self._build_formats()

    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable Markdown highlighting (disabled for `.txt` files)."""
        if self._enabled != enabled:
            self._enabled = enabled
            self.rehighlight()

    def set_theme(self, theme_name: str) -> None:
        """Rebuild color formats from ThemePalette and rehighlight document."""
        self._theme_name = theme_name
        self._build_formats()
        self.rehighlight()

    def _build_formats(self) -> None:
        p = get_palette(self._theme_name)
        is_dark = p.name == "dark"

        self._heading_fmt = QTextCharFormat()
        self._heading_fmt.setForeground(QColor("#60a5fa" if is_dark else "#1d4ed8"))
        self._heading_fmt.setFontWeight(QFont.Weight.Bold)

        self._bold_fmt = QTextCharFormat()
        self._bold_fmt.setFontWeight(QFont.Weight.Bold)
        self._bold_fmt.setForeground(QColor(p.text_primary))

        self._italic_fmt = QTextCharFormat()
        self._italic_fmt.setFontItalic(True)
        self._italic_fmt.setForeground(QColor("#cbd5e1" if is_dark else "#334155"))

        self._strike_fmt = QTextCharFormat()
        self._strike_fmt.setFontStrikeOut(True)
        self._strike_fmt.setForeground(QColor(p.text_muted))

        self._code_fmt = QTextCharFormat()
        self._code_fmt.setForeground(QColor("#fbbf24" if is_dark else "#b45309"))
        self._code_fmt.setBackground(QColor(p.bg_elevated))

        self._fence_fmt = QTextCharFormat()
        self._fence_fmt.setForeground(QColor("#34d399" if is_dark else "#047857"))
        self._fence_fmt.setBackground(QColor(p.bg_elevated))

        self._quote_fmt = QTextCharFormat()
        self._quote_fmt.setForeground(QColor(p.text_muted))
        self._quote_fmt.setFontItalic(True)

        self._list_fmt = QTextCharFormat()
        self._list_fmt.setForeground(QColor(p.accent))
        self._list_fmt.setFontWeight(QFont.Weight.Bold)

        self._task_fmt = QTextCharFormat()
        self._task_fmt.setForeground(QColor(p.success))
        self._task_fmt.setFontWeight(QFont.Weight.Bold)

        self._link_fmt = QTextCharFormat()
        self._link_fmt.setForeground(QColor("#38bdf8" if is_dark else "#0284c7"))
        self._link_fmt.setFontUnderline(True)

        self._rule_fmt = QTextCharFormat()
        self._rule_fmt.setForeground(QColor(p.border))

    def is_enabled(self) -> bool:
        """Return True when Markdown syntax highlighting is currently active."""
        return self._enabled

    def highlightBlock(self, text: str) -> None:
        """Apply block-state fenced code tracking and non-overlapping inline spans."""
        if not self._enabled:
            self.setCurrentBlockState(0)
            return

        in_fence = self.previousBlockState() == 1
        if _FENCE_RE.match(text):
            self.setFormat(0, len(text), self._fence_fmt)
            self.setCurrentBlockState(0 if in_fence else 1)
            return

        if in_fence:
            self.setFormat(0, len(text), self._fence_fmt)
            self.setCurrentBlockState(1)
            return

        self.setCurrentBlockState(0)

        if _RULE_RE.match(text):
            self.setFormat(0, len(text), self._rule_fmt)
            return

        # Skip heavy inline regex passes on pathologically long unwrapped lines (> 8 KB)
        if len(text) > 8_192:
            return

        # Track ranges protected from inline style collisions (code & link URLs)
        protected: list[tuple[int, int]] = []

        quote_m = _QUOTE_PREFIX_RE.match(text)
        if quote_m:
            self.setFormat(0, len(text), self._quote_fmt)
            self.setFormat(quote_m.start(), quote_m.end() - quote_m.start(), self._list_fmt)

        heading_m = _HEADING_RE.match(text)
        if heading_m:
            self.setFormat(
                heading_m.start(2),
                len(text) - heading_m.start(2),
                self._heading_fmt,
            )

        task_m = _TASK_RE.match(text)
        if task_m:
            self.setFormat(task_m.start(2), task_m.end(2) - task_m.start(2), self._task_fmt)
            protected.append((task_m.start(2), task_m.end(2)))
        else:
            list_m = _LIST_RE.match(text)
            if list_m:
                self.setFormat(list_m.start(2), list_m.end(2) - list_m.start(2), self._list_fmt)
                protected.append((list_m.start(2), list_m.end(2)))

        # Inline code takes highest inline precedence
        for m in _INLINE_CODE_RE.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self._code_fmt)
            protected.append((m.start(), m.end()))

        # Links protect URL portion from italic/pipe interference
        for m in _LINK_RE.finditer(text):
            if _overlaps(m.start(), m.end(), protected):
                continue
            self.setFormat(m.start(), m.end() - m.start(), self._link_fmt)
            protected.append((m.start(), m.end()))

        for pipe_m in _TABLE_PIPE_RE.finditer(text):
            if not _overlaps(pipe_m.start(), pipe_m.end(), protected):
                self.setFormat(pipe_m.start(), 1, self._list_fmt)

        for m in _BOLD_RE.finditer(text):
            if not _overlaps(m.start(), m.end(), protected):
                self.setFormat(m.start(), m.end() - m.start(), self._bold_fmt)
        for m in _ITALIC_RE.finditer(text):
            if not _overlaps(m.start(), m.end(), protected):
                self.setFormat(m.start(), m.end() - m.start(), self._italic_fmt)
        for m in _STRIKE_RE.finditer(text):
            if not _overlaps(m.start(), m.end(), protected):
                self.setFormat(m.start(), m.end() - m.start(), self._strike_fmt)
