"""Dialog for creating or editing a scheduled work task linked to a Markdown file."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QDate, QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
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
    due_at: datetime | str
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
        todo: bool = False,
        open_md_paths_cb: Callable[[], list[Path]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._theme_name = theme_name
        self._existing = existing
        self._open_md_paths_cb = open_md_paths_cb
        self.form_data: TaskFormData | None = None

        self.setMinimumSize(520, 460)
        self.resize(600, 560)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)

        self.title_lbl = QLabel(self)
        self.title_edit = QLineEdit(self)

        self.todo_check = QCheckBox(self)
        self.due_lbl = QLabel(self)
        self.due_edit = QDateEdit(self)
        self.due_edit.setDisplayFormat("yyyy-MM-dd")
        self.due_edit.setCalendarPopup(True)
        self.due_edit.setMinimumWidth(148)
        self.due_edit.setMinimumHeight(34)
        self.due_edit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hour_combo = QComboBox(self)
        self.minute_combo = QComboBox(self)
        time_row = QHBoxLayout()
        time_row.setSpacing(8)
        time_row.addWidget(self.due_edit, 1)
        for combo, count in ((self.hour_combo, 24), (self.minute_combo, 60)):
            combo.setEditable(True)
            combo.setCompleter(None)  # type: ignore[arg-type]
            combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            combo.addItems([f"{i:02d}" for i in range(count)])
            combo.setMaxVisibleItems(12)
            combo.setMinimumWidth(84)
            combo.setMinimumHeight(34)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            combo.setCursor(Qt.CursorShape.PointingHandCursor)
            time_row.addWidget(combo)
            if combo is self.hour_combo:
                sep_lbl = QLabel(":", self)
                sep_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                sep_lbl.setStyleSheet("font-weight: 700;")
                time_row.addWidget(sep_lbl)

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
        self.browse_md_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.create_md_btn = QPushButton(md_wrap)
        self.create_md_btn.setIcon(themed_icon("file_plus", theme_name, size=15))
        self.create_md_btn.setIconSize(QSize(15, 15))
        self.create_md_btn.setCursor(Qt.CursorShape.PointingHandCursor)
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

        form.addRow(self.title_lbl, self.title_edit)
        form.addRow(self.todo_check)
        form.addRow(self.due_lbl, time_row)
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
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn = QPushButton(self)
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setIcon(themed_icon("check", theme_name, on_accent=True, size=16))
        self.save_btn.setIconSize(QSize(16, 16))
        self.save_btn.setMinimumHeight(34)
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.save_btn)
        root.addLayout(btn_row)

        due_dt = (
            parse_iso_datetime(existing.due_at)
            if existing and existing.due_at
            else datetime.now().astimezone() + timedelta(minutes=30)
        )
        self.due_edit.setDate(QDate(due_dt.year, due_dt.month, due_dt.day))
        self.hour_combo.setCurrentIndex(due_dt.hour)
        self.minute_combo.setCurrentIndex(due_dt.minute)
        if existing is not None:
            self.title_edit.setText(existing.title)
            p_idx = self.priority_combo.findData(existing.priority.value)
            if p_idx >= 0:
                self.priority_combo.setCurrentIndex(p_idx)
            r_idx = self.recurrence_combo.findData(existing.recurrence.value)
            if r_idx >= 0:
                self.recurrence_combo.setCurrentIndex(r_idx)
            self.md_path_edit.setText(existing.linked_md_path)
            self.notes_edit.setPlainText(existing.notes)
        else:
            self.priority_combo.setCurrentIndex(1)
            self.recurrence_combo.setCurrentIndex(0)

        self.todo_check.toggled.connect(self._set_todo)
        self.todo_check.setChecked(not existing.due_at if existing else todo)
        self.md_path_edit.textChanged.connect(lambda _: self._sync_notes_height())
        self._sync_notes_height()

        self.browse_md_btn.clicked.connect(self._on_browse_md)
        self.create_md_btn.clicked.connect(self._on_create_md)
        self.open_tabs_combo.currentIndexChanged.connect(self._on_open_tab_selected)
        self.cancel_btn.clicked.connect(self.reject)
        self.save_btn.clicked.connect(self._on_save)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def _set_todo(self, checked: bool) -> None:
        self.due_edit.setEnabled(not checked)
        self.hour_combo.setEnabled(not checked)
        self.minute_combo.setEnabled(not checked)
        self.recurrence_combo.setEnabled(not checked)

    def _sync_notes_height(self) -> None:
        if self.md_path_edit.text().strip():
            self.notes_edit.setMinimumHeight(100)
            self.notes_edit.setMaximumHeight(160)
        else:
            self.notes_edit.setMinimumHeight(170)
            self.notes_edit.setMaximumHeight(16_777_215)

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
        self.todo_check.setText(t("scheduler.no_schedule"))
        self.hour_combo.setAccessibleName(t("scheduler.hour"))
        self.hour_combo.setToolTip(t("scheduler.hour"))
        self.minute_combo.setAccessibleName(t("scheduler.minute"))
        self.minute_combo.setToolTip(t("scheduler.minute"))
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

        aware_dt: datetime | str = ""
        if not self.todo_check.isChecked():
            date = self.due_edit.date()
            try:
                aware_dt = datetime(
                    date.year(),
                    date.month(),
                    date.day(),
                    int(self.hour_combo.currentText()),
                    int(self.minute_combo.currentText()),
                ).astimezone()
            except (ValueError, OverflowError):
                QMessageBox.warning(
                    self,
                    self._translator.t("errors.title"),
                    self._translator.t("scheduler.bad_time"),
                )
                return

        self.form_data = TaskFormData(
            title=title,
            due_at=aware_dt,
            notes=self.notes_edit.toPlainText().strip(),
            priority=TaskPriority.from_str(str(self.priority_combo.currentData())),
            recurrence=TaskRecurrence.from_str(str(self.recurrence_combo.currentData())),
            linked_md_path=self.md_path_edit.text().strip(),
        )
        self.accept()
