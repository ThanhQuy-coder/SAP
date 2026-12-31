"""Password Health Audit dashboard dialog (v1.1)."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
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

from sap.apps.vault.application import SecurityAuditReport
from sap.presentation.components import FlowLayout
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


class AuditDialog(QDialog):
    """Displays weak, reused, and stale password audit findings."""

    def __init__(
        self,
        translator: Translator,
        report: SecurityAuditReport,
        theme_name: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._report = report
        self.setMinimumSize(560, 420)
        self.resize(700, 480)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        summary_host = QWidget(self)
        summary_host.setObjectName("TransparentRow")
        summary_flow = FlowLayout(summary_host, margin=0, h_spacing=16, v_spacing=6)
        self.total_lbl = QLabel(summary_host)
        self.weak_lbl = QLabel(summary_host)
        self.reused_lbl = QLabel(summary_host)
        self.stale_lbl = QLabel(summary_host)
        for lbl in (self.total_lbl, self.weak_lbl, self.reused_lbl, self.stale_lbl):
            lbl.setStyleSheet("font-weight: 600;")
            summary_flow.addWidget(lbl)
        root.addWidget(summary_host)

        self.healthy_lbl = QLabel(self)
        self.healthy_lbl.setObjectName("MutedLabel")
        self.healthy_lbl.setWordWrap(True)
        root.addWidget(self.healthy_lbl)

        self.table = QTableWidget(len(report.findings), 4, self)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)

        for idx, finding in enumerate(report.findings):
            title_item = QTableWidgetItem(finding.summary.title)
            title_item.setToolTip(finding.summary.title)
            user_item = QTableWidgetItem(finding.summary.username)
            user_item.setToolTip(finding.summary.username)
            score_item = QTableWidgetItem(f"{finding.score}/4")
            score_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            flags = []
            if finding.is_weak:
                flags.append("WEAK")
            if finding.is_reused:
                flags.append("REUSED")
            if finding.is_stale:
                flags.append("OLD>365D")
            flags_text = ", ".join(flags)
            flags_item = QTableWidgetItem(flags_text)
            flags_item.setToolTip(flags_text)

            self.table.setItem(idx, 0, title_item)
            self.table.setItem(idx, 1, user_item)
            self.table.setItem(idx, 2, score_item)
            self.table.setItem(idx, 3, flags_item)

        self.table.setVisible(bool(report.findings))
        self.healthy_lbl.setVisible(not bool(report.findings))
        root.addWidget(self.table, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.close_btn = QPushButton(self)
        self.close_btn.setObjectName("PrimaryButton")
        self.close_btn.setIcon(themed_icon("check", theme_name, on_accent=True, size=16))
        self.close_btn.setIconSize(QSize(16, 16))
        self.close_btn.setMinimumHeight(36)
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
            [
                t("vault.col_title"),
                t("vault.col_username"),
                t("audit.col_score"),
                t("audit.col_flags"),
            ]
        )
