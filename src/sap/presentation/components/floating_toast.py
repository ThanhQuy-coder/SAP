"""Non-blocking floating toast notification overlay for file export and workspace alerts."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from sap.presentation.components.explorer import reveal_in_explorer
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


class FloatingToast(QFrame):
    """Floating overlay banner announcing completed exports with Open Folder & auto-dismiss."""

    def __init__(
        self,
        translator: Translator,
        *,
        theme_name: str = "dark",
        open_folder_cb: Callable[[Path], object] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("FloatingToast")
        self._translator = translator
        self._theme_name = theme_name
        self._open_folder_cb = open_folder_cb or reveal_in_explorer
        self._target_path: Path | None = None
        self._message_key: str | None = None
        self._message_kwargs: dict[str, object] = {}

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 9, 10, 9)
        row.setSpacing(10)

        self.icon_label = QLabel(self)
        self.message_label = QLabel(self)
        self.message_label.setWordWrap(True)
        self.message_label.setMaximumWidth(360)

        self.open_folder_btn = QPushButton(self)
        self.open_folder_btn.setObjectName("NpGhostBtn")
        self.open_folder_btn.setIconSize(QSize(14, 14))
        self.open_folder_btn.clicked.connect(self._on_open_folder)

        self.close_btn = QPushButton(self)
        self.close_btn.setObjectName("NpGhostBtn")
        self.close_btn.setIconSize(QSize(12, 12))
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.clicked.connect(self.dismiss)

        row.addWidget(self.icon_label, alignment=Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.message_label, stretch=1)
        row.addWidget(self.open_folder_btn)
        row.addWidget(self.close_btn)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.dismiss)

        if parent is not None:
            parent.installEventFilter(self)

        self._translator.language_changed.connect(self.retranslate_ui)
        self._refresh_icons()
        self.retranslate_ui()
        self.hide()

    def set_theme(self, theme_name: str) -> None:
        """Update icons when Dark/Light theme switches."""
        self._theme_name = theme_name
        self._refresh_icons()

    def show_export_success(
        self,
        message_key: str,
        target_path: Path | None = None,
        *,
        duration_ms: int = 4500,
        **format_kwargs: object,
    ) -> None:
        """Display floating export confirmation and auto-dismiss after ``duration_ms``."""
        self._message_key = message_key
        self._message_kwargs = dict(format_kwargs)
        self._target_path = target_path
        self.open_folder_btn.setVisible(target_path is not None)
        self.retranslate_ui()
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()
        if duration_ms > 0:
            self._hide_timer.start(duration_ms)

    def dismiss(self) -> None:
        """Hide toast and stop dismiss timer cleanly."""
        self._hide_timer.stop()
        self.hide()

    def retranslate_ui(self) -> None:
        """Refresh localized toast text and button labels."""
        t = self._translator.t
        self.open_folder_btn.setText(t("app.open_folder"))
        self.close_btn.setToolTip(t("app.close"))
        if self._message_key:
            text = t(self._message_key, **self._message_kwargs)
            if self._target_path is not None:
                text = f"{text}\n{self._target_path.name}"
            self.message_label.setText(text)
        self.adjustSize()
        self._reposition()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Keep floating toast anchored in parent's bottom-right corner on resize."""
        if watched is self.parent() and event.type() == QEvent.Type.Resize and self.isVisible():
            self._reposition()
        return super().eventFilter(watched, event)

    def _on_open_folder(self) -> None:
        if self._target_path is not None:
            self._open_folder_cb(self._target_path)

    def _refresh_icons(self) -> None:
        self.icon_label.setPixmap(
            themed_icon("shield_check", self._theme_name, size=16).pixmap(16, 16)
        )
        self.open_folder_btn.setIcon(themed_icon("external_link", self._theme_name, size=14))
        self.close_btn.setIcon(themed_icon("x", self._theme_name, size=12))

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        hint = self.sizeHint()
        max_w = max(240, parent.width() - 32)
        w = min(max(hint.width(), 280), min(460, max_w))
        h = max(hint.height(), 46)
        x = max(16, parent.width() - w - 18)
        y = max(16, parent.height() - h - 38)
        self.setGeometry(x, y, w, h)
