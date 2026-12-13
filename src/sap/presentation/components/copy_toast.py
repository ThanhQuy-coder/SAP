"""Toast notification banner showing clipboard auto-clear countdown."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from sap.presentation.i18n import Translator


class CopyToast(QFrame):
    """Non-intrusive banner tracking clipboard auto-clear countdown."""

    def __init__(
        self,
        translator: Translator,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("CopyToast")
        self._translator = translator
        self._remaining_seconds = 0
        self._mode: str = "hidden"

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)

        self.label = QLabel(self)
        layout.addWidget(self.label)
        self.hide()

        self._translator.language_changed.connect(self.retranslate_ui)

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
