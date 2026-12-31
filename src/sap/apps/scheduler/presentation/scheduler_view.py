"""Work Scheduler Dashboard view with KPI summary cards, filters, and .md note preview."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from functools import partial
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from sap.apps.scheduler.application import SchedulerService
from sap.apps.scheduler.core import (
    ScheduledTask,
    TaskRecurrence,
    TaskSortOrder,
    classify_task,
    parse_iso_datetime,
)
from sap.apps.scheduler.infrastructure import read_markdown_preview_snippet
from sap.apps.scheduler.presentation.task_dialog import TaskEditorDialog
from sap.presentation.components import FlowLayout
from sap.presentation.components.workspace_splitter import WorkspaceSplitter
from sap.presentation.i18n import Translator
from sap.presentation.themes import get_palette, themed_icon


class SchedulerDashboardView(QWidget):
    """Dashboard for managing scheduled Windows work tasks and linked Markdown guides."""

    open_note_requested = Signal(object)  # Path
    storage_failed = Signal()
    tasks_changed = Signal()

    def __init__(
        self,
        translator: Translator,
        service: SchedulerService,
        *,
        theme_name: str = "dark",
        open_md_paths_cb: Callable[[], list[Path]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._service = service
        self._theme_name = theme_name
        self._open_md_paths_cb = open_md_paths_cb
        self._active_bucket = "all"
        self._sort_order = TaskSortOrder.DEFAULT
        self._selected_task_id: str | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 14)
        root.setSpacing(10)

        # Header row
        header_row = QHBoxLayout()
        header_row.setSpacing(10)
        self.header_lbl = QLabel(self)
        self.header_lbl.setObjectName("WorkspaceHeading")
        self.new_task_btn = QPushButton(self)
        self.new_task_btn.setObjectName("PrimaryButton")
        self.new_task_btn.setIconSize(QSize(16, 16))
        self.new_task_btn.setMinimumHeight(34)
        header_row.addWidget(self.header_lbl)
        header_row.addStretch()
        header_row.addWidget(self.new_task_btn)
        root.addLayout(header_row)

        # KPI Summary Cards Strip (wraps cleanly on narrow windows)
        kpi_host = QWidget(self)
        kpi_host.setObjectName("TransparentRow")
        kpi_flow = FlowLayout(kpi_host, margin=0, h_spacing=8, v_spacing=6)
        self.kpi_today_btn = QPushButton(kpi_host)
        self.kpi_upcoming_btn = QPushButton(kpi_host)
        self.kpi_overdue_btn = QPushButton(kpi_host)
        self.kpi_completed_btn = QPushButton(kpi_host)
        for btn, bucket in (
            (self.kpi_today_btn, "today"),
            (self.kpi_upcoming_btn, "upcoming"),
            (self.kpi_overdue_btn, "overdue"),
            (self.kpi_completed_btn, "completed"),
        ):
            btn.setObjectName("ScheduleKpi")
            btn.setMinimumHeight(40)
            btn.clicked.connect(partial(self.set_bucket, bucket))
            kpi_flow.addWidget(btn)
        root.addWidget(kpi_host)

        # Search + Sort Row
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self.search_edit = QLineEdit(self)
        self.search_edit.setMinimumWidth(0)

        self.sort_combo = QComboBox(self)
        self.sort_combo.setMinimumWidth(0)
        self.sort_combo.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Fixed,
        )
        self.sort_combo.addItem("", TaskSortOrder.DEFAULT.value)
        self.sort_combo.addItem("", TaskSortOrder.DATE_ASC.value)
        self.sort_combo.addItem("", TaskSortOrder.DATE_DESC.value)

        filter_row.addWidget(self.search_edit, stretch=1)
        filter_row.addWidget(self.sort_combo, stretch=0)
        root.addLayout(filter_row)

        # Filter Chips Row
        chips_host = QWidget(self)
        chips_host.setObjectName("TransparentRow")
        chips_flow = FlowLayout(chips_host, margin=0, h_spacing=6, v_spacing=4)
        self._filter_group = QButtonGroup(chips_host)
        self._filter_group.setExclusive(True)
        self._filter_buttons: dict[str, QPushButton] = {}
        for bucket in ("all", "todo", "today", "upcoming", "overdue", "completed"):
            btn = QPushButton(chips_host)
            btn.setObjectName("ToggleChipButton")
            btn.setCheckable(True)
            btn.setChecked(bucket == "all")
            btn.clicked.connect(partial(self.set_bucket, bucket))
            self._filter_group.addButton(btn)
            self._filter_buttons[bucket] = btn
            chips_flow.addWidget(btn)
        root.addWidget(chips_host)

        # Splitter: Task list | Detail card
        splitter = WorkspaceSplitter(self, translator, categories=False)
        splitter.setChildrenCollapsible(True)

        self.task_list = QListWidget(splitter)
        self.task_list.setObjectName("ScheduleList")
        self.task_list.setMinimumWidth(0)

        self.detail_card = QFrame(splitter)
        self.detail_card.setObjectName("Card")
        self.detail_card.setMinimumWidth(0)
        detail_outer = QVBoxLayout(self.detail_card)
        detail_outer.setContentsMargins(0, 0, 0, 0)

        detail_scroll = QScrollArea(self.detail_card)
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

        splitter.addWidget(self.task_list)
        splitter.addWidget(self.detail_card)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        self.workspace_splitter = splitter
        root.addWidget(splitter.controls)
        root.addWidget(splitter, stretch=1)

        self._sc_new = QShortcut(QKeySequence("Ctrl+N"), self, self.open_new_task_dialog)
        self._sc_find = QShortcut(QKeySequence("Ctrl+F"), self, self.focus_search)
        for sc in (self._sc_new, self._sc_find):
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)

        self.new_task_btn.clicked.connect(self.open_new_task_dialog)
        self.search_edit.textChanged.connect(lambda _: self.refresh_tasks())
        self.sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        self.task_list.currentRowChanged.connect(self._on_selection_changed)
        self.task_list.itemDoubleClicked.connect(lambda _: self._on_edit_selected())
        self.open_md_btn.clicked.connect(self._on_open_selected_md)
        self.complete_btn.clicked.connect(self._on_toggle_complete_selected)
        self.snooze_btn.clicked.connect(self._on_snooze_selected)
        self.edit_btn.clicked.connect(self._on_edit_selected)
        self.delete_btn.clicked.connect(self._on_delete_selected)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        self._apply_icons()
        self.refresh_tasks()

    def set_theme(self, theme_name: str) -> None:
        """Refresh icons and KPI accent styles after Dark/Light toggle."""
        self._theme_name = theme_name
        self._apply_icons()
        self._refresh_kpis()

    def _apply_icons(self) -> None:
        theme = self._theme_name
        self.new_task_btn.setIcon(themed_icon("plus", theme, on_accent=True, size=16))
        self.open_md_btn.setIcon(themed_icon("file_text", theme, on_accent=True, size=15))
        self.complete_btn.setIcon(themed_icon("check", theme, size=15))
        self.snooze_btn.setIcon(themed_icon("history", theme, size=15))
        self.edit_btn.setIcon(themed_icon("edit", theme, size=15))
        self.delete_btn.setIcon(themed_icon("trash", theme, on_accent=True, size=15))

    def focus_search(self) -> None:
        """Focus and select search input."""
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def set_bucket(self, bucket: str) -> None:
        """Activate a dashboard filter bucket (all/todo/today/upcoming/overdue/completed)."""
        self._active_bucket = bucket
        btn = self._filter_buttons.get(bucket)
        if btn is not None:
            btn.setChecked(True)
        self.refresh_tasks()

    def set_sort_order(self, sort_by: TaskSortOrder | str) -> None:
        """Change the task list sort order and refresh immediately."""
        order = sort_by if isinstance(sort_by, TaskSortOrder) else TaskSortOrder.from_str(sort_by)
        self._sort_order = order
        idx = self.sort_combo.findData(order.value)
        if idx >= 0 and self.sort_combo.currentIndex() != idx:
            self.sort_combo.blockSignals(True)
            self.sort_combo.setCurrentIndex(idx)
            self.sort_combo.blockSignals(False)
        self.refresh_tasks()

    def _on_sort_changed(self, index: int) -> None:
        raw = self.sort_combo.itemData(index)
        self._sort_order = TaskSortOrder.from_str(str(raw) if raw is not None else "default")
        self.refresh_tasks()

    @staticmethod
    def _format_created_date(task: ScheduledTask) -> str:
        raw = task.created_at or task.updated_at
        if not raw:
            return ""
        try:
            return parse_iso_datetime(raw).strftime("%Y-%m-%d")
        except ValueError:
            return ""

    def retranslate_ui(self) -> None:
        """Refresh all localized labels and buttons."""
        t = self._translator.t
        self.header_lbl.setText(t("scheduler.title"))
        self.new_task_btn.setText(t("scheduler.new_btn"))
        self.search_edit.setPlaceholderText(t("scheduler.search_placeholder"))
        self.sort_combo.setToolTip(t("scheduler.sort_label"))
        self.sort_combo.setAccessibleName(t("scheduler.sort_label"))
        self.sort_combo.setItemText(0, t("scheduler.sort_default"))
        self.sort_combo.setItemText(1, t("scheduler.sort_date_asc"))
        self.sort_combo.setItemText(2, t("scheduler.sort_date_desc"))
        for bucket, btn in self._filter_buttons.items():
            btn.setText(t(f"scheduler.filter_{bucket}"))
        self.detail_empty_lbl.setText(t("scheduler.detail_empty"))
        self.detail_notes_lbl.setText(t("scheduler.field_notes"))
        self.detail_md_lbl.setText(t("scheduler.linked_md_preview"))
        self.open_md_btn.setText(t("scheduler.open_md_btn"))
        self.snooze_btn.setText(t("scheduler.snooze_15_btn"))
        self.edit_btn.setText(t("vault.edit_btn"))
        self.delete_btn.setText(t("scheduler.delete_btn"))
        self.refresh_tasks()

    def refresh_tasks(self, *, select_task_id: str | None = None) -> None:
        """Reload KPI counters, task list items, and selected task detail card."""
        self._refresh_kpis()
        target_id = select_task_id if select_task_id is not None else self._selected_task_id
        now = datetime.now().astimezone()
        tasks = self._service.filtered_tasks(
            bucket=self._active_bucket,
            query=self.search_edit.text(),
            sort_by=self._sort_order,
        )
        t = self._translator.t

        self.task_list.blockSignals(True)
        target_row = -1
        try:
            self.task_list.clear()
            for idx, task in enumerate(tasks):
                cls_bucket = classify_task(task, now=now)
                trigger = task.effective_trigger_dt()
                if trigger:
                    trigger_str = trigger.strftime("%Y-%m-%d %H:%M")
                else:
                    created_date = self._format_created_date(task)
                    trigger_str = (
                        t("scheduler.created_on", date=created_date)
                        if created_date
                        else t("scheduler.filter_todo")
                    )
                prio = t(f"scheduler.priority_{task.priority.value}")
                rec = (
                    f" · {t(f'scheduler.recurrence_{task.recurrence.value}')}"
                    if task.recurrence is not TaskRecurrence.ONCE
                    else ""
                )
                md_badge = f" · 📄 {Path(task.linked_md_path).name}" if task.linked_md_path else ""
                status = t(f"scheduler.filter_{cls_bucket}")
                meta = f"{trigger_str} · {prio}{rec}{md_badge}"
                if trigger or task.completed:
                    meta = f"{status} · {meta}"
                text = f"{task.title}\n{meta}"
                item = QListWidgetItem(text, self.task_list)
                item.setData(Qt.ItemDataRole.UserRole, task.task_id)
                if target_id is not None and task.task_id == target_id:
                    target_row = idx
            if target_row >= 0:
                self.task_list.setCurrentRow(target_row)
            elif tasks:
                self.task_list.setCurrentRow(0)
        finally:
            self.task_list.blockSignals(False)

        self._on_selection_changed(self.task_list.currentRow())

    def _refresh_kpis(self) -> None:
        t = self._translator.t
        counts = self._service.dashboard_counts()
        p = get_palette(self._theme_name)
        self.kpi_today_btn.setText(f"{t('scheduler.kpi_today')}: {counts.today}")
        self.kpi_upcoming_btn.setText(f"{t('scheduler.kpi_upcoming')}: {counts.upcoming}")
        self.kpi_overdue_btn.setText(f"{t('scheduler.kpi_overdue')}: {counts.overdue}")
        self.kpi_completed_btn.setText(f"{t('scheduler.kpi_completed')}: {counts.completed}")
        if counts.overdue > 0:
            self.kpi_overdue_btn.setStyleSheet(
                f"color: {p.danger}; border-color: {p.danger}; font-weight: 700;"
            )
        else:
            self.kpi_overdue_btn.setStyleSheet("")

    def _selected_task(self) -> ScheduledTask | None:
        if not self._selected_task_id:
            return None
        return self._service.get_task(self._selected_task_id)

    def _on_selection_changed(self, row: int) -> None:
        if row < 0:
            self._selected_task_id = None
            self._set_detail_visible(False)
            return
        item = self.task_list.item(row)
        if item is None:
            self._selected_task_id = None
            self._set_detail_visible(False)
            return
        self._selected_task_id = str(item.data(Qt.ItemDataRole.UserRole))
        task = self._selected_task()
        if task is None:
            self._set_detail_visible(False)
            return
        self._populate_detail(task)

    def _set_detail_visible(self, visible: bool) -> None:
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

    def _populate_detail(self, task: ScheduledTask) -> None:
        t = self._translator.t
        self._set_detail_visible(True)
        now = datetime.now().astimezone()
        cls_bucket = classify_task(task, now=now)
        p = get_palette(self._theme_name)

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
            created_date = self._format_created_date(task)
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

    def open_new_task_dialog(self) -> None:
        """Open modal dialog to schedule a new work task."""
        dlg = TaskEditorDialog(
            self._translator,
            theme_name=self._theme_name,
            todo=self._active_bucket == "todo",
            open_md_paths_cb=self._open_md_paths_cb,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.form_data is not None:
            data = dlg.form_data
            try:
                created = self._service.create_task(
                    title=data.title,
                    due_at=data.due_at,
                    notes=data.notes,
                    priority=data.priority,
                    recurrence=data.recurrence,
                    linked_md_path=data.linked_md_path,
                )
            except OSError:
                self.storage_failed.emit()
                return
            if not created.due_at or self._active_bucket == "todo":
                self.set_bucket("all" if created.due_at else "todo")
            self.refresh_tasks(select_task_id=created.task_id)
            self.tasks_changed.emit()

    def _on_edit_selected(self) -> None:
        task = self._selected_task()
        if task is None:
            return
        dlg = TaskEditorDialog(
            self._translator,
            theme_name=self._theme_name,
            existing=task,
            open_md_paths_cb=self._open_md_paths_cb,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.form_data is not None:
            data = dlg.form_data
            try:
                updated = self._service.update_task(
                    task.task_id,
                    title=data.title,
                    due_at=data.due_at,
                    notes=data.notes,
                    priority=data.priority,
                    recurrence=data.recurrence,
                    linked_md_path=data.linked_md_path,
                )
            except OSError:
                self.storage_failed.emit()
                return
            if bool(task.due_at) != bool(updated.due_at) and not updated.completed:
                self.set_bucket("all" if updated.due_at else "todo")
            self.refresh_tasks(select_task_id=task.task_id)
            self.tasks_changed.emit()

    def _on_toggle_complete_selected(self) -> None:
        task = self._selected_task()
        if task is None:
            return
        try:
            if task.completed:
                self._service.reopen_task(task.task_id)
            else:
                self._service.complete_task(task.task_id)
        except OSError:
            self.storage_failed.emit()
            return
        self.refresh_tasks(select_task_id=task.task_id)
        self.tasks_changed.emit()

    def _on_snooze_selected(self) -> None:
        task = self._selected_task()
        if task is None:
            return
        try:
            self._service.snooze_task(task.task_id, minutes=15)
        except OSError:
            self.storage_failed.emit()
            return
        self.refresh_tasks(select_task_id=task.task_id)
        self.tasks_changed.emit()

    def _on_delete_selected(self) -> None:
        task = self._selected_task()
        if task is None:
            return
        ans = QMessageBox.question(
            self,
            self._translator.t("scheduler.delete_btn"),
            self._translator.t("scheduler.confirm_delete", title=task.title),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete_task(task.task_id)
        except OSError:
            self.storage_failed.emit()
            return
        self._selected_task_id = None
        self.refresh_tasks()
        self.tasks_changed.emit()

    def _on_open_selected_md(self) -> None:
        task = self._selected_task()
        if task is None or not task.linked_md_path:
            return
        target = Path(task.linked_md_path)
        if not target.is_file():
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("scheduler.linked_md_missing"),
            )
            return
        self.open_note_requested.emit(target)
