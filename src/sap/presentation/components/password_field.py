"""Masked password input widget with theme-aware SVG eye-toggle visibility control."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence, QMouseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


class ManualCopyBlockFilter(QObject):
    """Event filter preventing manual text selection, context menus, and Ctrl+C copying."""

    def __init__(self, *, shortcuts_only: bool = False, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._shortcuts_only = shortcuts_only

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Swallow copy/cut/select-all shortcuts, context menus, and manual drag selection."""
        ev_type = event.type()
        if ev_type == QEvent.Type.ContextMenu:
            return True
        if ev_type == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            if (
                event.matches(QKeySequence.StandardKey.Copy)
                or event.matches(QKeySequence.StandardKey.Cut)
                or event.matches(QKeySequence.StandardKey.SelectAll)
            ):
                return True
            if bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier) and event.key() in {
                Qt.Key.Key_C,
                Qt.Key.Key_X,
                Qt.Key.Key_A,
                Qt.Key.Key_Insert,
            }:
                return True
        if (
            not self._shortcuts_only
            and ev_type
            in {
                QEvent.Type.MouseButtonPress,
                QEvent.Type.MouseButtonDblClick,
                QEvent.Type.MouseMove,
            }
            and isinstance(event, QMouseEvent)
            and (
                event.button() == Qt.MouseButton.LeftButton
                or bool(event.buttons() & Qt.MouseButton.LeftButton)
            )
        ):
            return True
        return super().eventFilter(watched, event)


def block_copy_shortcuts(widget: QWidget) -> None:
    """Block Ctrl+C / Cut / SelectAll / ContextMenu on ``widget`` while keeping mouse clicks."""
    widget.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    flt = ManualCopyBlockFilter(shortcuts_only=True, parent=widget)
    widget.installEventFilter(flt)
    widget.setProperty("_sap_copy_shortcut_filter", flt)


def block_manual_copy(widget: QWidget) -> None:
    """Block mouse selection, drag-drop, context menu, and copy shortcuts on ``widget``."""
    widget.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    if isinstance(widget, QLineEdit):
        widget.setDragEnabled(False)
    elif isinstance(widget, QLabel):
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)

    flt = ManualCopyBlockFilter(shortcuts_only=False, parent=widget)
    widget.installEventFilter(flt)
    if isinstance(widget, QPlainTextEdit):
        widget.viewport().setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        widget.viewport().installEventFilter(flt)
    widget.setProperty("_sap_manual_copy_filter", flt)


class PasswordField(QWidget):
    """Secret text field masked by default with a crisp eye-toggle icon button."""

    text_changed = Signal(str)
    return_pressed = Signal()

    def __init__(
        self,
        translator: Translator,
        *,
        read_only: bool = False,
        placeholder_key: str | None = None,
        theme_name: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("TransparentRow")
        self._translator = translator
        self._placeholder_key = placeholder_key
        self._theme_name = theme_name
        self._before_reveal_guard: Callable[[], bool] | None = None
        self._reveal_allowed = True

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.line_edit = QLineEdit(self)
        self.line_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.line_edit.setReadOnly(read_only)
        self.line_edit.textChanged.connect(self.text_changed.emit)
        self.line_edit.returnPressed.connect(self.return_pressed.emit)

        self.toggle_btn = QPushButton(self)
        self.toggle_btn.setObjectName("IconButton")
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setFixedWidth(38)
        self.toggle_btn.setIconSize(QSize(18, 18))
        self.toggle_btn.toggled.connect(self._on_toggle_visibility)

        layout.addWidget(self.line_edit, stretch=1)
        layout.addWidget(self.toggle_btn)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def set_theme(self, theme_name: str) -> None:
        """Update eye/eye-off icon color when theme toggles."""
        self._theme_name = theme_name
        self._update_toggle_appearance()

    def set_before_reveal_guard(self, guard: Callable[[], bool] | None) -> None:
        """Install an optional authorization check called before unmasking the secret."""
        self._before_reveal_guard = guard

    def set_reveal_allowed(self, allowed: bool) -> None:
        """Allow or permanently disallow toggling plaintext visibility for this field."""
        self._reveal_allowed = allowed
        if not allowed:
            self.set_masked(True)
            self.toggle_btn.setEnabled(False)
            self.toggle_btn.hide()
        else:
            self.toggle_btn.setEnabled(True)
            self.toggle_btn.show()

    def set_manual_copy_blocked(self, blocked: bool) -> None:
        """Block manual mouse selection, drag-drop, context menu, and Ctrl+C when enabled."""
        if blocked:
            block_manual_copy(self.line_edit)

    def set_masked(self, masked: bool) -> None:
        """Force the field back to masked or unmasked state without re-triggering guards."""
        self.toggle_btn.blockSignals(True)
        self.toggle_btn.setChecked(not masked)
        self.toggle_btn.blockSignals(False)
        self.line_edit.setEchoMode(
            QLineEdit.EchoMode.Password if masked else QLineEdit.EchoMode.Normal
        )
        self._update_toggle_appearance()

    def _on_toggle_visibility(self, visible: bool) -> None:
        if visible and not self._reveal_allowed:
            self.set_masked(True)
            return
        if visible and self._before_reveal_guard is not None and not self._before_reveal_guard():
            self.set_masked(True)
            return
        self.line_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self._update_toggle_appearance()

    def _update_toggle_appearance(self) -> None:
        is_shown = self.toggle_btn.isChecked()
        icon_name = "eye_off" if is_shown else "eye"
        tooltip_key = "app.hide_password" if is_shown else "app.show_password"
        label = self._translator.t(tooltip_key)
        self.toggle_btn.setIcon(themed_icon(icon_name, self._theme_name, size=18))
        self.toggle_btn.setToolTip(label)
        self.toggle_btn.setAccessibleName(label)

    def retranslate_ui(self) -> None:
        """Refresh tooltip, accessibility label, and placeholder after language changes."""
        self._update_toggle_appearance()
        if self._placeholder_key is not None:
            self.line_edit.setPlaceholderText(self._translator.t(self._placeholder_key))

    def text(self) -> str:
        """Return current field value."""
        return self.line_edit.text()

    def set_text(self, value: str) -> None:
        """Set field text and reset visibility back to masked."""
        self.toggle_btn.setChecked(False)
        self.line_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.line_edit.setText(value)

    def clear_secret(self) -> None:
        """Clear displayed secret and re-mask field immediately on lock."""
        self.toggle_btn.setChecked(False)
        self.line_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.line_edit.clear()
