"""Create Vault wizard dialog with Master Password policy & one-time Recovery Key display."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from sap.application import AuthService, ClipboardService, CreateVaultResult, default_vaults_dir
from sap.core.models import CipherAlgorithm
from sap.core.password import analyze_password_strength
from sap.presentation.components import PasswordField, StrengthMeter
from sap.presentation.i18n import Translator
from sap.presentation.workers import WorkerRunnable, map_error_to_i18n_key, run_in_background


class CreateVaultDialog(QDialog):
    """Non-blocking vault creation dialog with mandatory Recovery Key confirmation."""

    def __init__(
        self,
        translator: Translator,
        auth_service: AuthService,
        clipboard_service: ClipboardService,
        theme_name: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._auth = auth_service
        self._clipboard = clipboard_service
        self._worker: WorkerRunnable | None = None
        self.created_result: CreateVaultResult | None = None

        self.setMinimumWidth(520)
        root = QVBoxLayout(self)
        self.stack = QStackedWidget(self)
        root.addWidget(self.stack)

        # Page 0: Creation inputs
        self.form_page = QWidget(self.stack)
        form = QFormLayout(self.form_page)

        self.name_edit = QLineEdit("personal", self.form_page)
        folder_row = QHBoxLayout()
        self.folder_edit = QLineEdit(str(default_vaults_dir()), self.form_page)
        self.browse_btn = QPushButton(self.form_page)
        folder_row.addWidget(self.folder_edit, stretch=1)
        folder_row.addWidget(self.browse_btn)
        folder_container = QWidget(self.form_page)
        folder_container.setLayout(folder_row)

        self.cipher_combo = QComboBox(self.form_page)
        self.cipher_combo.addItem("AES-256-GCM (Recommended)", CipherAlgorithm.AES_256_GCM)
        self.cipher_combo.addItem("ChaCha20-Poly1305", CipherAlgorithm.CHACHA20_POLY1305)

        self.pw_field = PasswordField(translator, parent=self.form_page)
        self.confirm_field = PasswordField(translator, parent=self.form_page)
        self.strength_meter = StrengthMeter(
            translator, theme_name=theme_name, parent=self.form_page
        )
        self.ack_score2_chk = QCheckBox(self.form_page)
        self.ack_score2_chk.hide()

        self.name_lbl = QLabel(self.form_page)
        self.folder_lbl = QLabel(self.form_page)
        self.cipher_lbl = QLabel(self.form_page)
        self.pw_lbl = QLabel(self.form_page)
        self.confirm_lbl = QLabel(self.form_page)
        self.status_lbl = QLabel(self.form_page)
        self.status_lbl.setObjectName("MutedLabel")

        form.addRow(self.name_lbl, self.name_edit)
        form.addRow(self.folder_lbl, folder_container)
        form.addRow(self.cipher_lbl, self.cipher_combo)
        form.addRow(self.pw_lbl, self.pw_field)
        form.addRow("", self.strength_meter)
        form.addRow("", self.ack_score2_chk)
        form.addRow(self.confirm_lbl, self.confirm_field)
        form.addRow("", self.status_lbl)

        form_btns = QHBoxLayout()
        form_btns.addStretch()
        self.cancel_btn = QPushButton(self.form_page)
        self.submit_btn = QPushButton(self.form_page)
        self.submit_btn.setObjectName("PrimaryButton")
        form_btns.addWidget(self.cancel_btn)
        form_btns.addWidget(self.submit_btn)
        form.addRow(form_btns)

        # Page 1: One-time Recovery Key Display
        self.recovery_page = QWidget(self.stack)
        rec_layout = QVBoxLayout(self.recovery_page)
        self.rec_warning_lbl = QLabel(self.recovery_page)
        self.rec_warning_lbl.setObjectName("DangerBanner")
        self.rec_warning_lbl.setWordWrap(True)

        self.rec_key_edit = QLineEdit(self.recovery_page)
        self.rec_key_edit.setReadOnly(True)
        self.copy_rec_btn = QPushButton(self.recovery_page)
        self.rec_ack_chk = QCheckBox(self.recovery_page)
        self.finish_btn = QPushButton(self.recovery_page)
        self.finish_btn.setObjectName("PrimaryButton")
        self.finish_btn.setEnabled(False)

        rec_row = QHBoxLayout()
        rec_row.addWidget(self.rec_key_edit, stretch=1)
        rec_row.addWidget(self.copy_rec_btn)

        rec_layout.addWidget(self.rec_warning_lbl)
        rec_layout.addLayout(rec_row)
        rec_layout.addWidget(self.rec_ack_chk)
        rec_layout.addStretch()
        rec_layout.addWidget(self.finish_btn)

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
            cipher_data if isinstance(cipher_data, CipherAlgorithm) else CipherAlgorithm.AES_256_GCM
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
        self._set_busy(False)
        self.pw_field.clear_secret()
        self.confirm_field.clear_secret()
        if isinstance(result, CreateVaultResult):
            self.created_result = result
            self.rec_key_edit.setText(result.recovery_key)
            self.stack.setCurrentIndex(1)
            self.retranslate_ui()

    def _on_error(self, exc: Exception) -> None:
        self._set_busy(False)
        QMessageBox.critical(
            self,
            self._translator.t("errors.title"),
            self._translator.t(map_error_to_i18n_key(exc)),
        )

    def _copy_recovery_key(self) -> None:
        self._clipboard.copy_secret(self.rec_key_edit.text())

    def _on_finish(self) -> None:
        self.rec_key_edit.clear()
        self.accept()
