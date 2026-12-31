"""Settings dialog for appearance, timers, crypto agility, password update, and backups."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from sap.apps.vault.application import (
    AuthService,
    BackupService,
    UnlockedSession,
    read_keyfile_bytes,
    write_generated_keyfile,
)
from sap.apps.vault.core.models import CipherAlgorithm
from sap.apps.vault.core.password import analyze_password_strength
from sap.apps.vault.presentation.views.settings_pages.general import GeneralPage
from sap.apps.vault.presentation.views.settings_pages.notepad import NotepadPage
from sap.apps.vault.presentation.views.settings_pages.security import SecurityPage
from sap.platform.settings_service import AppSettings, SettingsService
from sap.platform.win32_assoc import (
    RegistryBackendPort,
    Win32HkcuRegistryBackend,
    is_open_with_registered,
    register_open_with_sap,
    register_windows_autostart,
    unregister_open_with_sap,
    unregister_windows_autostart,
)
from sap.presentation.components import (
    FloatingToast,
)
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon
from sap.presentation.workers import WorkerRunnable, map_error_to_i18n_key, run_in_background


class SettingsDialog(QDialog):
    """Configures theme, language, timers, cipher algorithm, Master Password, and exports."""

    settings_applied = Signal(object)
    vault_mutated = Signal()
    unlock_vault_requested = Signal()

    def __init__(
        self,
        translator: Translator,
        settings_service: SettingsService,
        current_settings: AppSettings,
        auth_service: AuthService,
        backup_service: BackupService,
        session: UnlockedSession | None = None,
        registry_backend: RegistryBackendPort | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._settings_svc = settings_service
        self._settings = current_settings
        self._auth = auth_service
        self._backup = backup_service
        self._session = session
        self._registry_backend: RegistryBackendPort = registry_backend or Win32HkcuRegistryBackend()
        self._worker: WorkerRunnable | None = None
        theme_name = current_settings.theme

        self.setMinimumSize(340, 300)
        self.resize(760, 640)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)
        self.heading = QLabel(self)
        self.heading.setObjectName("WorkspaceHeading")
        self.heading.setWordWrap(True)
        root.addWidget(self.heading)
        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs, stretch=1)

        show_windows = sys.platform == "win32" or registry_backend is not None
        self.general_tab = GeneralPage(
            translator, current_settings, self._registry_backend, show_windows, self.tabs
        )
        self.sec_tab = SecurityPage(translator, theme_name, self.tabs)
        self.notepad_tab = NotepadPage(translator, current_settings, show_windows, self.tabs)
        # Preserve existing control references for callers and keyboard automation.
        self.lang_combo = self.general_tab.lang_combo
        self.theme_combo = self.general_tab.theme_combo
        self.startup_combo = self.general_tab.startup_combo
        self.auto_lock_spin = self.general_tab.auto_lock_spin
        self.clip_clear_spin = self.general_tab.clip_clear_spin
        self.lock_min_chk = self.general_tab.lock_min_chk
        self.enable_scratchpad_chk = self.general_tab.enable_scratchpad_chk
        self.enable_scheduler_chk = self.general_tab.enable_scheduler_chk
        self.minimize_to_tray_chk = self.general_tab.minimize_to_tray_chk
        self.win_autostart_chk = self.general_tab.win_autostart_chk
        self.lang_lbl = self.general_tab.lang_lbl
        self.theme_lbl = self.general_tab.theme_lbl
        self.startup_lbl = self.general_tab.startup_lbl
        self.auto_lock_lbl = self.general_tab.auto_lock_lbl
        self.clip_clear_lbl = self.general_tab.clip_clear_lbl
        self.sec_locked_banner = self.sec_tab.sec_locked_banner
        self.sec_locked_icon = self.sec_tab.sec_locked_icon
        self.sec_locked_lbl = self.sec_tab.sec_locked_lbl
        self.sec_unlock_btn = self.sec_tab.sec_unlock_btn
        self.sec_content_host = self.sec_tab.sec_content_host
        self.cipher_lbl = self.sec_tab.cipher_lbl
        self.cipher_combo = self.sec_tab.cipher_combo
        self.reencrypt_btn = self.sec_tab.reencrypt_btn
        self.pw_group = self.sec_tab.pw_group
        self.cur_pw_field = self.sec_tab.cur_pw_field
        self.new_pw_field = self.sec_tab.new_pw_field
        self.pw_meter = self.sec_tab.pw_meter
        self.rotate_dek_chk = self.sec_tab.rotate_dek_chk
        self.change_pw_btn = self.sec_tab.change_pw_btn
        self.cur_pw_lbl = self.sec_tab.cur_pw_lbl
        self.new_pw_lbl = self.sec_tab.new_pw_lbl
        self.backup_group = self.sec_tab.backup_group
        self.export_vault_btn = self.sec_tab.export_vault_btn
        self.keyfile_group = self.sec_tab.keyfile_group
        self.keyfile_status_lbl = self.sec_tab.keyfile_status_lbl
        self.generate_keyfile_btn = self.sec_tab.generate_keyfile_btn
        self.enable_keyfile_btn = self.sec_tab.enable_keyfile_btn
        self.disable_keyfile_btn = self.sec_tab.disable_keyfile_btn
        self.status_lbl = self.sec_tab.status_lbl
        self.np_font_edit = self.notepad_tab.np_font_edit
        self.np_font_size_spin = self.notepad_tab.np_font_size_spin
        self.np_tab_size_spin = self.notepad_tab.np_tab_size_spin
        self.np_line_spacing_combo = self.notepad_tab.np_line_spacing_combo
        self.np_view_combo = self.notepad_tab.np_view_combo
        self.np_wrap_chk = self.notepad_tab.np_wrap_chk
        self.np_line_num_chk = self.notepad_tab.np_line_num_chk
        self.np_auto_pair_chk = self.notepad_tab.np_auto_pair_chk
        self.np_format_on_save_chk = self.notepad_tab.np_format_on_save_chk
        self.np_restore_chk = self.notepad_tab.np_restore_chk
        self.np_auto_save_chk = self.notepad_tab.np_auto_save_chk
        self.np_auto_save_interval_spin = self.notepad_tab.np_auto_save_interval_spin
        self.np_font_lbl = self.notepad_tab.np_font_lbl
        self.np_font_size_lbl = self.notepad_tab.np_font_size_lbl
        self.np_tab_size_lbl = self.notepad_tab.np_tab_size_lbl
        self.np_line_spacing_lbl = self.notepad_tab.np_line_spacing_lbl
        self.np_view_lbl = self.notepad_tab.np_view_lbl
        self.np_auto_save_interval_lbl = self.notepad_tab.np_auto_save_interval_lbl
        self.open_with_group = self.notepad_tab.open_with_group
        self.open_with_desc_lbl = self.notepad_tab.open_with_desc_lbl
        self.open_with_register_btn = self.notepad_tab.open_with_register_btn
        self.open_with_unregister_btn = self.notepad_tab.open_with_unregister_btn
        self.open_with_status_lbl = self.notepad_tab.open_with_status_lbl

        self.tabs.addTab(self.general_tab, "")
        self.tabs.addTab(self.sec_tab, "")
        self.tabs.addTab(self.notepad_tab, "")

        # Bottom buttons
        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        bottom.addStretch()
        self.close_btn = QPushButton(self)
        self.close_btn.setIcon(themed_icon("x", theme_name, size=16))
        self.close_btn.setIconSize(QSize(16, 16))
        self.close_btn.setMinimumHeight(36)
        self.save_btn = QPushButton(self)
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setIcon(themed_icon("check", theme_name, on_accent=True, size=16))
        self.save_btn.setIconSize(QSize(16, 16))
        self.save_btn.setMinimumHeight(36)
        bottom.addWidget(self.close_btn)
        bottom.addWidget(self.save_btn)
        root.addLayout(bottom)

        self.export_toast = FloatingToast(translator, theme_name=theme_name, parent=self)

        self._apply_session_controls_state(busy=False)
        if session is not None:
            idx = self.cipher_combo.findData(session.meta.default_cipher_id.value)
            if idx >= 0:
                self.cipher_combo.setCurrentIndex(idx)

        self.np_auto_save_chk.toggled.connect(self.np_auto_save_interval_spin.setEnabled)
        self.sec_unlock_btn.clicked.connect(self._on_unlock_vault_clicked)
        self.new_pw_field.text_changed.connect(self.pw_meter.update_for_password)
        self.reencrypt_btn.clicked.connect(self._on_reencrypt_all)
        self.change_pw_btn.clicked.connect(self._on_change_password)
        self.export_vault_btn.clicked.connect(self._on_export_vault)
        self.generate_keyfile_btn.clicked.connect(self._on_generate_keyfile)
        self.enable_keyfile_btn.clicked.connect(self._on_enable_keyfile)
        self.disable_keyfile_btn.clicked.connect(self._on_disable_keyfile)
        self.open_with_register_btn.clicked.connect(self._on_register_open_with)
        self.open_with_unregister_btn.clicked.connect(self._on_unregister_open_with)
        self.save_btn.clicked.connect(self._on_save_general)
        self.close_btn.clicked.connect(self.reject)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Update localized UI text."""
        t = self._translator.t
        self.setWindowTitle(t("settings.title"))
        self.heading.setText(t("settings.title"))
        self.tabs.setTabText(0, t("settings.tab_general"))
        self.tabs.setTabText(1, t("settings.tab_security"))
        self.tabs.setTabText(2, t("settings.tab_notepad"))
        self.general_tab.retranslate_ui()
        self.sec_tab.retranslate_ui()
        self.notepad_tab.retranslate_ui()
        self._refresh_open_with_status()
        self._refresh_keyfile_ui()
        self.close_btn.setText(t("app.close"))
        self.save_btn.setText(t("app.save"))

    def _refresh_keyfile_ui(self, *, busy: bool = False) -> None:
        t = self._translator.t
        unlocked = self._session is not None and not self._session.is_locked
        enabled = unlocked and self._auth.is_keyfile_enabled()
        self.keyfile_status_lbl.setText(
            t("settings.keyfile_status_on" if enabled else "settings.keyfile_status_off")
        )
        self.generate_keyfile_btn.setEnabled(not busy)
        if not unlocked or busy:
            self.enable_keyfile_btn.setEnabled(False)
            self.disable_keyfile_btn.setEnabled(False)
            return
        self.enable_keyfile_btn.setEnabled(not enabled)
        self.disable_keyfile_btn.setEnabled(enabled)

    def _apply_session_controls_state(self, *, busy: bool) -> None:
        unlocked = self._session is not None and not self._session.is_locked
        self.sec_tab.set_controls_state(unlocked=unlocked, busy=busy)
        self._refresh_keyfile_ui(busy=busy)

    def _set_busy(self, busy: bool) -> None:
        self._apply_session_controls_state(busy=busy)
        self.save_btn.setEnabled(not busy)
        self.status_lbl.setText(self._translator.t("app.loading") if busy else "")

    def _on_unlock_vault_clicked(self) -> None:
        self.unlock_vault_requested.emit()
        self.reject()

    def _on_save_general(self) -> None:
        if self.win_autostart_chk.isVisible():
            if self.win_autostart_chk.isChecked():
                register_windows_autostart(backend=self._registry_backend)
            else:
                unregister_windows_autostart(backend=self._registry_backend)

        updated_platform = self.general_tab.platform_settings(self._settings.platform)
        updated_notepad = self.notepad_tab.notepad_settings(self._settings.notepad)
        updated = AppSettings(
            language=str(self.lang_combo.currentData()),
            theme=str(self.theme_combo.currentData()),
            recent_vaults=list(self._settings.recent_vaults),
            auto_lock_minutes=self.auto_lock_spin.value(),
            clipboard_clear_seconds=self.clip_clear_spin.value(),
            lock_on_minimize=self.lock_min_chk.isChecked(),
            platform=updated_platform,
            notepad=updated_notepad,
        )
        self._settings = updated
        self._settings_svc.save(updated)
        if self._session is not None:
            cipher_raw = self.cipher_combo.currentData()
            if cipher_raw is not None:
                cipher = CipherAlgorithm.from_str(str(cipher_raw))
                if cipher is not self._session.meta.default_cipher_id:
                    self._auth.switch_default_cipher(self._session, cipher, reencrypt_all=False)
                    self.vault_mutated.emit()
        self.settings_applied.emit(updated)
        self.accept()

    def _on_reencrypt_all(self) -> None:
        if self._session is None:
            return
        cipher_raw = self.cipher_combo.currentData()
        if cipher_raw is None:
            return
        cipher = CipherAlgorithm.from_str(str(cipher_raw))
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
        if self._session is None or self._session.is_locked:
            return
        self.vault_mutated.emit()
        QMessageBox.information(
            self,
            self._translator.t("settings.title"),
            self._translator.t("settings.reencrypt_done"),
        )

    def _prompt_keyfile_path(self) -> Path | None:
        """Open file chooser for a Keyfile 2FA file and verify it exists."""
        kf_selected, _ = QFileDialog.getOpenFileName(
            self,
            self._translator.t("sensitive_auth.keyfile_label"),
            "",
            "*.*",
        )
        if not kf_selected:
            return None
        kf_path = Path(kf_selected)
        if not kf_path.is_file():
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("sensitive_auth.keyfile_required"),
            )
            return None
        return kf_path

    def _prompt_keyfile_if_enabled(self) -> tuple[bool, Path | None]:
        """Prompt for Keyfile 2FA path when active on the vault. Returns (ok, path)."""
        if not self._auth.is_keyfile_enabled():
            return True, None
        kf_path = self._prompt_keyfile_path()
        return (kf_path is not None), kf_path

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

        kf_ok, kf_path = self._prompt_keyfile_if_enabled()
        if not kf_ok:
            return

        self._set_busy(True)
        rotate_dek = self.rotate_dek_chk.isChecked()

        def _change_pw_task(
            sess: UnlockedSession,
            old_pw: str,
            updated_pw: str,
            keyfile_path: Path | None,
        ) -> str | None:
            kf_bytes = read_keyfile_bytes(keyfile_path) if keyfile_path is not None else None
            return self._auth.change_master_password(
                sess,
                old_pw,
                updated_pw,
                allow_score_2=allow_score_2,
                rotate_dek=rotate_dek,
                keyfile_bytes=kf_bytes,
            )

        self._worker = run_in_background(
            _change_pw_task,
            self._session,
            cur_pw,
            new_pw,
            kf_path,
            on_success=self._on_pw_changed,
            on_error=self._on_worker_error,
        )

    def _on_pw_changed(self, new_recovery: object) -> None:
        self._set_busy(False)
        self.sec_tab.clear_passwords()
        if self._session is None or self._session.is_locked:
            return
        self._refresh_keyfile_ui()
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
            on_success=lambda out: self._notify_export_done(
                "settings.export_vault_done",
                out if isinstance(out, Path) else Path(dest),
            ),
            on_error=self._on_worker_error,
        )

    def _notify_export_done(self, msg_key: str, target_path: Path | None = None) -> None:
        self._set_busy(False)
        if self._session is None or self._session.is_locked:
            return
        if target_path is not None:
            self.export_toast.show_export_success(msg_key, target_path)
            return
        QMessageBox.information(
            self,
            self._translator.t("settings.title"),
            self._translator.t(msg_key),
        )

    def _on_generate_keyfile(self) -> None:
        t = self._translator.t
        dest, _ = QFileDialog.getSaveFileName(
            self,
            t("settings.generate_keyfile_btn"),
            "sap.key",
            "Keyfile (*.key);;All Files (*.*)",
        )
        if not dest:
            return
        try:
            saved = write_generated_keyfile(Path(dest))
        except Exception as exc:
            self._on_worker_error(exc)
            return
        self.export_toast.show_export_success("settings.generate_keyfile_done", saved)

    def _on_enable_keyfile(self) -> None:
        if self._session is None or self._session.is_locked:
            return
        t = self._translator.t
        warn_box = QMessageBox(self)
        warn_box.setIcon(QMessageBox.Icon.Warning)
        warn_box.setWindowTitle(t("settings.keyfile_enable_warning_title"))
        warn_box.setText(t("settings.keyfile_enable_warning_body"))
        warn_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        warn_box.setDefaultButton(QMessageBox.StandardButton.No)
        if warn_box.exec() != QMessageBox.StandardButton.Yes:
            return

        master_pw, ok_master = QInputDialog.getText(
            self,
            t("settings.keyfile_group"),
            t("settings.keyfile_reauth_prompt"),
            QLineEdit.EchoMode.Password,
        )
        if not ok_master or not master_pw:
            return

        kf_path = self._prompt_keyfile_path()
        if kf_path is None:
            return

        self._set_busy(True)

        def _enable_task(sess: UnlockedSession, pw: str, path: Path) -> None:
            kf_bytes = read_keyfile_bytes(path)
            self._auth.enable_keyfile_2fa(sess, pw, kf_bytes)

        self._worker = run_in_background(
            _enable_task,
            self._session,
            master_pw,
            kf_path,
            on_success=lambda _: self._on_keyfile_updated(enabled=True),
            on_error=self._on_worker_error,
        )

    def _on_disable_keyfile(self) -> None:
        if self._session is None or self._session.is_locked:
            return
        t = self._translator.t
        master_pw, ok_master = QInputDialog.getText(
            self,
            t("settings.keyfile_group"),
            t("settings.keyfile_reauth_prompt"),
            QLineEdit.EchoMode.Password,
        )
        if not ok_master or not master_pw:
            return

        kf_path = self._prompt_keyfile_path()
        if kf_path is None:
            return

        self._set_busy(True)

        def _disable_task(sess: UnlockedSession, pw: str, path: Path) -> None:
            kf_bytes = read_keyfile_bytes(path)
            self._auth.disable_keyfile_2fa(sess, pw, kf_bytes)

        self._worker = run_in_background(
            _disable_task,
            self._session,
            master_pw,
            kf_path,
            on_success=lambda _: self._on_keyfile_updated(enabled=False),
            on_error=self._on_worker_error,
        )

    def _on_keyfile_updated(self, *, enabled: bool) -> None:
        self._set_busy(False)
        if self._session is None or self._session.is_locked:
            return
        self._refresh_keyfile_ui()
        QMessageBox.information(
            self,
            self._translator.t("settings.keyfile_group"),
            self._translator.t(
                "settings.keyfile_enabled_done" if enabled else "settings.keyfile_disabled_done"
            ),
        )

    def _on_worker_error(self, exc: Exception) -> None:
        self._set_busy(False)
        QMessageBox.critical(
            self,
            self._translator.t("errors.title"),
            self._translator.t(map_error_to_i18n_key(exc)),
        )

    def _refresh_open_with_status(self) -> None:
        t = self._translator.t
        registered = is_open_with_registered(backend=self._registry_backend)
        self.open_with_unregister_btn.setEnabled(registered)
        self.open_with_status_lbl.setText(t("settings.open_with_registered") if registered else "")

    def _on_register_open_with(self) -> None:
        t = self._translator.t
        register_open_with_sap(
            label=t("settings.open_with_menu_label"),
            backend=self._registry_backend,
        )
        self._refresh_open_with_status()
        self.open_with_status_lbl.setText(t("settings.open_with_registered"))

    def _on_unregister_open_with(self) -> None:
        unregister_open_with_sap(backend=self._registry_backend)
        self._refresh_open_with_status()
        self.open_with_status_lbl.setText(self._translator.t("settings.open_with_unregistered"))

    def clear_sensitive_ui(self) -> None:
        """Clear any typed passwords before dialog closes on lock."""
        self.export_toast.dismiss()
        self.sec_tab.clear_passwords()

    def reject(self) -> None:
        """Clear sensitive inputs and dismiss floating toast timer before closing."""
        self.clear_sensitive_ui()
        super().reject()

    def accept(self) -> None:
        """Clear sensitive inputs and dismiss floating toast timer before accepting."""
        self.clear_sensitive_ui()
        super().accept()
