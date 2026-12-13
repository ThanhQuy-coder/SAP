"""Masked password input widget with theme-aware SVG eye-toggle visibility control."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QWidget

from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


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
