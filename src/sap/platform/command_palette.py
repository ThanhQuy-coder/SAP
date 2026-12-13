"""Global Command Palette dialog (Ctrl+Shift+P) for SAP Multi-App Shell."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sap.platform.app_module import CommandAction
from sap.presentation.i18n import Translator


class CommandPaletteDialog(QDialog):
    """Keyboard-first quick launcher filtering platform and module commands."""

    def __init__(
        self,
        translator: Translator,
        actions: Sequence[CommandAction],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._actions = list(actions)
        self._selected_action: CommandAction | None = None

        self.setMinimumWidth(480)
        self.resize(540, 380)
        self.setWindowTitle(translator.t("platform.command_palette_title"))

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(8)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText(translator.t("platform.command_palette_placeholder"))
        self.search_edit.installEventFilter(self)
        root.addWidget(self.search_edit)

        self.list_widget = QListWidget(self)
        root.addWidget(self.list_widget, stretch=1)

        self.empty_lbl = QLabel(translator.t("platform.command_palette_empty"), self)
        self.empty_lbl.setObjectName("MutedLabel")
        self.empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_lbl.hide()
        root.addWidget(self.empty_lbl)

        self.search_edit.textChanged.connect(self._populate_list)
        self.search_edit.returnPressed.connect(self._execute_current)
        self.list_widget.itemActivated.connect(lambda _: self._execute_current())

        self._populate_list("")
        self.search_edit.setFocus()

    @property
    def selected_action(self) -> CommandAction | None:
        """Return the action chosen by the user, if any."""
        return self._selected_action

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Allow Up/Down navigation inside the search box to move list selection."""
        if watched is self.search_edit and event.type() == QEvent.Type.KeyPress:
            key = getattr(event, "key", lambda: 0)()
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up) and self.list_widget.count() > 0:
                row = self.list_widget.currentRow()
                if key == Qt.Key.Key_Down:
                    next_row = min(self.list_widget.count() - 1, row + 1)
                else:
                    next_row = max(0, row - 1)
                self.list_widget.setCurrentRow(next_row)
                return True
        return super().eventFilter(watched, event)

    def _populate_list(self, query: str) -> None:
        needle = query.strip().casefold()
        self.list_widget.clear()
        for action in self._actions:
            haystack = f"{action.category} {action.title} {action.shortcut}".casefold()
            if needle and not all(token in haystack for token in needle.split()):
                continue
            prefix = f"[{action.category}] " if action.category else ""
            suffix = f"   ({action.shortcut})" if action.shortcut else ""
            item = QListWidgetItem(f"{prefix}{action.title}{suffix}", self.list_widget)
            item.setData(Qt.ItemDataRole.UserRole, action)
        has_items = self.list_widget.count() > 0
        self.list_widget.setVisible(has_items)
        self.empty_lbl.setVisible(not has_items)
        if has_items:
            self.list_widget.setCurrentRow(0)

    def _execute_current(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            return
        action = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(action, CommandAction):
            self._selected_action = action
            self.accept()
