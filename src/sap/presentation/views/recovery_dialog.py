"""Recovery Key unlock and mandatory Master Password reset dialog."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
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

from sap.application import AuthService, ClipboardService, UnlockedSession
from sap.core.password import analyze_password_strength
from sap.presentation.components import PasswordField, StrengthMeter
from sap.presentation.i18n import Translator
from sap.presentation.workers import WorkerRunnable, map_error_to_i18n_key, run_in_background


class RecoveryDialog(QDialog):
    """Recovers vault access using a 32-char Recovery Key and sets a new Master Password."""

    def __init__(
        self,
        translator: Translator,
        auth_service: AuthService,
        clipboard_service: ClipboardService,
        initial_vault_path: str = "",
        theme_name: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._auth = auth_service
        self._clipboard = clipboard_service
        self._worker: WorkerRunnable | None = None
        self.recovered_session: UnlockedSession | None = None

        self.setMinimumWidth(520)
        root = QVBoxLayout(self)
        self.stack = QStackedWidget(self)
        root.addWidget(self.stack)

        # Page 0: Verify Recovery Key
        self.verify_page = QWidget(self.stack)
        v_form = QFormLayout(self.verify_page)
        path_row = QHBoxLayout()
        self.vault_edit = QLineEdit(initial_vault_path, self.verify_page)
        self.browse_btn = QPushButton(self.verify_page)
        path_row.addWidget(self.vault_edit, stretch=1)
        path_row.addWidget(self.browse_btn)
        path_box = QWidget(self.verify_page)
        path_box.setLayout(path_row)

        self.recovery_edit = QLineEdit(self.verify_page)
        self.verify_status = QLabel(self.verify_page)
        self.verify_status.setObjectName("MutedLabel")

        self.vault_lbl = QLabel(self.verify_page)
        self.key_lbl = QLabel(self.verify_page)
        v_form.addRow(self.vault_lbl, path_box)
        v_form.addRow(self.key_lbl, self.recovery_edit)
        v_form.addRow("", self.verify_status)

        v_btns = QHBoxLayout()
        v_btns.addStretch()
        self.cancel_btn = QPushButton(self.verify_page)
        self.verify_btn = QPushButton(self.verify_page)
        self.verify_btn.setObjectName("PrimaryButton")
        v_btns.addWidget(self.cancel_btn)
        v_btns.addWidget(self.verify_btn)
        v_form.addRow(v_btns)

        # Page 1: Reset Master Password
        self.reset_page = QWidget(self.stack)
        r_form = QFormLayout(self.reset_page)
        self.new_pw_field = PasswordField(translator, parent=self.reset_page)
        self.confirm_pw_field = PasswordField(translator, parent=self.reset_page)
        self.strength_meter = StrengthMeter(
            translator, theme_name=theme_name, parent=self.reset_page
        )
        self.ack_score2_chk = QCheckBox(self.reset_page)
        self.ack_score2_chk.hide()
        self.rotate_dek_chk = QCheckBox(self.reset_page)
        self.rotate_dek_chk.setChecked(True)
        self.reset_status = QLabel(self.reset_page)
        self.reset_status.setObjectName("MutedLabel")

        self.new_pw_lbl = QLabel(self.reset_page)
        self.confirm_pw_lbl = QLabel(self.reset_page)
        r_form.addRow(self.new_pw_lbl, self.new_pw_field)
        r_form.addRow("", self.strength_meter)
        r_form.addRow("", self.ack_score2_chk)
        r_form.addRow(self.confirm_pw_lbl, self.confirm_pw_field)
        r_form.addRow("", self.rotate_dek_chk)
        r_form.addRow("", self.reset_status)

        r_btns = QHBoxLayout()
        r_btns.addStretch()
        self.apply_btn = QPushButton(self.reset_page)
        self.apply_btn.setObjectName("PrimaryButton")
        r_btns.addWidget(self.apply_btn)
        r_form.addRow(r_btns)

        self.stack.addWidget(self.verify_page)
        self.stack.addWidget(self.reset_page)

        self.browse_btn.clicked.connect(self._choose_vault)
        self.cancel_btn.clicked.connect(self._on_cancel)
        self.verify_btn.clicked.connect(self._on_verify)
        self.new_pw_field.text_changed.connect(self._on_new_pw_changed)
        self.apply_btn.clicked.connect(self._on_apply_reset)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Refresh UI strings."""
        t = self._translator.t
        self.setWindowTitle(t("recovery.title"))
        self.vault_lbl.setText(t("recovery.vault_label"))
        self.browse_btn.setText(t("app.browse"))
        self.key_lbl.setText(t("recovery.key_label"))
        self.recovery_edit.setPlaceholderText(t("recovery.key_placeholder"))
        self.cancel_btn.setText(t("app.cancel"))
        self.verify_btn.setText(t("recovery.verify_btn"))
        self.new_pw_lbl.setText(t("recovery.new_pw_label"))
        self.confirm_pw_lbl.setText(t("recovery.confirm_pw_label"))
        self.ack_score2_chk.setText(t("create_vault.ack_score2"))
        self.rotate_dek_chk.setText(t("recovery.rotate_dek"))
        self.apply_btn.setText(t("recovery.apply_btn"))

    def _choose_vault(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            self._translator.t("unlock.select_vault_title"),
            "",
            self._translator.t("unlock.select_vault_filter"),
        )
        if selected:
            self.vault_edit.setText(selected)

    def _on_cancel(self) -> None:
        if self.recovered_session is not None:
            self._auth.lock(self.recovered_session)
            self.recovered_session = None
        self.reject()

    def _on_verify(self) -> None:
        vault_path = Path(self.vault_edit.text().strip())
        if not vault_path.is_file():
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("unlock.missing_vault_path"),
            )
            return
        self.verify_btn.setEnabled(False)
        self.verify_status.setText(self._translator.t("app.loading"))
        self._worker = run_in_background(
            self._auth.unlock_with_recovery_key,
            vault_path,
            self.recovery_edit.text(),
            on_success=self._on_verified,
            on_error=self._on_verify_error,
        )

    def _on_verified(self, result: object) -> None:
        self.verify_btn.setEnabled(True)
        self.verify_status.clear()
        self.recovery_edit.clear()
        if isinstance(result, UnlockedSession):
            self.recovered_session = result
            self.stack.setCurrentIndex(1)

    def _on_verify_error(self, exc: Exception) -> None:
        self.verify_btn.setEnabled(True)
        self.verify_status.clear()
        QMessageBox.critical(
            self,
            self._translator.t("errors.title"),
            self._translator.t(map_error_to_i18n_key(exc)),
        )

    def _on_new_pw_changed(self, password: str) -> None:
        report = analyze_password_strength(password)
        self.strength_meter.update_report(report)
        if report.requires_warning_ack:
            self.ack_score2_chk.show()
        else:
            self.ack_score2_chk.setChecked(False)
            self.ack_score2_chk.hide()

    def _on_apply_reset(self) -> None:
        if self.recovered_session is None:
            return
        pw = self.new_pw_field.text()
        if pw != self.confirm_pw_field.text():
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

        self.apply_btn.setEnabled(False)
        self.reset_status.setText(self._translator.t("app.loading"))
        self._worker = run_in_background(
            self._auth.reset_password_after_recovery,
            self.recovered_session,
            pw,
            allow_score_2=self.ack_score2_chk.isChecked(),
            rotate_dek=self.rotate_dek_chk.isChecked(),
            on_success=self._on_reset_done,
            on_error=self._on_reset_error,
        )

    def _on_reset_done(self, new_recovery_key: object) -> None:
        self.apply_btn.setEnabled(True)
        self.reset_status.clear()
        self.new_pw_field.clear_secret()
        self.confirm_pw_field.clear_secret()
        if isinstance(new_recovery_key, str) and new_recovery_key:
            self._clipboard.copy_secret(new_recovery_key)
            QMessageBox.information(
                self,
                self._translator.t("recovery.new_recovery_title"),
                f"{self._translator.t('create_vault.recovery_warning')}\n\n{new_recovery_key}",
            )
        else:
            QMessageBox.information(
                self,
                self._translator.t("recovery.title"),
                self._translator.t("recovery.success"),
            )
        self.accept()

    def _on_reset_error(self, exc: Exception) -> None:
        self.apply_btn.setEnabled(True)
        self.reset_status.clear()
        QMessageBox.critical(
            self,
            self._translator.t("errors.title"),
            self._translator.t(map_error_to_i18n_key(exc)),
        )
