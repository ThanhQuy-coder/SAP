"""Masked password input widget with eye-toggle visibility control."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QWidget

from sap.presentation.i18n import Translator


class PasswordField(QWidget):
    """Secret text field masked by default with an eye-toggle button."""

    text_changed = Signal(str)
    return_pressed = Signal()

    def __init__(
        self,
        translator: Translator,
        *,
        read_only: bool = False,
        placeholder_key: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("TransparentRow")
        self._translator = translator
        self._placeholder_key = placeholder_key

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.line_edit = QLineEdit(self)
        self.line_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.line_edit.setReadOnly(read_only)
        self.line_edit.textChanged.connect(self.text_changed.emit)
        self.line_edit.returnPressed.connect(self.return_pressed.emit)

        self.toggle_btn = QPushButton(self)
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setMinimumWidth(116)
        self.toggle_btn.toggled.connect(self._on_toggle_visibility)

        layout.addWidget(self.line_edit, stretch=1)
        layout.addWidget(self.toggle_btn)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def _on_toggle_visibility(self, visible: bool) -> None:
        self.line_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self._update_toggle_label()

    def _update_toggle_label(self) -> None:
        key = "app.hide_password" if self.toggle_btn.isChecked() else "app.show_password"
        self.toggle_btn.setText(self._translator.t(key))

    def retranslate_ui(self) -> None:
        """Refresh button text and optional placeholder after language changes."""
        self._update_toggle_label()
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
