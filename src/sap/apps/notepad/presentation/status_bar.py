"""Status bar displaying cursor position, word/char/read-time stats, encoding, and EOL."""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QWidget

from sap.apps.notepad.core import DocumentStats, EncodingKind, LineEnding
from sap.apps.notepad.presentation.notepad_theme import repolish_widget
from sap.presentation.i18n import Translator


class NotepadStatusBar(QFrame):
    """Bottom status bar with interactive Encoding, Line Ending, and live save state."""

    encoding_selected = Signal(object)  # EncodingKind
    line_ending_toggled = Signal()
    auto_save_toggled = Signal()
    zoom_out_requested = Signal()
    zoom_reset_requested = Signal()
    zoom_in_requested = Signal()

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
        self._saving = False
        self._empty = False
        self._auto_save = True
        self._auto_save_interval_s = 4
        self._zoom_percent = 100
        self._responsive_tier = "normal"

        self.setMinimumWidth(0)
        self._layout = QHBoxLayout(self)
        row = self._layout
        row.setContentsMargins(10, 3, 10, 3)
        row.setSpacing(12)

        self.cursor_lbl = QLabel(self)
        self.cursor_lbl.setObjectName("MutedLabel")
        self.stats_lbl = QLabel(self)
        self.stats_lbl.setObjectName("MutedLabel")
        self.state_lbl = QLabel(self)
        self.state_lbl.setObjectName("NpSaveBadge")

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

        self.auto_save_btn = QPushButton(self)
        self.auto_save_btn.setObjectName("StatusChipButton")
        self.auto_save_btn.clicked.connect(self.auto_save_toggled.emit)

        self.zoom_out_btn = QPushButton("-", self)
        self.zoom_out_btn.setObjectName("StatusChipButton")
        self.zoom_out_btn.setFixedWidth(26)
        self.zoom_out_btn.clicked.connect(self.zoom_out_requested.emit)

        self.zoom_reset_btn = QPushButton("100%", self)
        self.zoom_reset_btn.setObjectName("StatusChipButton")
        self.zoom_reset_btn.clicked.connect(self.zoom_reset_requested.emit)

        self.zoom_in_btn = QPushButton("+", self)
        self.zoom_in_btn.setObjectName("StatusChipButton")
        self.zoom_in_btn.setFixedWidth(26)
        self.zoom_in_btn.clicked.connect(self.zoom_in_requested.emit)

        row.addWidget(self.cursor_lbl)
        row.addWidget(self.stats_lbl)
        row.addStretch()
        row.addWidget(self.zoom_out_btn)
        row.addWidget(self.zoom_reset_btn)
        row.addWidget(self.zoom_in_btn)
        row.addWidget(self.auto_save_btn)
        row.addWidget(self.state_lbl)
        row.addWidget(self.encoding_btn)
        row.addWidget(self.eol_btn)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def set_empty_state(self) -> None:
        """Display calm neutral metadata when no document tabs are open."""
        self._empty = True
        self._dirty = False
        self._saving = False
        self.retranslate_ui()

    def set_saving(self, saving: bool) -> None:
        """Reflect active auto-save / disk flush transition cleanly."""
        self._saving = saving
        self.retranslate_ui()

    def set_auto_save_state(self, enabled: bool, interval_seconds: int) -> None:
        """Update displayed Auto-Save toggle chip on the status bar."""
        self._auto_save = enabled
        self._auto_save_interval_s = max(3, min(5, interval_seconds))
        self.retranslate_ui()

    def set_zoom_percent(self, percent: int) -> None:
        """Update displayed zoom percentage and min/max button states."""
        clamped = max(50, min(250, int(percent)))
        self._zoom_percent = clamped
        self.zoom_reset_btn.setText(f"{clamped}%")
        self.zoom_out_btn.setEnabled(clamped > 50)
        self.zoom_in_btn.setEnabled(clamped < 250)

    def update_cursor(self, line: int, col: int) -> None:
        """Update only the cursor Ln/Col indicator without re-formatting document stats."""
        if self._empty and line <= 0 and col <= 0:
            return
        self._line = line
        self._col = col
        if not self._empty:
            self.cursor_lbl.setText(self._translator.t("notepad.status_cursor", line=line, col=col))

    def update_quick(
        self,
        *,
        line: int,
        col: int,
        dirty: bool,
        saving: bool = False,
    ) -> None:
        """Update cursor coordinates and dirty/saving pill without recomputing document stats."""
        self.update_cursor(line, col)
        if not self._empty and (dirty != self._dirty or saving != self._saving):
            self._dirty = dirty
            self._saving = saving
            self._refresh_save_state_pill()

    def _refresh_save_state_pill(self) -> None:
        t = self._translator.t
        if self._saving:
            self.state_lbl.setText(t("notepad.status_saving"))
            self.state_lbl.setProperty("saveState", "saving")
        elif self._dirty:
            self.state_lbl.setText(t("notepad.status_modified"))
            self.state_lbl.setProperty("saveState", "dirty")
        else:
            self.state_lbl.setText(t("notepad.status_saved"))
            self.state_lbl.setProperty("saveState", "saved")
        repolish_widget(self.state_lbl)

    def update_state(
        self,
        *,
        line: int,
        col: int,
        stats: DocumentStats,
        encoding: EncodingKind,
        line_ending: LineEnding,
        dirty: bool,
        saving: bool = False,
    ) -> None:
        """Update all displayed metrics and metadata badges."""
        self._empty = False
        self._line = line
        self._col = col
        self._stats = stats
        self._encoding = encoding
        self._eol = line_ending
        self._dirty = dirty
        self._saving = saving
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Render localized status text and state pill styles."""
        t = self._translator.t
        if self._empty:
            self.cursor_lbl.setText("")
            self.stats_lbl.setText("")
            self.state_lbl.setText(t("notepad.status_empty"))
            self.state_lbl.setProperty("saveState", "idle")
            repolish_widget(self.state_lbl)
            self.encoding_btn.setVisible(False)
            self.eol_btn.setVisible(False)
            self.auto_save_btn.setVisible(self._responsive_tier != "compact")
            self._retranslate_auto_save_btn()
            self._apply_responsive_visibility()
            return

        self.encoding_btn.setVisible(True)
        self.eol_btn.setVisible(True)
        self.auto_save_btn.setVisible(True)
        self._retranslate_auto_save_btn()
        self.cursor_lbl.setText(t("notepad.status_cursor", line=self._line, col=self._col))
        words_txt = t("notepad.status_words", words=self._stats.words)
        chars_txt = t("notepad.status_chars", chars=self._stats.chars)
        read_txt = t("notepad.status_read_time", minutes=self._stats.reading_minutes)
        self.stats_lbl.setText(f"{words_txt}  ·  {chars_txt}  ·  {read_txt}")

        self._refresh_save_state_pill()
        self.encoding_btn.setText(self._encoding.label)
        self.eol_btn.setText(self._eol.label)
        self._apply_responsive_visibility()

    def set_responsive_tier(self, tier: str) -> None:
        """Adapt status bar density for ``normal``, ``medium``, or ``compact`` widths."""
        if tier not in {"normal", "medium", "compact"}:
            return
        self._responsive_tier = tier
        if tier == "compact":
            self._layout.setContentsMargins(6, 2, 6, 2)
            self._layout.setSpacing(4)
        elif tier == "medium":
            self._layout.setContentsMargins(8, 3, 8, 3)
            self._layout.setSpacing(6)
        else:
            self._layout.setContentsMargins(10, 3, 10, 3)
            self._layout.setSpacing(12)
        self._apply_responsive_visibility()

    def _apply_responsive_visibility(self) -> None:
        is_normal = self._responsive_tier == "normal"
        is_compact = self._responsive_tier == "compact"
        self.stats_lbl.setVisible(is_normal and not self._empty)
        self.zoom_out_btn.setVisible(not is_compact)
        self.zoom_in_btn.setVisible(not is_compact)
        self.zoom_reset_btn.setVisible(True)
        self.auto_save_btn.setVisible(not is_compact)
        self.encoding_btn.setVisible(not is_compact and not self._empty)
        self.eol_btn.setVisible(not is_compact and not self._empty)

    def _retranslate_auto_save_btn(self) -> None:
        t = self._translator.t
        if self._auto_save:
            self.auto_save_btn.setText(
                t("notepad.auto_save_on_chip", seconds=self._auto_save_interval_s)
            )
        else:
            self.auto_save_btn.setText(t("notepad.auto_save_off_chip"))
        self.auto_save_btn.setToolTip(t("notepad.auto_save_toggle_tooltip"))
        self.zoom_out_btn.setToolTip(t("notepad.zoom_out_tooltip"))
        self.zoom_reset_btn.setToolTip(t("notepad.zoom_reset_tooltip"))
        self.zoom_in_btn.setToolTip(t("notepad.zoom_in_tooltip"))
