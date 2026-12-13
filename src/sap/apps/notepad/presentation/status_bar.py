"""Status bar displaying cursor position, word/char/read-time stats, encoding, and EOL."""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QWidget

from sap.apps.notepad.core import DocumentStats, EncodingKind, LineEnding
from sap.presentation.i18n import Translator


class NotepadStatusBar(QFrame):
    """Bottom status bar with interactive Encoding and Line Ending selectors."""

    encoding_selected = Signal(object)  # EncodingKind
    line_ending_toggled = Signal()

    def __init__(
        self,
        translator: Translator,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("NotepadStatusBar")
        self._translator = translator
        self._line = 1
        self._col = 1
        self._stats = DocumentStats(lines=1, words=0, chars=0, reading_minutes=0)
        self._encoding = EncodingKind.UTF8
        self._eol = LineEnding.CRLF
        self._dirty = False

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 2, 8, 2)
        row.setSpacing(12)

        self.cursor_lbl = QLabel(self)
        self.stats_lbl = QLabel(self)
        self.state_lbl = QLabel(self)
        self.state_lbl.setObjectName("MutedLabel")

        self.encoding_btn = QPushButton(self)
        self.encoding_btn.setObjectName("StatusChipButton")
        self._encoding_menu = QMenu(self.encoding_btn)
        for enc in (
            EncodingKind.UTF8,
            EncodingKind.UTF8_BOM,
            EncodingKind.UTF16_LE,
            EncodingKind.UTF16_BE,
            EncodingKind.CP1252,
        ):
            action = self._encoding_menu.addAction(enc.label)
            action.triggered.connect(partial(self.encoding_selected.emit, enc))
        self.encoding_btn.setMenu(self._encoding_menu)

        self.eol_btn = QPushButton(self)
        self.eol_btn.setObjectName("StatusChipButton")
        self.eol_btn.clicked.connect(self.line_ending_toggled.emit)

        row.addWidget(self.cursor_lbl)
        row.addWidget(self.stats_lbl)
        row.addStretch()
        row.addWidget(self.state_lbl)
        row.addWidget(self.encoding_btn)
        row.addWidget(self.eol_btn)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def update_state(
        self,
        *,
        line: int,
        col: int,
        stats: DocumentStats,
        encoding: EncodingKind,
        line_ending: LineEnding,
        dirty: bool,
    ) -> None:
        """Update all displayed metrics and metadata badges."""
        self._line = line
        self._col = col
        self._stats = stats
        self._encoding = encoding
        self._eol = line_ending
        self._dirty = dirty
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Render localized status text."""
        t = self._translator.t
        self.cursor_lbl.setText(t("notepad.status_cursor", line=self._line, col=self._col))
        words_txt = t("notepad.status_words", words=self._stats.words)
        chars_txt = t("notepad.status_chars", chars=self._stats.chars)
        read_txt = t("notepad.status_read_time", minutes=self._stats.reading_minutes)
        self.stats_lbl.setText(f"{words_txt}  •  {chars_txt}  •  {read_txt}")
        self.state_lbl.setText(
            t("notepad.status_modified") if self._dirty else t("notepad.status_saved")
        )
        self.encoding_btn.setText(self._encoding.label)
        self.eol_btn.setText(self._eol.label)
