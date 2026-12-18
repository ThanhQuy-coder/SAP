"""Dialog for creating or editing a scheduled work task linked to a Markdown file."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QDate, QDateTime, QSize, QTime
from PySide6.QtWidgets import (
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sap.apps.scheduler.core import (
    ScheduledTask,
    TaskPriority,
    TaskRecurrence,
    parse_iso_datetime,
)
from sap.apps.scheduler.infrastructure import write_markdown_task_template
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


@dataclass(frozen=True, slots=True)
class TaskFormData:
    """Validated values captured from TaskEditorDialog."""

    title: str
    due_at: datetime
    notes: str
    priority: TaskPriority
    recurrence: TaskRecurrence
    linked_md_path: str


class TaskEditorDialog(QDialog):
    """Modal editor for adding or updating a scheduled task and linked Markdown file."""

    def __init__(
        self,
        translator: Translator,
        *,
        theme_name: str = "dark",
        existing: ScheduledTask | None = None,
        open_md_paths_cb: Callable[[], list[Path]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._theme_name = theme_name
        self._existing = existing
        self._open_md_paths_cb = open_md_paths_cb
        self.form_data: TaskFormData | None = None

        self.setMinimumSize(520, 440)
        self.resize(580, 520)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)

        self.title_lbl = QLabel(self)
        self.title_edit = QLineEdit(self)

        self.due_lbl = QLabel(self)
        self.due_edit = QDateTimeEdit(self)
        self.due_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.due_edit.setCalendarPopup(True)

        self.priority_lbl = QLabel(self)
        self.priority_combo = QComboBox(self)
        self.priority_combo.addItem("", TaskPriority.LOW.value)
        self.priority_combo.addItem("", TaskPriority.MEDIUM.value)
        self.priority_combo.addItem("", TaskPriority.HIGH.value)

        self.recurrence_lbl = QLabel(self)
        self.recurrence_combo = QComboBox(self)
        self.recurrence_combo.addItem("", TaskRecurrence.ONCE.value)
        self.recurrence_combo.addItem("", TaskRecurrence.DAILY.value)
        self.recurrence_combo.addItem("", TaskRecurrence.WEEKDAYS.value)
        self.recurrence_combo.addItem("", TaskRecurrence.WEEKLY.value)

        self.md_lbl = QLabel(self)
        md_wrap = QWidget(self)
        md_wrap.setObjectName("TransparentRow")
        md_col = QVBoxLayout(md_wrap)
        md_col.setContentsMargins(0, 0, 0, 0)
        md_col.setSpacing(6)

        md_row = QHBoxLayout()
        md_row.setContentsMargins(0, 0, 0, 0)
        md_row.setSpacing(6)
        self.md_path_edit = QLineEdit(md_wrap)
        self.browse_md_btn = QPushButton(md_wrap)
        self.browse_md_btn.setIcon(themed_icon("folder_open", theme_name, size=15))
        self.browse_md_btn.setIconSize(QSize(15, 15))
        self.create_md_btn = QPushButton(md_wrap)
        self.create_md_btn.setIcon(themed_icon("file_plus", theme_name, size=15))
        self.create_md_btn.setIconSize(QSize(15, 15))
        md_row.addWidget(self.md_path_edit, stretch=1)
        md_row.addWidget(self.browse_md_btn)
        md_row.addWidget(self.create_md_btn)
        md_col.addLayout(md_row)

        self.open_tabs_combo = QComboBox(md_wrap)
        self.open_tabs_combo.addItem("", "")
        open_paths = open_md_paths_cb() if open_md_paths_cb is not None else []
        for p in open_paths:
            self.open_tabs_combo.addItem(f"{p.name} — {p.parent}", str(p))
        self.open_tabs_combo.setVisible(bool(open_paths))
        md_col.addWidget(self.open_tabs_combo)

        self.notes_lbl = QLabel(self)
        self.notes_edit = QPlainTextEdit(self)
        self.notes_edit.setMinimumHeight(90)
        self.notes_edit.setMaximumHeight(140)

        form.addRow(self.title_lbl, self.title_edit)
        form.addRow(self.due_lbl, self.due_edit)
        form.addRow(self.priority_lbl, self.priority_combo)
        form.addRow(self.recurrence_lbl, self.recurrence_combo)
        form.addRow(self.md_lbl, md_wrap)
        form.addRow(self.notes_lbl, self.notes_edit)
        root.addLayout(form, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()
        self.cancel_btn = QPushButton(self)
        self.cancel_btn.setIcon(themed_icon("x", theme_name, size=16))
        self.cancel_btn.setIconSize(QSize(16, 16))
        self.cancel_btn.setMinimumHeight(34)
        self.save_btn = QPushButton(self)
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setIcon(themed_icon("check", theme_name, on_accent=True, size=16))
        self.save_btn.setIconSize(QSize(16, 16))
        self.save_btn.setMinimumHeight(34)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.save_btn)
        root.addLayout(btn_row)

        if existing is not None:
            self.title_edit.setText(existing.title)
            due_dt = parse_iso_datetime(existing.due_at).replace(tzinfo=None)
            self.due_edit.setDateTime(
                QDateTime(
                    QDate(due_dt.year, due_dt.month, due_dt.day),
                    QTime(due_dt.hour, due_dt.minute, 0),
                )
            )
            p_idx = self.priority_combo.findData(existing.priority.value)
            if p_idx >= 0:
                self.priority_combo.setCurrentIndex(p_idx)
            r_idx = self.recurrence_combo.findData(existing.recurrence.value)
            if r_idx >= 0:
                self.recurrence_combo.setCurrentIndex(r_idx)
            self.md_path_edit.setText(existing.linked_md_path)
            self.notes_edit.setPlainText(existing.notes)
        else:
            default_dt = (datetime.now().astimezone() + timedelta(minutes=30)).replace(
                second=0, microsecond=0, tzinfo=None
            )
            self.due_edit.setDateTime(
                QDateTime(
                    QDate(default_dt.year, default_dt.month, default_dt.day),
                    QTime(default_dt.hour, default_dt.minute, 0),
                )
            )
            self.priority_combo.setCurrentIndex(1)
            self.recurrence_combo.setCurrentIndex(0)

        self.browse_md_btn.clicked.connect(self._on_browse_md)
        self.create_md_btn.clicked.connect(self._on_create_md)
        self.open_tabs_combo.currentIndexChanged.connect(self._on_open_tab_selected)
        self.cancel_btn.clicked.connect(self.reject)
        self.save_btn.clicked.connect(self._on_save)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Refresh localized form labels."""
        t = self._translator.t
        title_key = (
            "scheduler.edit_task_title"
            if self._existing is not None
            else "scheduler.new_task_title"
        )
        self.setWindowTitle(t(title_key))
        self.title_lbl.setText(t("scheduler.field_title"))
        self.title_edit.setPlaceholderText(t("scheduler.field_title_placeholder"))
        self.due_lbl.setText(t("scheduler.field_due"))
        self.priority_lbl.setText(t("scheduler.field_priority"))
        self.priority_combo.setItemText(0, t("scheduler.priority_low"))
        self.priority_combo.setItemText(1, t("scheduler.priority_medium"))
        self.priority_combo.setItemText(2, t("scheduler.priority_high"))
        self.recurrence_lbl.setText(t("scheduler.field_recurrence"))
        self.recurrence_combo.setItemText(0, t("scheduler.recurrence_once"))
        self.recurrence_combo.setItemText(1, t("scheduler.recurrence_daily"))
        self.recurrence_combo.setItemText(2, t("scheduler.recurrence_weekdays"))
        self.recurrence_combo.setItemText(3, t("scheduler.recurrence_weekly"))
        self.md_lbl.setText(t("scheduler.field_md"))
        self.md_path_edit.setPlaceholderText(t("scheduler.field_md_placeholder"))
        self.browse_md_btn.setText(t("app.browse"))
        self.create_md_btn.setText(t("scheduler.create_md_btn"))
        self.open_tabs_combo.setItemText(0, t("scheduler.pick_open_tab_placeholder"))
        self.notes_lbl.setText(t("scheduler.field_notes"))
        self.notes_edit.setPlaceholderText(t("scheduler.field_notes_placeholder"))
        self.cancel_btn.setText(t("app.cancel"))
        self.save_btn.setText(t("app.save"))

    def _on_browse_md(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            self._translator.t("scheduler.browse_md_title"),
            "",
            "Markdown (*.md *.markdown *.mdown *.txt);;All (*.*)",
        )
        if selected:
            self.md_path_edit.setText(selected)

    def _on_create_md(self) -> None:
        title = self.title_edit.text().strip() or "work_plan"
        safe_stem = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in title).strip(
            "_"
        )
        default_name = f"{safe_stem or 'work_plan'}.md"
        selected, _ = QFileDialog.getSaveFileName(
            self,
            self._translator.t("scheduler.create_md_title"),
            default_name,
            "Markdown (*.md)",
        )
        if not selected:
            return
        created = write_markdown_task_template(
            Path(selected),
            title=self.title_edit.text().strip() or Path(selected).stem,
            notes=self.notes_edit.toPlainText(),
        )
        self.md_path_edit.setText(str(created))

    def _on_open_tab_selected(self, index: int) -> None:
        if index <= 0:
            return
        raw = self.open_tabs_combo.itemData(index)
        if isinstance(raw, str) and raw:
            self.md_path_edit.setText(raw)

    def _on_save(self) -> None:
        title = self.title_edit.text().strip()
        if not title:
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("scheduler.title_required"),
            )
            return

        qdt = self.due_edit.dateTime()
        py_dt = qdt.toPython()
        if not isinstance(py_dt, datetime):
            py_dt = datetime.now()
        local_tz = datetime.now().astimezone().tzinfo
        aware_dt = py_dt.replace(second=0, microsecond=0, tzinfo=local_tz)

        self.form_data = TaskFormData(
            title=title,
            due_at=aware_dt,
            notes=self.notes_edit.toPlainText().strip(),
            priority=TaskPriority.from_str(str(self.priority_combo.currentData())),
            recurrence=TaskRecurrence.from_str(str(self.recurrence_combo.currentData())),
            linked_md_path=self.md_path_edit.text().strip(),
        )
        self.accept()
