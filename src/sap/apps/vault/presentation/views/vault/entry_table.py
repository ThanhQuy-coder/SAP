"""Render summaries only. The table never needs a Vault session."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from sap.apps.vault.core.models import (
    EntrySummary,
)
from sap.apps.vault.presentation.views.category_helpers import (
    format_category_label,
)
from sap.apps.vault.presentation.views.vault.display import format_display_timestamp
from sap.presentation.components import (
    block_copy_shortcuts,
)
from sap.presentation.i18n import Translator


class EntryTable(QTableWidget):
    def __init__(self, translator: Translator, parent: QWidget) -> None:
        super().__init__(0, 5, parent)
        self._translator = translator
        self.setMinimumWidth(0)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(42)
        block_copy_shortcuts(self)

        header = self.horizontalHeader()
        header.setMinimumSectionSize(80)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)

    def retranslate_ui(self) -> None:
        t = self._translator.t
        self.setHorizontalHeaderLabels(
            [
                t("vault.col_title"),
                t("vault.col_category"),
                t("vault.col_username"),
                t("vault.col_url"),
                t("vault.col_updated"),
            ]
        )

    def populate(self, summaries: list[EntrySummary], select_entry_id: str | None) -> int:
        """Return the preferred row after all selection signals are unblocked."""
        self.setUpdatesEnabled(False)
        self.blockSignals(True)
        target_row = 0
        try:
            self.clearSelection()
            self.setRowCount(len(summaries))
            for row_idx, summary in enumerate(summaries):
                if select_entry_id is not None and summary.entry_id == select_entry_id:
                    target_row = row_idx
                star = "★ " if summary.favorite else ""
                cat_text = format_category_label(summary.category, self._translator.t)
                vals = (
                    f"{star}{summary.title}",
                    cat_text,
                    summary.username,
                    summary.url,
                    format_display_timestamp(summary.updated_at),
                )
                for col_idx, val in enumerate(vals):
                    cell = QTableWidgetItem(val)
                    cell.setToolTip(val)
                    if col_idx == 0:
                        cell.setData(Qt.ItemDataRole.UserRole, summary.entry_id)
                    self.setItem(row_idx, col_idx, cell)
        finally:
            self.blockSignals(False)
            self.setUpdatesEnabled(True)

        return target_row
