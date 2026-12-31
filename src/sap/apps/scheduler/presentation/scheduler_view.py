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
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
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
)
from sap.apps.scheduler.presentation.task_details import TaskDetails, format_created_date
from sap.apps.scheduler.presentation.task_form import TaskFormController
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
        self._form = TaskFormController(translator, service, open_md_paths_cb)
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

        self.detail_card = TaskDetails(translator, splitter)
        self._detail_layout = self.detail_card._detail_layout
        self.detail_empty_lbl = self.detail_card.detail_empty_lbl
        self.detail_title_lbl = self.detail_card.detail_title_lbl
        self.detail_meta_lbl = self.detail_card.detail_meta_lbl
        self.detail_notes_lbl = self.detail_card.detail_notes_lbl
        self.detail_notes_val = self.detail_card.detail_notes_val
        self.detail_md_lbl = self.detail_card.detail_md_lbl
        self.detail_md_path_lbl = self.detail_card.detail_md_path_lbl
        self.detail_md_preview = self.detail_card.detail_md_preview
        self.open_md_btn = self.detail_card.open_md_btn
        self.complete_btn = self.detail_card.complete_btn
        self.snooze_btn = self.detail_card.snooze_btn
        self.edit_btn = self.detail_card.edit_btn
        self.delete_btn = self.detail_card.delete_btn
        self.detail_actions_host = self.detail_card.detail_actions_host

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
        self.detail_card.apply_icons(theme)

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
        self.detail_card.retranslate_ui()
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
                    created_date = format_created_date(task)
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
            self.detail_card.set_detail_visible(False)
            return
        item = self.task_list.item(row)
        if item is None:
            self._selected_task_id = None
            self.detail_card.set_detail_visible(False)
            return
        self._selected_task_id = str(item.data(Qt.ItemDataRole.UserRole))
        task = self._selected_task()
        if task is None:
            self.detail_card.set_detail_visible(False)
            return
        self.detail_card.populate(task, self._theme_name)

    def open_new_task_dialog(self) -> None:
        """Open modal dialog to schedule a new work task."""
        self._edit_task()

    def _on_edit_selected(self) -> None:
        task = self._selected_task()
        if task is not None:
            self._edit_task(task)

    def _edit_task(self, task: ScheduledTask | None = None) -> None:
        try:
            saved = self._form.run(
                self,
                self._theme_name,
                existing=task,
                todo=task is None and self._active_bucket == "todo",
            )
        except OSError:
            self.storage_failed.emit()
            return
        if saved is None:
            return

        # Follow a task across the To-do boundary without resetting unrelated filters.
        if task is None:
            switch_bucket = not saved.due_at or self._active_bucket == "todo"
        else:
            switch_bucket = bool(task.due_at) != bool(saved.due_at) and not saved.completed
        if switch_bucket:
            self.set_bucket("all" if saved.due_at else "todo")
        self.refresh_tasks(select_task_id=saved.task_id)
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
