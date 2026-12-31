"""Create Vault wizard dialog with Master Password policy & one-time Recovery Key display."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from sap.apps.vault.application import AuthService, ClipboardService, CreateVaultResult
from sap.apps.vault.core.models import CipherAlgorithm
from sap.apps.vault.core.password import analyze_password_strength
from sap.platform.settings_service import default_vaults_dir
from sap.presentation.components import PasswordField, StrengthMeter
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon
from sap.presentation.workers import WorkerRunnable, map_error_to_i18n_key, run_in_background


class CreateVaultDialog(QDialog):
    """Non-blocking vault creation dialog with mandatory Recovery Key confirmation."""

    drained = Signal()

    @property
    def worker_pending(self) -> bool:
        return self._worker is not None

    def __init__(
        self,
        translator: Translator,
        auth_service: AuthService,
        clipboard_service: ClipboardService,
        theme_name: str = "dark",
        on_copy_secret: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._auth = auth_service
        self._clipboard = clipboard_service
        self._theme_name = theme_name
        self._on_copy_secret = on_copy_secret
        self._cancelled = False
        self._worker: WorkerRunnable | None = None
        self.created_result: CreateVaultResult | None = None

        self.setMinimumSize(520, 460)
        self.resize(600, 540)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        self.stack = QStackedWidget(self)
        root.addWidget(self.stack)

        # Page 0: Creation inputs
        self.form_page = QWidget(self.stack)
        form_page_layout = QVBoxLayout(self.form_page)
        form_page_layout.setContentsMargins(0, 0, 0, 0)
        form_page_layout.setSpacing(12)

        form_scroll = QScrollArea(self.form_page)
        form_scroll.setWidgetResizable(True)
        form_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        form_scroll.setFrameShape(QFrame.Shape.NoFrame)
        form_host = QWidget(form_scroll)
        form = QFormLayout(form_host)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setContentsMargins(2, 2, 6, 2)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)

        self.name_edit = QLineEdit("personal", form_host)
        folder_container = QWidget(form_host)
        folder_container.setObjectName("TransparentRow")
        folder_row = QHBoxLayout(folder_container)
        folder_row.setContentsMargins(0, 0, 0, 0)
        folder_row.setSpacing(8)
        self.folder_edit = QLineEdit(str(default_vaults_dir()), folder_container)
        self.browse_btn = QPushButton(folder_container)
        self.browse_btn.setIcon(themed_icon("folder", theme_name, size=16))
        self.browse_btn.setIconSize(QSize(16, 16))
        self.browse_btn.setMinimumHeight(34)
        folder_row.addWidget(self.folder_edit, stretch=1)
        folder_row.addWidget(self.browse_btn)

        self.cipher_combo = QComboBox(form_host)
        self.cipher_combo.addItem("AES-256-GCM (Recommended)", CipherAlgorithm.AES_256_GCM.value)
        self.cipher_combo.addItem("ChaCha20-Poly1305", CipherAlgorithm.CHACHA20_POLY1305.value)

        self.pw_field = PasswordField(translator, theme_name=theme_name, parent=form_host)
        self.confirm_field = PasswordField(translator, theme_name=theme_name, parent=form_host)
        self.strength_meter = StrengthMeter(translator, theme_name=theme_name, parent=form_host)
        self.ack_score2_chk = QCheckBox(form_host)
        self.ack_score2_chk.hide()

        self.name_lbl = QLabel(form_host)
        self.folder_lbl = QLabel(form_host)
        self.cipher_lbl = QLabel(form_host)
        self.pw_lbl = QLabel(form_host)
        self.confirm_lbl = QLabel(form_host)
        self.status_lbl = QLabel(form_host)
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setWordWrap(True)

        form.addRow(self.name_lbl, self.name_edit)
        form.addRow(self.folder_lbl, folder_container)
        form.addRow(self.cipher_lbl, self.cipher_combo)
        form.addRow(self.pw_lbl, self.pw_field)
        form.addRow("", self.strength_meter)
        form.addRow("", self.ack_score2_chk)
        form.addRow(self.confirm_lbl, self.confirm_field)
        form.addRow("", self.status_lbl)
        form_scroll.setWidget(form_host)
        form_page_layout.addWidget(form_scroll, stretch=1)

        form_btns = QHBoxLayout()
        form_btns.setSpacing(10)
        form_btns.addStretch()
        self.cancel_btn = QPushButton(self.form_page)
        self.cancel_btn.setIcon(themed_icon("x", theme_name, size=16))
        self.cancel_btn.setIconSize(QSize(16, 16))
        self.cancel_btn.setMinimumHeight(36)
        self.submit_btn = QPushButton(self.form_page)
        self.submit_btn.setObjectName("PrimaryButton")
        self.submit_btn.setIcon(themed_icon("key", theme_name, on_accent=True, size=16))
        self.submit_btn.setIconSize(QSize(16, 16))
        self.submit_btn.setMinimumHeight(36)
        form_btns.addWidget(self.cancel_btn)
        form_btns.addWidget(self.submit_btn)
        form_page_layout.addLayout(form_btns)

        # Page 1: One-time Recovery Key Display
        self.recovery_page = QWidget(self.stack)
        rec_outer = QVBoxLayout(self.recovery_page)
        rec_outer.setContentsMargins(0, 0, 0, 0)
        rec_outer.setSpacing(12)
        rec_scroll = QScrollArea(self.recovery_page)
        rec_scroll.setWidgetResizable(True)
        rec_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rec_scroll.setFrameShape(QFrame.Shape.NoFrame)
        rec_host = QWidget(rec_scroll)
        rec_layout = QVBoxLayout(rec_host)
        rec_layout.setContentsMargins(2, 2, 4, 2)
        rec_layout.setSpacing(12)

        self.rec_warning_lbl = QLabel(rec_host)
        self.rec_warning_lbl.setObjectName("DangerBanner")
        self.rec_warning_lbl.setWordWrap(True)

        self.rec_key_edit = QLineEdit(rec_host)
        self.rec_key_edit.setReadOnly(True)
        self.copy_rec_btn = QPushButton(rec_host)
        self.copy_rec_btn.setIcon(themed_icon("copy", theme_name, size=16))
        self.copy_rec_btn.setIconSize(QSize(16, 16))
        self.copy_rec_btn.setMinimumHeight(34)
        self.rec_ack_chk = QCheckBox(rec_host)
        self.finish_btn = QPushButton(self.recovery_page)
        self.finish_btn.setObjectName("PrimaryButton")
        self.finish_btn.setIcon(themed_icon("check", theme_name, on_accent=True, size=16))
        self.finish_btn.setIconSize(QSize(16, 16))
        self.finish_btn.setMinimumHeight(38)
        self.finish_btn.setEnabled(False)

        rec_row = QHBoxLayout()
        rec_row.setSpacing(8)
        rec_row.addWidget(self.rec_key_edit, stretch=1)
        rec_row.addWidget(self.copy_rec_btn)

        rec_layout.addWidget(self.rec_warning_lbl)
        rec_layout.addLayout(rec_row)
        rec_layout.addWidget(self.rec_ack_chk)
        rec_layout.addStretch()
        rec_scroll.setWidget(rec_host)
        rec_outer.addWidget(rec_scroll, stretch=1)
        rec_outer.addWidget(self.finish_btn)

        self.stack.addWidget(self.form_page)
        self.stack.addWidget(self.recovery_page)

        # Wiring
        self.browse_btn.clicked.connect(self._choose_folder)
        self.pw_field.text_changed.connect(self._on_password_changed)
        self.cancel_btn.clicked.connect(self.reject)
        self.submit_btn.clicked.connect(self._on_submit)
        self.copy_rec_btn.clicked.connect(self._copy_recovery_key)
        self.rec_ack_chk.toggled.connect(self.finish_btn.setEnabled)
        self.finish_btn.clicked.connect(self._on_finish)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Refresh UI strings on locale change."""
        t = self._translator.t
        title_key = (
            "create_vault.recovery_title"
            if self.stack.currentIndex() == 1
            else "create_vault.title"
        )
        self.setWindowTitle(t(title_key))
        self.name_lbl.setText(t("create_vault.name_label"))
        self.folder_lbl.setText(t("create_vault.folder_label"))
        self.browse_btn.setText(t("app.browse"))
        self.cipher_lbl.setText(t("create_vault.cipher_label"))
        self.pw_lbl.setText(t("create_vault.password_label"))
        self.confirm_lbl.setText(t("create_vault.confirm_label"))
        self.ack_score2_chk.setText(t("create_vault.ack_score2"))
        self.cancel_btn.setText(t("app.cancel"))
        self.submit_btn.setText(t("create_vault.submit_btn"))
        self.rec_warning_lbl.setText(t("create_vault.recovery_warning"))
        self.copy_rec_btn.setText(t("app.copy"))
        self.rec_ack_chk.setText(t("create_vault.recovery_ack"))
        self.finish_btn.setText(t("create_vault.finish_btn"))

    def _choose_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            self._translator.t("create_vault.folder_label"),
            self.folder_edit.text(),
        )
        if chosen:
            self.folder_edit.setText(chosen)

    def _on_password_changed(self, password: str) -> None:
        report = analyze_password_strength(password)
        self.strength_meter.update_report(report)
        if report.requires_warning_ack:
            self.ack_score2_chk.show()
        else:
            self.ack_score2_chk.setChecked(False)
            self.ack_score2_chk.hide()

    def _set_busy(self, busy: bool) -> None:
        self.submit_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(not busy)
        self.status_lbl.setText(self._translator.t("app.loading") if busy else "")

    def _on_submit(self) -> None:
        pw = self.pw_field.text()
        if pw != self.confirm_field.text():
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("create_vault.mismatch"),
            )
            return

        report = analyze_password_strength(pw)
        if not report.meets_master_policy:
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("errors.weak_password"),
            )
            return
        if report.requires_warning_ack and not self.ack_score2_chk.isChecked():
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("create_vault.need_ack_score2"),
            )
            return

        raw_name = self.name_edit.text().strip() or "sap"
        filename = raw_name if raw_name.endswith(".vault") else f"{raw_name}.vault"
        target_path = Path(self.folder_edit.text().strip() or str(default_vaults_dir())) / filename
        cipher_data = self.cipher_combo.currentData()
        cipher_id = (
            CipherAlgorithm.from_str(str(cipher_data))
            if cipher_data is not None
            else CipherAlgorithm.AES_256_GCM
        )

        self._set_busy(True)
        self._worker = run_in_background(
            self._auth.create_vault,
            target_path,
            pw,
            cipher_id=cipher_id,
            allow_score_2=self.ack_score2_chk.isChecked(),
            on_success=self._on_created,
            on_error=self._on_error,
        )

    def _on_created(self, result: object) -> None:
        self._worker = None
        if self._cancelled:
            if isinstance(result, CreateVaultResult):
                self._auth.lock(result.session)
            self.drained.emit()
            return
        self._set_busy(False)
        self.pw_field.clear_secret()
        self.confirm_field.clear_secret()
        if isinstance(result, CreateVaultResult):
            self.created_result = result
            self.rec_key_edit.setText(result.recovery_key)
            self.stack.setCurrentIndex(1)
            self.retranslate_ui()

    def _on_error(self, exc: Exception) -> None:
        self._worker = None
        if self._cancelled:
            self.drained.emit()
            return
        self._set_busy(False)
        QMessageBox.critical(
            self,
            self._translator.t("errors.title"),
            self._translator.t(map_error_to_i18n_key(exc)),
        )

    def _copy_recovery_key(self) -> None:
        key = self.rec_key_edit.text()
        if self._on_copy_secret is not None:
            self._on_copy_secret(key)
        else:
            self._clipboard.copy_secret(key)

    def clear_sensitive_ui(self) -> None:
        """Clear entered passwords and one-time recovery key from UI fields."""
        self.pw_field.clear_secret()
        self.confirm_field.clear_secret()
        self.rec_key_edit.clear()

    def reject(self) -> None:
        """Wipe DEK/session and clear sensitive inputs if canceled before completion."""
        self._cancelled = True
        self.clear_sensitive_ui()
        if self.created_result is not None:
            self._auth.lock(self.created_result.session)
            self.created_result = None
        super().reject()

    def _on_finish(self) -> None:
        self.rec_key_edit.clear()
        self.accept()
