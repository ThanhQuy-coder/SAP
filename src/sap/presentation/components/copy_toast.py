"""Toast notification banner showing clipboard auto-clear countdown."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


class CopyToast(QFrame):
    """Non-intrusive banner tracking clipboard auto-clear countdown."""

    def __init__(
        self,
        translator: Translator,
        theme_name: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("CopyToast")
        self._translator = translator
        self._theme_name = theme_name
        self._remaining_seconds = 0
        self._mode: str = "hidden"

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(8)

        self.icon_label = QLabel(self)
        self.label = QLabel(self)
        self.label.setWordWrap(True)
        layout.addWidget(self.icon_label)
        layout.addWidget(self.label, stretch=1)
        self._refresh_icon()
        self.hide()

        self._translator.language_changed.connect(self.retranslate_ui)

    def set_theme(self, theme_name: str) -> None:
        """Update toast icon tint on theme changes."""
        self._theme_name = theme_name
        self._refresh_icon()

    def _refresh_icon(self) -> None:
        self.icon_label.setPixmap(
            themed_icon("shield_check", self._theme_name, size=16).pixmap(16, 16)
        )

    def show_countdown(self, seconds: int) -> None:
        """Display countdown message for ``seconds`` remaining."""
        self._mode = "countdown"
        self._remaining_seconds = max(0, seconds)
        self.retranslate_ui()
        self.show()

    def show_cleared(self) -> None:
        """Display clipboard auto-cleared confirmation."""
        self._mode = "cleared"
        self.retranslate_ui()
        self.show()

    def reset(self) -> None:
        """Hide toast cleanly on lock."""
        self._mode = "hidden"
        self._remaining_seconds = 0
        self.label.clear()
        self.hide()

    def retranslate_ui(self) -> None:
        """Update displayed banner text when language changes."""
        if self._mode == "countdown":
            self.label.setText(
                self._translator.t("vault.toast_copied", seconds=self._remaining_seconds)
            )
        elif self._mode == "cleared":
            self.label.setText(self._translator.t("vault.toast_cleared"))
