"""Inline non-modal Find & Replace bar supporting plain, whole-word, and regex search."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sap.apps.notepad.core import FindQuery
from sap.apps.notepad.presentation.notepad_theme import fade_in_widget
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


class FindReplaceBar(QFrame):
    """Compact Find / Replace toolbar docked above the Notepad editor."""

    query_changed = Signal(object)  # FindQuery
    find_next_requested = Signal()
    find_prev_requested = Signal()
    replace_one_requested = Signal(str)
    replace_all_requested = Signal(str)
    closed = Signal()

    def __init__(
        self,
        translator: Translator,
        *,
        theme_name: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("FindReplaceBar")
        self._translator = translator
        self._theme_name = theme_name

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 6, 8, 6)
        root.setSpacing(6)

        # Row 1: Find
        find_row = QHBoxLayout()
        find_row.setSpacing(6)
        self.find_edit = QLineEdit(self)
        self.find_edit.setObjectName("NpSearchInput")
        self.find_edit.setMinimumWidth(0)
        self.match_case_btn = QPushButton("Aa", self)
        self.whole_word_btn = QPushButton("W", self)
        self.regex_btn = QPushButton(".*", self)
        for btn in (self.match_case_btn, self.whole_word_btn, self.regex_btn):
            btn.setObjectName("FilterChipBtn")
            btn.setCheckable(True)
            btn.setFixedWidth(34)

        self.count_lbl = QLabel(self)
        self.count_lbl.setObjectName("MutedLabel")
        self.count_lbl.setMinimumWidth(40)
        self.count_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.prev_btn = QPushButton(self)
        self.prev_btn.setObjectName("NpGhostBtn")
        self.prev_btn.setIconSize(QSize(14, 14))
        self.next_btn = QPushButton(self)
        self.next_btn.setObjectName("NpGhostBtn")
        self.next_btn.setIconSize(QSize(14, 14))
        self.close_btn = QPushButton(self)
        self.close_btn.setObjectName("NpGhostBtn")
        self.close_btn.setIconSize(QSize(14, 14))

        find_row.addWidget(self.find_edit, stretch=1)
        find_row.addWidget(self.match_case_btn)
        find_row.addWidget(self.whole_word_btn)
        find_row.addWidget(self.regex_btn)
        find_row.addWidget(self.count_lbl)
        find_row.addWidget(self.prev_btn)
        find_row.addWidget(self.next_btn)
        find_row.addWidget(self.close_btn)
        root.addLayout(find_row)

        # Row 2: Replace
        self.replace_row_host = QWidget(self)
        self.replace_row_host.setObjectName("TransparentRow")
        rep_row = QHBoxLayout(self.replace_row_host)
        rep_row.setContentsMargins(0, 0, 0, 0)
        rep_row.setSpacing(6)
        self.replace_edit = QLineEdit(self.replace_row_host)
        self.replace_edit.setObjectName("NpSearchInput")
        self.replace_edit.setMinimumWidth(0)
        self.replace_one_btn = QPushButton(self.replace_row_host)
        self.replace_one_btn.setObjectName("NpGhostBtn")
        self.replace_all_btn = QPushButton(self.replace_row_host)
        self.replace_all_btn.setObjectName("NpGhostBtn")
        rep_row.addWidget(self.replace_edit, stretch=1)
        rep_row.addWidget(self.replace_one_btn)
        rep_row.addWidget(self.replace_all_btn)
        root.addWidget(self.replace_row_host)

        self.find_edit.textChanged.connect(lambda _t: self._emit_query())
        self.match_case_btn.toggled.connect(lambda _c: self._emit_query())
        self.whole_word_btn.toggled.connect(lambda _c: self._emit_query())
        self.regex_btn.toggled.connect(lambda _c: self._emit_query())
        self.find_edit.returnPressed.connect(self._on_find_return)
        self.replace_edit.returnPressed.connect(
            lambda: self.replace_one_requested.emit(self.replace_edit.text())
        )
        self.prev_btn.clicked.connect(self.find_prev_requested.emit)
        self.next_btn.clicked.connect(self.find_next_requested.emit)
        self.replace_one_btn.clicked.connect(
            lambda: self.replace_one_requested.emit(self.replace_edit.text())
        )
        self.replace_all_btn.clicked.connect(
            lambda: self.replace_all_requested.emit(self.replace_edit.text())
        )
        self.close_btn.clicked.connect(self.close_bar)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        self._apply_icons()
        self.hide()

    def set_theme(self, theme_name: str) -> None:
        """Refresh button icons on Dark/Light toggle."""
        self._theme_name = theme_name
        self._apply_icons()

    def open_find(self, initial_text: str = "", *, show_replace: bool = False) -> None:
        """Show the bar in Find or Find & Replace mode and focus the search box."""
        was_hidden = not self.isVisible()
        self.replace_row_host.setVisible(show_replace)
        if initial_text and "\n" not in initial_text:
            self.find_edit.setText(initial_text)
        self.show()
        if was_hidden:
            fade_in_widget(self, duration_ms=140)
        self.find_edit.setFocus()
        self.find_edit.selectAll()
        self._emit_query()

    def close_bar(self) -> None:
        """Hide the Find/Replace bar cleanly."""
        self.hide()
        self.closed.emit()

    def current_query(self) -> FindQuery:
        """Return current FindQuery configuration."""
        return FindQuery(
            pattern=self.find_edit.text(),
            case_sensitive=self.match_case_btn.isChecked(),
            whole_word=self.whole_word_btn.isChecked(),
            use_regex=self.regex_btn.isChecked(),
        )

    def set_match_status(self, current_index: int, total: int, *, error: bool = False) -> None:
        """Update match counter or display regex error indicator."""
        t = self._translator.t
        if error:
            self.count_lbl.setText(t("notepad.regex_error"))
            self.count_lbl.setStyleSheet("color: #ef4444; font-weight: 600;")
            return
        self.count_lbl.setStyleSheet("")
        if not self.find_edit.text():
            self.count_lbl.setText("")
        elif total == 0:
            self.count_lbl.setText(t("notepad.no_matches"))
        else:
            self.count_lbl.setText(f"{current_index + 1} / {total}")

    def retranslate_ui(self) -> None:
        """Update localized placeholders and tooltips."""
        t = self._translator.t
        self.find_edit.setPlaceholderText(t("notepad.find_placeholder"))
        self.replace_edit.setPlaceholderText(t("notepad.replace_placeholder"))
        self.match_case_btn.setToolTip(t("notepad.match_case"))
        self.whole_word_btn.setToolTip(t("notepad.whole_word"))
        self.regex_btn.setToolTip(t("notepad.use_regex"))
        self.prev_btn.setToolTip(t("notepad.prev_match"))
        self.next_btn.setToolTip(t("notepad.next_match"))
        self.replace_one_btn.setText(t("notepad.replace_one"))
        self.replace_all_btn.setText(t("notepad.replace_all"))
        self.close_btn.setToolTip(t("app.close"))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Close the Find/Replace bar cleanly when Escape is pressed."""
        if event.key() == Qt.Key.Key_Escape:
            self.close_bar()
            event.accept()
            return
        super().keyPressEvent(event)

    def _apply_icons(self) -> None:
        theme = self._theme_name
        self.prev_btn.setIcon(themed_icon("chevron_up", theme, size=14))
        self.next_btn.setIcon(themed_icon("chevron_down", theme, size=14))
        self.close_btn.setIcon(themed_icon("x", theme, size=14))

    def _on_find_return(self) -> None:
        from PySide6.QtWidgets import QApplication

        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.find_prev_requested.emit()
        else:
            self.find_next_requested.emit()

    def _emit_query(self) -> None:
        self.query_changed.emit(self.current_query())
