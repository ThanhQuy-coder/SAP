"""Responsive panel navigation that keeps each module's existing widgets alive."""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QResizeEvent, QShowEvent
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSplitter, QWidget

from sap.presentation.i18n import Translator


class WorkspaceSplitter(QSplitter):
    """Show one pane at a time on small windows, with a persistent list shortcut."""

    def __init__(self, parent: QWidget, translator: Translator, *, categories: bool) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setHandleWidth(8)
        self.controls = QWidget(parent)
        self.controls.setObjectName("TransparentRow")
        row = QHBoxLayout(self.controls)
        row.setContentsMargins(0, 0, 0, 0)
        self._translator = translator
        self._keys = ("categories", "list", "details") if categories else ("list", "details")
        self._active = self._keys.index("list")
        self.buttons: list[QPushButton] = []
        self._mode = ""
        self._show_details = True
        for index in range(len(self._keys)):
            button = QPushButton(self.controls)
            button.setObjectName("ToggleChipButton")
            button.setCheckable(True)
            button.clicked.connect(partial(self._select, index))
            row.addWidget(button)
            self.buttons.append(button)
        row.addStretch()
        self.controls.hide()
        translator.language_changed.connect(self._translate)
        self._translate()

    def _translate(self) -> None:
        self.controls.setAccessibleName(self._translator.t("platform.panels"))
        for button, key in zip(self.buttons, self._keys, strict=True):
            button.setText(self._translator.t(f"platform.{key}"))

    def _select(self, index: int) -> None:
        if self._mode == "medium":
            self._show_details = not self._show_details
        else:
            self._active = index
        self._apply_layout()

    def _apply_layout(self) -> None:
        narrow = self._mode == "narrow"
        self.controls.setVisible(self._mode != "wide")
        for index, button in enumerate(self.buttons):
            detail = index == len(self.buttons) - 1
            visible = self._mode == "wide" or not detail or self._show_details
            if narrow:
                visible = index == self._active
            button.setVisible(narrow or detail)
            button.setChecked(visible)
            pane = self.widget(index)
            if pane is not None:
                pane.setVisible(visible)

    def _adapt(self) -> None:
        width = self.window().width()
        mode = "wide" if width >= 1200 else "medium" if width >= 900 else "narrow"
        if mode != self._mode and self.count() == len(self._keys):
            self._mode = mode
            self._apply_layout()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._adapt()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._adapt()
