"""Settings dialog for appearance, timers, crypto agility, password update, and backups."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from sap.application import (
    AppSettings,
    AuthService,
    BackupService,
    SettingsService,
    UnlockedSession,
)
from sap.core.interfaces import QuickUnlockPort
from sap.core.models import CipherAlgorithm
from sap.core.password import analyze_password_strength
from sap.presentation.components import PasswordField, StrengthMeter
from sap.presentation.i18n import Translator
from sap.presentation.workers import WorkerRunnable, map_error_to_i18n_key, run_in_background


class SettingsDialog(QDialog):
    """Configures theme, language, timers, cipher algorithm, Master Password, and exports."""

    settings_applied = Signal(object)
    vault_mutated = Signal()

    def __init__(
        self,
        translator: Translator,
        settings_service: SettingsService,
        current_settings: AppSettings,
        auth_service: AuthService,
        backup_service: BackupService,
        session: UnlockedSession | None = None,
        quick_unlock: QuickUnlockPort | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._settings_svc = settings_service
        self._settings = current_settings
        self._auth = auth_service
        self._backup = backup_service
        self._session = session
        self._quick_unlock = quick_unlock
        self._worker: WorkerRunnable | None = None

        self.setMinimumWidth(560)
        root = QVBoxLayout(self)
        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs)

        # Tab 0: Appearance & Locking
        self.general_tab = QWidget(self.tabs)
        g_form = QFormLayout(self.general_tab)
        self.lang_combo = QComboBox(self.general_tab)
        self.lang_combo.addItem("Tiếng Việt", "vi")
        self.lang_combo.addItem("English", "en")
        self.lang_combo.setCurrentIndex(0 if current_settings.language == "vi" else 1)

        self.theme_combo = QComboBox(self.general_tab)
        self.theme_combo.addItem("", "dark")
        self.theme_combo.addItem("", "light")
        self.theme_combo.setCurrentIndex(0 if current_settings.theme == "dark" else 1)

        self.auto_lock_spin = QSpinBox(self.general_tab)
        self.auto_lock_spin.setRange(1, 30)
        self.auto_lock_spin.setValue(current_settings.auto_lock_minutes)

        self.clip_clear_spin = QSpinBox(self.general_tab)
        self.clip_clear_spin.setRange(10, 60)
        self.clip_clear_spin.setValue(current_settings.clipboard_clear_seconds)

        self.lock_min_chk = QCheckBox(self.general_tab)
        self.lock_min_chk.setChecked(current_settings.lock_on_minimize)

        self.lang_lbl = QLabel(self.general_tab)
        self.theme_lbl = QLabel(self.general_tab)
        self.auto_lock_lbl = QLabel(self.general_tab)
        self.clip_clear_lbl = QLabel(self.general_tab)

        g_form.addRow(self.lang_lbl, self.lang_combo)
        g_form.addRow(self.theme_lbl, self.theme_combo)
        g_form.addRow(self.auto_lock_lbl, self.auto_lock_spin)
        g_form.addRow(self.clip_clear_lbl, self.clip_clear_spin)
        g_form.addRow("", self.lock_min_chk)

        # Tab 1: Cryptography & Backup
        self.sec_tab = QWidget(self.tabs)
        sec_layout = QVBoxLayout(self.sec_tab)

        cipher_row = QHBoxLayout()
        self.cipher_lbl = QLabel(self.sec_tab)
        self.cipher_combo = QComboBox(self.sec_tab)
        self.cipher_combo.addItem("AES-256-GCM", CipherAlgorithm.AES_256_GCM)
        self.cipher_combo.addItem("ChaCha20-Poly1305", CipherAlgorithm.CHACHA20_POLY1305)
        self.reencrypt_btn = QPushButton(self.sec_tab)
        cipher_row.addWidget(self.cipher_lbl)
        cipher_row.addWidget(self.cipher_combo)
        cipher_row.addWidget(self.reencrypt_btn)
        sec_layout.addLayout(cipher_row)

        # Change Master Password Group
        self.pw_group = QGroupBox(self.sec_tab)
        pw_form = QFormLayout(self.pw_group)
        self.cur_pw_field = PasswordField(translator, parent=self.pw_group)
        self.new_pw_field = PasswordField(translator, parent=self.pw_group)
        self.pw_meter = StrengthMeter(
            translator, theme_name=current_settings.theme, parent=self.pw_group
        )
        self.rotate_dek_chk = QCheckBox(self.pw_group)
        self.change_pw_btn = QPushButton(self.pw_group)
        self.cur_pw_lbl = QLabel(self.pw_group)
        self.new_pw_lbl = QLabel(self.pw_group)
        pw_form.addRow(self.cur_pw_lbl, self.cur_pw_field)
        pw_form.addRow(self.new_pw_lbl, self.new_pw_field)
        pw_form.addRow("", self.pw_meter)
        pw_form.addRow("", self.rotate_dek_chk)
        pw_form.addRow("", self.change_pw_btn)
        sec_layout.addWidget(self.pw_group)

        # Backup & Export Group
        self.backup_group = QGroupBox(self.sec_tab)
        b_layout = QHBoxLayout(self.backup_group)
        self.export_vault_btn = QPushButton(self.backup_group)
        self.export_excel_btn = QPushButton(self.backup_group)
        self.export_excel_btn.setObjectName("DangerButton")
        b_layout.addWidget(self.export_vault_btn)
        b_layout.addWidget(self.export_excel_btn)
        sec_layout.addWidget(self.backup_group)

        # Quick Unlock (Windows DPAPI) Group
        self.quick_group = QGroupBox(self.sec_tab)
        q_layout = QHBoxLayout(self.quick_group)
        self.enable_quick_btn = QPushButton(self.quick_group)
        self.disable_quick_btn = QPushButton(self.quick_group)
        q_layout.addWidget(self.enable_quick_btn)
        q_layout.addWidget(self.disable_quick_btn)
        sec_layout.addWidget(self.quick_group)
        self.quick_group.setVisible(quick_unlock is not None and quick_unlock.is_available())

        self.status_lbl = QLabel(self.sec_tab)
        self.status_lbl.setObjectName("MutedLabel")
        sec_layout.addWidget(self.status_lbl)

        self.tabs.addTab(self.general_tab, "")
        self.tabs.addTab(self.sec_tab, "")

        # Bottom buttons
        bottom = QHBoxLayout()
        bottom.addStretch()
        self.close_btn = QPushButton(self)
        self.save_btn = QPushButton(self)
        self.save_btn.setObjectName("PrimaryButton")
        bottom.addWidget(self.close_btn)
        bottom.addWidget(self.save_btn)
        root.addLayout(bottom)

        if session is None:
            self.sec_tab.setEnabled(False)
        else:
            idx = self.cipher_combo.findData(session.meta.default_cipher_id)
            if idx >= 0:
                self.cipher_combo.setCurrentIndex(idx)

        self.new_pw_field.text_changed.connect(self.pw_meter.update_for_password)
        self.reencrypt_btn.clicked.connect(self._on_reencrypt_all)
        self.change_pw_btn.clicked.connect(self._on_change_password)
        self.export_vault_btn.clicked.connect(self._on_export_vault)
        self.export_excel_btn.clicked.connect(self._on_export_excel)
        self.enable_quick_btn.clicked.connect(self._on_enable_quick_unlock)
        self.disable_quick_btn.clicked.connect(self._on_disable_quick_unlock)
        self.save_btn.clicked.connect(self._on_save_general)
        self.close_btn.clicked.connect(self.reject)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Update localized UI text."""
        t = self._translator.t
        self.setWindowTitle(t("settings.title"))
        self.tabs.setTabText(0, t("settings.tab_general"))
        self.tabs.setTabText(1, t("settings.tab_security"))
        self.lang_lbl.setText(t("settings.language_label"))
        self.theme_lbl.setText(t("settings.theme_label"))
        self.theme_combo.setItemText(0, t("settings.theme_dark"))
        self.theme_combo.setItemText(1, t("settings.theme_light"))
        self.auto_lock_lbl.setText(t("settings.auto_lock_label"))
        self.clip_clear_lbl.setText(t("settings.clipboard_clear_label"))
        self.lock_min_chk.setText(t("settings.lock_on_minimize"))
        self.cipher_lbl.setText(t("settings.cipher_label"))
        self.reencrypt_btn.setText(t("settings.reencrypt_all_btn"))
        self.pw_group.setTitle(t("settings.change_pw_group"))
        self.cur_pw_lbl.setText(t("settings.current_pw_label"))
        self.new_pw_lbl.setText(t("settings.new_pw_label"))
        self.rotate_dek_chk.setText(t("settings.rotate_dek_check"))
        self.change_pw_btn.setText(t("settings.change_pw_btn"))
        self.backup_group.setTitle(t("settings.backup_group"))
        self.export_vault_btn.setText(t("settings.export_vault_btn"))
        self.export_excel_btn.setText(t("settings.export_excel_btn"))
        self.quick_group.setTitle(t("settings.quick_unlock_group"))
        self.enable_quick_btn.setText(t("settings.enable_quick_unlock_btn"))
        self.disable_quick_btn.setText(t("settings.disable_quick_unlock_btn"))
        self.close_btn.setText(t("app.close"))
        self.save_btn.setText(t("app.save"))

    def _set_busy(self, busy: bool) -> None:
        self.sec_tab.setEnabled(not busy and self._session is not None)
        self.save_btn.setEnabled(not busy)
        self.status_lbl.setText(self._translator.t("app.loading") if busy else "")

    def _on_save_general(self) -> None:
        updated = AppSettings(
            language=str(self.lang_combo.currentData()),
            theme=str(self.theme_combo.currentData()),
            recent_vaults=list(self._settings.recent_vaults),
            auto_lock_minutes=self.auto_lock_spin.value(),
            clipboard_clear_seconds=self.clip_clear_spin.value(),
            lock_on_minimize=self.lock_min_chk.isChecked(),
        )
        self._settings = updated
        self._settings_svc.save(updated)
        if self._session is not None:
            cipher = self.cipher_combo.currentData()
            if (
                isinstance(cipher, CipherAlgorithm)
                and cipher is not self._session.meta.default_cipher_id
            ):
                self._auth.switch_default_cipher(self._session, cipher, reencrypt_all=False)
                self.vault_mutated.emit()
        self.settings_applied.emit(updated)
        self.accept()

    def _on_reencrypt_all(self) -> None:
        if self._session is None:
            return
        cipher = self.cipher_combo.currentData()
        if not isinstance(cipher, CipherAlgorithm):
            return
        self._set_busy(True)
        self._worker = run_in_background(
            self._auth.switch_default_cipher,
            self._session,
            cipher,
            reencrypt_all=True,
            on_success=self._on_reencrypt_done,
            on_error=self._on_worker_error,
        )

    def _on_reencrypt_done(self, _: object) -> None:
        self._set_busy(False)
        self.vault_mutated.emit()
        QMessageBox.information(
            self,
            self._translator.t("settings.title"),
            self._translator.t("settings.reencrypt_done"),
        )

    def _on_change_password(self) -> None:
        if self._session is None:
            return
        cur_pw = self.cur_pw_field.text()
        new_pw = self.new_pw_field.text()
        report = analyze_password_strength(new_pw)
        if not report.meets_master_policy:
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("errors.weak_password"),
            )
            return

        allow_score_2 = False
        if report.requires_warning_ack:
            answer = QMessageBox.question(
                self,
                self._translator.t("settings.change_pw_group"),
                self._translator.t("create_vault.ack_score2"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            allow_score_2 = True

        self._set_busy(True)
        self._worker = run_in_background(
            self._auth.change_master_password,
            self._session,
            cur_pw,
            new_pw,
            allow_score_2=allow_score_2,
            rotate_dek=self.rotate_dek_chk.isChecked(),
            on_success=self._on_pw_changed,
            on_error=self._on_worker_error,
        )

    def _on_pw_changed(self, new_recovery: object) -> None:
        self._set_busy(False)
        self.cur_pw_field.clear_secret()
        self.new_pw_field.clear_secret()
        self.vault_mutated.emit()
        msg = self._translator.t("settings.change_pw_done")
        if isinstance(new_recovery, str) and new_recovery:
            msg = f"{msg}\n\n{self._translator.t('recovery.new_recovery_title')}:\n{new_recovery}"
        QMessageBox.information(self, self._translator.t("settings.title"), msg)

    def _on_export_vault(self) -> None:
        if self._session is None:
            return
        dest, _ = QFileDialog.getSaveFileName(
            self,
            self._translator.t("settings.export_vault_btn"),
            "sap_backup.vault",
            self._translator.t("unlock.select_vault_filter"),
        )
        if not dest:
            return
        self._set_busy(True)
        self._worker = run_in_background(
            self._backup.export_encrypted_vault,
            Path(dest),
            on_success=lambda _: self._notify_export_done("settings.export_vault_done"),
            on_error=self._on_worker_error,
        )

    def _on_export_excel(self) -> None:
        if self._session is None:
            return
        t = self._translator.t
        warn_box = QMessageBox(self)
        warn_box.setIcon(QMessageBox.Icon.Warning)
        warn_box.setWindowTitle(t("export.excel_warning_title"))
        warn_box.setText(t("export.excel_warning_body"))
        warn_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        warn_box.setDefaultButton(QMessageBox.StandardButton.No)
        if warn_box.exec() != QMessageBox.StandardButton.Yes:
            return

        master_pw, ok_master = QInputDialog.getText(
            self,
            t("export.excel_warning_title"),
            t("export.reauth_prompt"),
            QLineEdit.EchoMode.Password,
        )
        if not ok_master or not master_pw:
            return

        export_pw, ok_export = QInputDialog.getText(
            self,
            t("export.excel_warning_title"),
            t("export.export_pw_prompt"),
            QLineEdit.EchoMode.Password,
        )
        if not ok_export or not export_pw:
            return

        dest, _ = QFileDialog.getSaveFileName(
            self,
            t("settings.export_excel_btn"),
            "sap_export.xlsx",
            "Excel (*.xlsx)",
        )
        if not dest:
            return

        self._set_busy(True)
        self._worker = run_in_background(
            self._backup.export_protected_excel,
            self._session,
            master_pw,
            export_pw,
            Path(dest),
            on_success=lambda _: self._notify_export_done("settings.export_excel_done"),
            on_error=self._on_worker_error,
        )

    def _notify_export_done(self, msg_key: str) -> None:
        self._set_busy(False)
        QMessageBox.information(
            self,
            self._translator.t("settings.title"),
            self._translator.t(msg_key),
        )

    def _on_enable_quick_unlock(self) -> None:
        if self._session is None or self._quick_unlock is None:
            return
        self._set_busy(True)
        self._worker = run_in_background(
            self._auth.enable_quick_unlock,
            self._session,
            self._quick_unlock,
            on_success=lambda _: self._notify_export_done("settings.quick_unlock_done"),
            on_error=self._on_worker_error,
        )

    def _on_disable_quick_unlock(self) -> None:
        if self._session is None or self._quick_unlock is None:
            return
        self._set_busy(True)
        self._worker = run_in_background(
            self._auth.disable_quick_unlock,
            self._session,
            self._quick_unlock,
            on_success=lambda _: self._notify_export_done("settings.quick_unlock_done"),
            on_error=self._on_worker_error,
        )

    def _on_worker_error(self, exc: Exception) -> None:
        self._set_busy(False)
        QMessageBox.critical(
            self,
            self._translator.t("errors.title"),
            self._translator.t(map_error_to_i18n_key(exc)),
        )

    def clear_sensitive_ui(self) -> None:
        """Clear any typed passwords before dialog closes on lock."""
        self.cur_pw_field.clear_secret()
        self.new_pw_field.clear_secret()
