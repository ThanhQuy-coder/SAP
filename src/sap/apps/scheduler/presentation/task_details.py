"""Scheduler task details, linked note preview and adaptive notes layout."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from sap.apps.scheduler.core import (
    ScheduledTask,
    classify_task,
    parse_iso_datetime,
)
from sap.apps.scheduler.infrastructure import read_markdown_preview_snippet
from sap.presentation.components import FlowLayout
from sap.presentation.i18n import Translator
from sap.presentation.themes import get_palette, themed_icon


def format_created_date(task: ScheduledTask) -> str:
    raw = task.created_at or task.updated_at
    if not raw:
        return ""
    try:
        return parse_iso_datetime(raw).strftime("%Y-%m-%d")
    except ValueError:
        return ""


class TaskDetails(QFrame):
    def __init__(self, translator: Translator, parent: QWidget) -> None:
        super().__init__(parent)
        self._translator = translator
        self.setObjectName("Card")
        self.setMinimumWidth(0)
        detail_outer = QVBoxLayout(self)
        detail_outer.setContentsMargins(0, 0, 0, 0)

        detail_scroll = QScrollArea(self)
        detail_scroll.setWidgetResizable(True)
        detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        detail_content = QWidget(detail_scroll)
        detail_layout = QVBoxLayout(detail_content)
        detail_layout.setContentsMargins(16, 14, 16, 14)
        detail_layout.setSpacing(10)
        self._detail_layout = detail_layout

        self.detail_empty_lbl = QLabel(detail_content)
        self.detail_empty_lbl.setObjectName("MutedLabel")
        self.detail_empty_lbl.setWordWrap(True)
        self.detail_empty_lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

        self.detail_title_lbl = QLabel(detail_content)
        self.detail_title_lbl.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.detail_title_lbl.setWordWrap(True)

        self.detail_meta_lbl = QLabel(detail_content)
        self.detail_meta_lbl.setObjectName("MutedLabel")
        self.detail_meta_lbl.setWordWrap(True)

        self.detail_notes_lbl = QLabel(detail_content)
        self.detail_notes_lbl.setObjectName("DetailFieldLabel")
        self.detail_notes_val = QPlainTextEdit(detail_content)
        self.detail_notes_val.setReadOnly(True)

        self.detail_md_lbl = QLabel(detail_content)
        self.detail_md_lbl.setObjectName("DetailFieldLabel")
        self.detail_md_path_lbl = QLabel(detail_content)
        self.detail_md_path_lbl.setObjectName("MutedLabel")
        self.detail_md_path_lbl.setWordWrap(True)
        self.detail_md_preview = QPlainTextEdit(detail_content)
        self.detail_md_preview.setObjectName("CodeEditor")
        self.detail_md_preview.setReadOnly(True)
        self.detail_md_preview.setMinimumHeight(60)

        actions_host = QWidget(detail_content)
        actions_host.setObjectName("TransparentRow")
        actions_flow = FlowLayout(actions_host, margin=0, h_spacing=8, v_spacing=8)
        self.open_md_btn = QPushButton(actions_host)
        self.open_md_btn.setObjectName("PrimaryButton")
        self.complete_btn = QPushButton(actions_host)
        self.snooze_btn = QPushButton(actions_host)
        self.edit_btn = QPushButton(actions_host)
        self.delete_btn = QPushButton(actions_host)
        self.delete_btn.setObjectName("DangerButton")
        for btn in (
            self.open_md_btn,
            self.complete_btn,
            self.snooze_btn,
            self.edit_btn,
            self.delete_btn,
        ):
            btn.setIconSize(QSize(15, 15))
            btn.setMinimumHeight(34)
            actions_flow.addWidget(btn)
        self.detail_actions_host = actions_host

        detail_layout.addWidget(self.detail_empty_lbl)
        detail_layout.addWidget(self.detail_title_lbl)
        detail_layout.addWidget(self.detail_meta_lbl)
        detail_layout.addWidget(self.detail_notes_lbl)
        detail_layout.addWidget(self.detail_notes_val)
        detail_layout.addWidget(self.detail_md_lbl)
        detail_layout.addWidget(self.detail_md_path_lbl)
        detail_layout.addWidget(self.detail_md_preview, stretch=1)
        detail_layout.addWidget(self.detail_actions_host)

        detail_scroll.setWidget(detail_content)
        detail_outer.addWidget(detail_scroll)

    def apply_icons(self, theme: str) -> None:
        self.open_md_btn.setIcon(themed_icon("file_text", theme, on_accent=True, size=15))
        self.complete_btn.setIcon(themed_icon("check", theme, size=15))
        self.snooze_btn.setIcon(themed_icon("history", theme, size=15))
        self.edit_btn.setIcon(themed_icon("edit", theme, size=15))
        self.delete_btn.setIcon(themed_icon("trash", theme, on_accent=True, size=15))

    def retranslate_ui(self) -> None:
        t = self._translator.t
        self.detail_empty_lbl.setText(t("scheduler.detail_empty"))
        self.detail_notes_lbl.setText(t("scheduler.field_notes"))
        self.detail_md_lbl.setText(t("scheduler.linked_md_preview"))
        self.open_md_btn.setText(t("scheduler.open_md_btn"))
        self.snooze_btn.setText(t("scheduler.snooze_15_btn"))
        self.edit_btn.setText(t("vault.edit_btn"))
        self.delete_btn.setText(t("scheduler.delete_btn"))

    def set_detail_visible(self, visible: bool) -> None:
        self.detail_empty_lbl.setVisible(not visible)
        for widget in (
            self.detail_title_lbl,
            self.detail_meta_lbl,
            self.detail_notes_lbl,
            self.detail_notes_val,
            self.detail_md_lbl,
            self.detail_md_path_lbl,
            self.detail_md_preview,
            self.detail_actions_host,
        ):
            widget.setVisible(visible)

    def populate(self, task: ScheduledTask, theme: str) -> None:
        t = self._translator.t
        self.set_detail_visible(True)
        now = datetime.now().astimezone()
        cls_bucket = classify_task(task, now=now)
        p = get_palette(theme)

        self.detail_title_lbl.setText(task.title)
        prio = t(f"scheduler.priority_{task.priority.value}")
        status_txt = t(f"scheduler.filter_{cls_bucket}")
        meta = f"{status_txt} · {prio}"
        trigger = task.effective_trigger_dt()
        if trigger:
            due_str = parse_iso_datetime(task.due_at).strftime("%Y-%m-%d %H:%M")
            rec = t(f"scheduler.recurrence_{task.recurrence.value}")
            meta = f"{status_txt} · {due_str} · {prio} · {rec}"
            trig_str = trigger.strftime("%Y-%m-%d %H:%M")
            if task.snoozed_until and trig_str != due_str:
                meta += f" ({t('scheduler.snoozed_to', time=trig_str)})"
        else:
            created_date = format_created_date(task)
            if created_date:
                meta = f"{status_txt} · {t('scheduler.created_on', date=created_date)} · {prio}"
        self.detail_meta_lbl.setText(meta)
        if cls_bucket == "overdue":
            self.detail_meta_lbl.setStyleSheet(f"color: {p.danger}; font-weight: 700;")
        else:
            self.detail_meta_lbl.setStyleSheet("")

        self.detail_notes_val.setPlainText(task.notes or t("scheduler.no_notes"))
        has_md = bool(task.linked_md_path)
        self.open_md_btn.setVisible(has_md)
        self.detail_md_lbl.setVisible(has_md)
        self.detail_md_path_lbl.setVisible(has_md)
        self.detail_md_preview.setVisible(has_md)

        if has_md:
            self.detail_notes_val.setMinimumHeight(80)
            self.detail_notes_val.setMaximumHeight(120)
            self.detail_notes_val.setSizePolicy(
                QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Fixed,
            )
            self._detail_layout.setStretchFactor(self.detail_notes_val, 0)
            self._detail_layout.setStretchFactor(self.detail_md_preview, 1)
            md_path = Path(task.linked_md_path)
            self.detail_md_path_lbl.setText(str(md_path))
            snippet = read_markdown_preview_snippet(md_path)
            self.detail_md_preview.setPlainText(
                snippet if snippet is not None else t("scheduler.linked_md_missing")
            )
        else:
            self.detail_notes_val.setMinimumHeight(240)
            self.detail_notes_val.setMaximumHeight(16_777_215)
            self.detail_notes_val.setSizePolicy(
                QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Expanding,
            )
            self._detail_layout.setStretchFactor(self.detail_notes_val, 1)
            self._detail_layout.setStretchFactor(self.detail_md_preview, 0)

        self.complete_btn.setText(
            t("scheduler.reopen_btn") if task.completed else t("scheduler.mark_done_btn")
        )
        self.snooze_btn.setVisible(not task.completed and bool(task.due_at))
