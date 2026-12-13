"""Password Health Audit dashboard dialog (v1.1)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sap.application import SecurityAuditReport
from sap.presentation.i18n import Translator


class AuditDialog(QDialog):
    """Displays weak, reused, and stale password audit findings."""

    def __init__(
        self,
        translator: Translator,
        report: SecurityAuditReport,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._report = report
        self.setMinimumSize(620, 420)

        root = QVBoxLayout(self)
        summary_row = QHBoxLayout()
        self.total_lbl = QLabel(self)
        self.weak_lbl = QLabel(self)
        self.reused_lbl = QLabel(self)
        self.stale_lbl = QLabel(self)
        summary_row.addWidget(self.total_lbl)
        summary_row.addWidget(self.weak_lbl)
        summary_row.addWidget(self.reused_lbl)
        summary_row.addWidget(self.stale_lbl)
        root.addLayout(summary_row)

        self.healthy_lbl = QLabel(self)
        self.healthy_lbl.setObjectName("MutedLabel")
        root.addWidget(self.healthy_lbl)

        self.table = QTableWidget(len(report.findings), 4, self)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        for idx, finding in enumerate(report.findings):
            self.table.setItem(idx, 0, QTableWidgetItem(finding.summary.title))
            self.table.setItem(idx, 1, QTableWidgetItem(finding.summary.username))
            self.table.setItem(idx, 2, QTableWidgetItem(f"{finding.score}/4"))
            flags = []
            if finding.is_weak:
                flags.append("WEAK")
            if finding.is_reused:
                flags.append("REUSED")
            if finding.is_stale:
                flags.append("OLD>365D")
            self.table.setItem(idx, 3, QTableWidgetItem(", ".join(flags)))

        self.table.setVisible(bool(report.findings))
        self.healthy_lbl.setVisible(not bool(report.findings))
        root.addWidget(self.table, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.close_btn = QPushButton(self)
        self.close_btn.setObjectName("PrimaryButton")
        self.close_btn.clicked.connect(self.accept)
        btn_row.addWidget(self.close_btn)
        root.addLayout(btn_row)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Refresh localized strings."""
        t = self._translator.t
        self.setWindowTitle(t("audit.title"))
        self.total_lbl.setText(t("audit.total", count=self._report.total_active))
        self.weak_lbl.setText(t("audit.weak", count=self._report.weak_count))
        self.reused_lbl.setText(t("audit.reused", count=self._report.reused_count))
        self.stale_lbl.setText(t("audit.old", count=self._report.stale_count))
        self.healthy_lbl.setText(t("audit.healthy"))
        self.close_btn.setText(t("app.close"))
        self.table.setHorizontalHeaderLabels(
            [t("vault.col_title"), t("vault.col_username"), "Score", "Flags"]
        )
