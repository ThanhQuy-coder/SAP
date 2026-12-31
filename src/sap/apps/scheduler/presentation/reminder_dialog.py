"""Reminder popup dialog triggered when a scheduled task reaches its due time."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sap.apps.scheduler.core import ScheduledTask, parse_iso_datetime
from sap.apps.scheduler.infrastructure import read_markdown_preview_snippet
from sap.presentation.components import FlowLayout
from sap.presentation.i18n import Translator
from sap.presentation.themes import get_palette, themed_icon


class ReminderPopupDialog(QDialog):
    """Non-blocking alert card showing task details, linked Markdown preview, and Snooze."""

    open_note_requested = Signal(str, object)  # task_id, Path
    complete_requested = Signal(str)  # task_id
    snooze_requested = Signal(str, int)  # task_id, minutes

    def __init__(
        self,
        translator: Translator,
        task: ScheduledTask,
        *,
        theme_name: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._task = task
        self._theme_name = theme_name

        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMinimumSize(460, 320)
        self.resize(520, 420)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(10)
        self.icon_lbl = QLabel(self)
        self.icon_lbl.setPixmap(themed_icon("bell", theme_name, size=24).pixmap(24, 24))
        self.title_lbl = QLabel(task.title, self)
        self.title_lbl.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.title_lbl.setWordWrap(True)
        header.addWidget(self.icon_lbl, alignment=Qt.AlignmentFlag.AlignTop)
        header.addWidget(self.title_lbl, stretch=1)
        root.addLayout(header)

        due_dt = parse_iso_datetime(task.due_at)
        self.meta_lbl = QLabel(self)
        self.meta_lbl.setObjectName("MutedLabel")
        self.meta_lbl.setWordWrap(True)
        self._due_text = due_dt.strftime("%Y-%m-%d %H:%M")
        root.addWidget(self.meta_lbl)
        self.storage_notice = QLabel(self)
        self.storage_notice.setWordWrap(True)
        self.storage_notice.hide()
        root.addWidget(self.storage_notice)

        if task.notes:
            notes_card = QFrame(self)
            notes_card.setObjectName("Card")
            nc_layout = QVBoxLayout(notes_card)
            nc_layout.setContentsMargins(10, 8, 10, 8)
            notes_lbl = QLabel(task.notes, notes_card)
            notes_lbl.setWordWrap(True)
            nc_layout.addWidget(notes_lbl)
            root.addWidget(notes_card)

        self.md_preview_lbl = QLabel(self)
        self.md_preview_lbl.setObjectName("MutedLabel")
        self.md_preview = QPlainTextEdit(self)
        self.md_preview.setObjectName("CodeEditor")
        self.md_preview.setReadOnly(True)
        self.md_preview.setMaximumHeight(130)

        md_path = Path(task.linked_md_path) if task.linked_md_path else None
        snippet = read_markdown_preview_snippet(md_path) if md_path is not None else None
        if md_path is not None and snippet:
            self.md_preview.setPlainText(snippet)
            root.addWidget(self.md_preview_lbl)
            root.addWidget(self.md_preview, stretch=1)
        else:
            self.md_preview_lbl.hide()
            self.md_preview.hide()

        actions_host = QWidget(self)
        actions_host.setObjectName("TransparentRow")
        flow = FlowLayout(actions_host, margin=0, h_spacing=8, v_spacing=8)

        self.open_md_btn = QPushButton(actions_host)
        self.open_md_btn.setObjectName("PrimaryButton")
        self.open_md_btn.setIcon(themed_icon("file_text", theme_name, on_accent=True, size=15))
        self.open_md_btn.setIconSize(QSize(15, 15))
        self.open_md_btn.setMinimumHeight(34)
        self.open_md_btn.setVisible(bool(task.linked_md_path))

        self.done_btn = QPushButton(actions_host)
        self.done_btn.setIcon(themed_icon("check", theme_name, size=15))
        self.done_btn.setIconSize(QSize(15, 15))
        self.done_btn.setMinimumHeight(34)

        self.snooze_5_btn = QPushButton(actions_host)
        self.snooze_15_btn = QPushButton(actions_host)
        self.snooze_30_btn = QPushButton(actions_host)
        self.dismiss_btn = QPushButton(actions_host)

        for btn in (
            self.open_md_btn,
            self.done_btn,
            self.snooze_5_btn,
            self.snooze_15_btn,
            self.snooze_30_btn,
            self.dismiss_btn,
        ):
            btn.setMinimumHeight(34)
            flow.addWidget(btn)
        root.addWidget(actions_host)

        p = get_palette(theme_name)
        self.meta_lbl.setStyleSheet(f"color: {p.accent}; font-weight: 600;")

        self.open_md_btn.clicked.connect(self._on_open_md)
        self.done_btn.clicked.connect(self._on_done)
        self.snooze_5_btn.clicked.connect(lambda: self._on_snooze(5))
        self.snooze_15_btn.clicked.connect(lambda: self._on_snooze(15))
        self.snooze_30_btn.clicked.connect(lambda: self._on_snooze(30))
        self.dismiss_btn.clicked.connect(self.close)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Refresh localized reminder labels."""
        t = self._translator.t
        self.setWindowTitle(t("scheduler.reminder_title"))
        prio = t(f"scheduler.priority_{self._task.priority.value}")
        self.meta_lbl.setText(
            f"{self._due_text} · {prio}"
            + (f" · {Path(self._task.linked_md_path).name}" if self._task.linked_md_path else "")
        )
        self.md_preview_lbl.setText(t("scheduler.linked_md_preview"))
        self.open_md_btn.setText(t("scheduler.open_md_btn"))
        self.done_btn.setText(t("scheduler.mark_done_btn"))
        self.snooze_5_btn.setText(t("scheduler.snooze_mins", minutes=5))
        self.snooze_15_btn.setText(t("scheduler.snooze_mins", minutes=15))
        self.snooze_30_btn.setText(t("scheduler.snooze_mins", minutes=30))
        self.dismiss_btn.setText(t("app.close"))

    def _on_open_md(self) -> None:
        if self._task.linked_md_path:
            self.open_note_requested.emit(self._task.task_id, Path(self._task.linked_md_path))
        self.close()

    def _on_done(self) -> None:
        self.complete_requested.emit(self._task.task_id)

    def _on_snooze(self, minutes: int) -> None:
        self.snooze_requested.emit(self._task.task_id, minutes)
