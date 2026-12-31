"""Recovery Key unlock and mandatory Master Password reset dialog."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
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

from sap.apps.vault.application import AuthService, ClipboardService, UnlockedSession
from sap.apps.vault.core.password import analyze_password_strength
from sap.presentation.components import PasswordField, StrengthMeter
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon
from sap.presentation.workers import WorkerRunnable, map_error_to_i18n_key, run_in_background


class RecoveryDialog(QDialog):
    """Recovers vault access using a 32-char Recovery Key and sets a new Master Password."""

    drained = Signal()

    @property
    def worker_pending(self) -> bool:
        return self._worker is not None

    def __init__(
        self,
        translator: Translator,
        auth_service: AuthService,
        clipboard_service: ClipboardService,
        initial_vault_path: str = "",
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
        self.recovered_session: UnlockedSession | None = None

        self.setMinimumSize(520, 400)
        self.resize(600, 480)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        self.stack = QStackedWidget(self)
        root.addWidget(self.stack)

        # Page 0: Verify Recovery Key
        self.verify_page = QWidget(self.stack)
        v_outer = QVBoxLayout(self.verify_page)
        v_outer.setContentsMargins(0, 0, 0, 0)
        v_outer.setSpacing(12)
        v_scroll = QScrollArea(self.verify_page)
        v_scroll.setWidgetResizable(True)
        v_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        v_scroll.setFrameShape(QFrame.Shape.NoFrame)
        v_host = QWidget(v_scroll)
        v_form = QFormLayout(v_host)
        v_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        v_form.setContentsMargins(2, 2, 6, 2)
        v_form.setHorizontalSpacing(14)
        v_form.setVerticalSpacing(10)

        path_box = QWidget(v_host)
        path_box.setObjectName("TransparentRow")
        path_row = QHBoxLayout(path_box)
        path_row.setContentsMargins(0, 0, 0, 0)
        path_row.setSpacing(8)
        self.vault_edit = QLineEdit(initial_vault_path, path_box)
        self.browse_btn = QPushButton(path_box)
        self.browse_btn.setIcon(themed_icon("folder", theme_name, size=16))
        self.browse_btn.setIconSize(QSize(16, 16))
        self.browse_btn.setMinimumHeight(34)
        path_row.addWidget(self.vault_edit, stretch=1)
        path_row.addWidget(self.browse_btn)

        self.recovery_edit = QLineEdit(v_host)
        self.verify_status = QLabel(v_host)
        self.verify_status.setObjectName("MutedLabel")
        self.verify_status.setWordWrap(True)

        self.vault_lbl = QLabel(v_host)
        self.key_lbl = QLabel(v_host)
        v_form.addRow(self.vault_lbl, path_box)
        v_form.addRow(self.key_lbl, self.recovery_edit)
        v_form.addRow("", self.verify_status)
        v_scroll.setWidget(v_host)
        v_outer.addWidget(v_scroll, stretch=1)

        v_btns = QHBoxLayout()
        v_btns.setSpacing(10)
        v_btns.addStretch()
        self.cancel_btn = QPushButton(self.verify_page)
        self.cancel_btn.setIcon(themed_icon("x", theme_name, size=16))
        self.cancel_btn.setIconSize(QSize(16, 16))
        self.cancel_btn.setMinimumHeight(36)
        self.verify_btn = QPushButton(self.verify_page)
        self.verify_btn.setObjectName("PrimaryButton")
        self.verify_btn.setIcon(themed_icon("key", theme_name, on_accent=True, size=16))
        self.verify_btn.setIconSize(QSize(16, 16))
        self.verify_btn.setMinimumHeight(36)
        v_btns.addWidget(self.cancel_btn)
        v_btns.addWidget(self.verify_btn)
        v_outer.addLayout(v_btns)

        # Page 1: Reset Master Password
        self.reset_page = QWidget(self.stack)
        r_outer = QVBoxLayout(self.reset_page)
        r_outer.setContentsMargins(0, 0, 0, 0)
        r_outer.setSpacing(12)
        r_scroll = QScrollArea(self.reset_page)
        r_scroll.setWidgetResizable(True)
        r_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        r_scroll.setFrameShape(QFrame.Shape.NoFrame)
        r_host = QWidget(r_scroll)
        r_form = QFormLayout(r_host)
        r_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        r_form.setContentsMargins(2, 2, 6, 2)
        r_form.setHorizontalSpacing(14)
        r_form.setVerticalSpacing(10)

        self.new_pw_field = PasswordField(translator, theme_name=theme_name, parent=r_host)
        self.confirm_pw_field = PasswordField(translator, theme_name=theme_name, parent=r_host)
        self.strength_meter = StrengthMeter(translator, theme_name=theme_name, parent=r_host)
        self.ack_score2_chk = QCheckBox(r_host)
        self.ack_score2_chk.hide()
        self.rotate_dek_chk = QCheckBox(r_host)
        self.rotate_dek_chk.setChecked(True)
        self.reset_status = QLabel(r_host)
        self.reset_status.setObjectName("MutedLabel")
        self.reset_status.setWordWrap(True)

        self.new_pw_lbl = QLabel(r_host)
        self.confirm_pw_lbl = QLabel(r_host)
        r_form.addRow(self.new_pw_lbl, self.new_pw_field)
        r_form.addRow("", self.strength_meter)
        r_form.addRow("", self.ack_score2_chk)
        r_form.addRow(self.confirm_pw_lbl, self.confirm_pw_field)
        r_form.addRow("", self.rotate_dek_chk)
        r_form.addRow("", self.reset_status)
        r_scroll.setWidget(r_host)
        r_outer.addWidget(r_scroll, stretch=1)

        r_btns = QHBoxLayout()
        r_btns.addStretch()
        self.apply_btn = QPushButton(self.reset_page)
        self.apply_btn.setObjectName("PrimaryButton")
        self.apply_btn.setIcon(themed_icon("check", theme_name, on_accent=True, size=16))
        self.apply_btn.setIconSize(QSize(16, 16))
        self.apply_btn.setMinimumHeight(36)
        r_btns.addWidget(self.apply_btn)
        r_outer.addLayout(r_btns)

        self.stack.addWidget(self.verify_page)
        self.stack.addWidget(self.reset_page)

        # Page 2: One-time New Recovery Key Display after DEK rotation
        self.new_recovery_page = QWidget(self.stack)
        nr_outer = QVBoxLayout(self.new_recovery_page)
        nr_outer.setContentsMargins(0, 0, 0, 0)
        nr_outer.setSpacing(12)
        nr_scroll = QScrollArea(self.new_recovery_page)
        nr_scroll.setWidgetResizable(True)
        nr_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        nr_scroll.setFrameShape(QFrame.Shape.NoFrame)
        nr_host = QWidget(nr_scroll)
        nr_layout = QVBoxLayout(nr_host)
        nr_layout.setContentsMargins(2, 2, 4, 2)
        nr_layout.setSpacing(12)

        self.new_rec_warning_lbl = QLabel(nr_host)
        self.new_rec_warning_lbl.setObjectName("DangerBanner")
        self.new_rec_warning_lbl.setWordWrap(True)

        self.new_rec_key_edit = QLineEdit(nr_host)
        self.new_rec_key_edit.setReadOnly(True)
        self.copy_new_rec_btn = QPushButton(nr_host)
        self.copy_new_rec_btn.setIcon(themed_icon("copy", theme_name, size=16))
        self.copy_new_rec_btn.setIconSize(QSize(16, 16))
        self.copy_new_rec_btn.setMinimumHeight(34)
        self.new_rec_ack_chk = QCheckBox(nr_host)
        self.finish_new_rec_btn = QPushButton(self.new_recovery_page)
        self.finish_new_rec_btn.setObjectName("PrimaryButton")
        self.finish_new_rec_btn.setIcon(themed_icon("check", theme_name, on_accent=True, size=16))
        self.finish_new_rec_btn.setIconSize(QSize(16, 16))
        self.finish_new_rec_btn.setMinimumHeight(38)
        self.finish_new_rec_btn.setEnabled(False)

        nr_row = QHBoxLayout()
        nr_row.setSpacing(8)
        nr_row.addWidget(self.new_rec_key_edit, stretch=1)
        nr_row.addWidget(self.copy_new_rec_btn)

        nr_layout.addWidget(self.new_rec_warning_lbl)
        nr_layout.addLayout(nr_row)
        nr_layout.addWidget(self.new_rec_ack_chk)
        nr_layout.addStretch()
        nr_scroll.setWidget(nr_host)
        nr_outer.addWidget(nr_scroll, stretch=1)
        nr_outer.addWidget(self.finish_new_rec_btn)
        self.stack.addWidget(self.new_recovery_page)

        self.browse_btn.clicked.connect(self._choose_vault)
        self.cancel_btn.clicked.connect(self._on_cancel)
        self.verify_btn.clicked.connect(self._on_verify)
        self.new_pw_field.text_changed.connect(self._on_new_pw_changed)
        self.apply_btn.clicked.connect(self._on_apply_reset)
        self.copy_new_rec_btn.clicked.connect(self._copy_new_recovery_key)
        self.new_rec_ack_chk.toggled.connect(self.finish_new_rec_btn.setEnabled)
        self.finish_new_rec_btn.clicked.connect(self._on_finish_new_recovery)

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
        self.new_rec_warning_lbl.setText(t("create_vault.recovery_warning"))
        self.copy_new_rec_btn.setText(t("app.copy"))
        self.new_rec_ack_chk.setText(t("create_vault.recovery_ack"))
        self.finish_new_rec_btn.setText(t("create_vault.finish_btn"))

    def _choose_vault(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            self._translator.t("unlock.select_vault_title"),
            "",
            self._translator.t("unlock.select_vault_filter"),
        )
        if selected:
            self.vault_edit.setText(selected)

    def clear_sensitive_ui(self) -> None:
        """Clear entered keys and passwords when canceling or closing."""
        self.recovery_edit.clear()
        self.new_pw_field.clear_secret()
        self.confirm_pw_field.clear_secret()
        self.new_rec_key_edit.clear()

    def _on_cancel(self) -> None:
        self.reject()

    def reject(self) -> None:
        """Clear sensitive inputs and lock uncompleted recovered session before rejecting."""
        self._cancelled = True
        self.clear_sensitive_ui()
        if self.recovered_session is not None:
            self._auth.lock(self.recovered_session)
            self.recovered_session = None
        super().reject()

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
        self._worker = None
        if self._cancelled:
            if isinstance(result, UnlockedSession):
                self._auth.lock(result)
            self.drained.emit()
            return
        self.verify_btn.setEnabled(True)
        self.verify_status.clear()
        self.recovery_edit.clear()
        if isinstance(result, UnlockedSession):
            self.recovered_session = result
            self.stack.setCurrentIndex(1)

    def _on_verify_error(self, exc: Exception) -> None:
        self._worker = None
        if self._cancelled:
            self.drained.emit()
            return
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
        self._worker = None
        if self._cancelled:
            self.drained.emit()
            return
        self.apply_btn.setEnabled(True)
        self.reset_status.clear()
        self.new_pw_field.clear_secret()
        self.confirm_pw_field.clear_secret()
        if isinstance(new_recovery_key, str) and new_recovery_key:
            self.new_rec_key_edit.setText(new_recovery_key)
            self.new_rec_ack_chk.setChecked(False)
            self.finish_new_rec_btn.setEnabled(False)
            self.stack.setCurrentIndex(2)
            return
        QMessageBox.information(
            self,
            self._translator.t("recovery.title"),
            self._translator.t("recovery.success"),
        )
        self.accept()

    def _copy_new_recovery_key(self) -> None:
        key = self.new_rec_key_edit.text()
        if self._on_copy_secret is not None:
            self._on_copy_secret(key)
        else:
            self._clipboard.copy_secret(key)

    def _on_finish_new_recovery(self) -> None:
        self.new_rec_key_edit.clear()
        self.accept()

    def _on_reset_error(self, exc: Exception) -> None:
        self._worker = None
        if self._cancelled:
            self.drained.emit()
            return
        self.apply_btn.setEnabled(True)
        self.reset_status.clear()
        QMessageBox.critical(
            self,
            self._translator.t("errors.title"),
            self._translator.t(map_error_to_i18n_key(exc)),
        )
