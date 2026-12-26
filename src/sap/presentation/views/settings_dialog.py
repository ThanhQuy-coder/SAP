"""Settings dialog for appearance, timers, crypto agility, password update, and backups."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from sap.application import (
    VALID_NOTEPAD_LINE_SPACINGS,
    AppSettings,
    AuthService,
    BackupService,
    NotepadSettings,
    PlatformSettings,
    SettingsService,
    UnlockedSession,
    read_keyfile_bytes,
    write_generated_keyfile,
)
from sap.core.models import CipherAlgorithm
from sap.core.password import analyze_password_strength
from sap.platform.win32_assoc import (
    RegistryBackendPort,
    Win32HkcuRegistryBackend,
    is_open_with_registered,
    is_windows_autostart_enabled,
    register_open_with_sap,
    register_windows_autostart,
    unregister_open_with_sap,
    unregister_windows_autostart,
)
from sap.presentation.components import (
    FloatingToast,
    FlowLayout,
    PasswordField,
    StrengthMeter,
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

        # Tab 0: Appearance & Locking
        self.general_tab = QWidget(self.tabs)
        g_outer = QVBoxLayout(self.general_tab)
        g_outer.setContentsMargins(0, 0, 0, 0)
        g_scroll = QScrollArea(self.general_tab)
        g_scroll.setWidgetResizable(True)
        g_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        g_scroll.setFrameShape(QFrame.Shape.NoFrame)
        g_host = QWidget(g_scroll)
        g_form = QFormLayout(g_host)
        g_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        g_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        g_form.setContentsMargins(14, 14, 14, 14)
        g_form.setHorizontalSpacing(14)
        g_form.setVerticalSpacing(12)

        self.lang_combo = QComboBox(g_host)
        self.lang_combo.addItem("Tiếng Việt", "vi")
        self.lang_combo.addItem("English", "en")
        self.lang_combo.setCurrentIndex(0 if current_settings.language == "vi" else 1)

        self.theme_combo = QComboBox(g_host)
        self.theme_combo.addItem("", "dark")
        self.theme_combo.addItem("", "light")
        self.theme_combo.setCurrentIndex(0 if current_settings.theme == "dark" else 1)

        self.startup_combo = QComboBox(g_host)
        self.startup_combo.addItem("", "last_used")
        self.startup_combo.addItem("", "notepad")
        self.startup_combo.addItem("", "vault")
        self.startup_combo.addItem("", "scheduler")
        startup_idx = self.startup_combo.findData(current_settings.platform.startup_module)
        if startup_idx >= 0:
            self.startup_combo.setCurrentIndex(startup_idx)

        self.auto_lock_spin = QSpinBox(g_host)
        self.auto_lock_spin.setRange(1, 30)
        self.auto_lock_spin.setValue(current_settings.auto_lock_minutes)

        self.clip_clear_spin = QSpinBox(g_host)
        self.clip_clear_spin.setRange(10, 60)
        self.clip_clear_spin.setValue(current_settings.clipboard_clear_seconds)

        self.lock_min_chk = QCheckBox(g_host)
        self.lock_min_chk.setChecked(current_settings.lock_on_minimize)

        self.enable_scratchpad_chk = QCheckBox(g_host)
        self.enable_scratchpad_chk.setChecked(
            "scratchpad" in current_settings.platform.enabled_modules
        )

        self.enable_scheduler_chk = QCheckBox(g_host)
        self.enable_scheduler_chk.setChecked(
            "scheduler" in current_settings.platform.enabled_modules
        )

        self.minimize_to_tray_chk = QCheckBox(g_host)
        self.minimize_to_tray_chk.setChecked(current_settings.platform.minimize_to_tray_on_close)

        self.win_autostart_chk = QCheckBox(g_host)
        self.win_autostart_chk.setChecked(
            is_windows_autostart_enabled(backend=self._registry_backend)
        )
        self.win_autostart_chk.setVisible(sys.platform == "win32" or registry_backend is not None)

        self.lang_lbl = QLabel(g_host)
        self.theme_lbl = QLabel(g_host)
        self.startup_lbl = QLabel(g_host)
        self.auto_lock_lbl = QLabel(g_host)
        self.clip_clear_lbl = QLabel(g_host)

        g_form.addRow(self.lang_lbl, self.lang_combo)
        g_form.addRow(self.theme_lbl, self.theme_combo)
        g_form.addRow(self.startup_lbl, self.startup_combo)
        g_form.addRow(self.auto_lock_lbl, self.auto_lock_spin)
        g_form.addRow(self.clip_clear_lbl, self.clip_clear_spin)
        g_form.addRow("", self.lock_min_chk)
        g_form.addRow("", self.enable_scratchpad_chk)
        g_form.addRow("", self.enable_scheduler_chk)
        g_form.addRow("", self.minimize_to_tray_chk)
        g_form.addRow("", self.win_autostart_chk)
        g_scroll.setWidget(g_host)
        g_outer.addWidget(g_scroll)

        # Tab 1: Cryptography & Backup
        self.sec_tab = QWidget(self.tabs)
        sec_outer = QVBoxLayout(self.sec_tab)
        sec_outer.setContentsMargins(0, 0, 0, 0)
        sec_scroll = QScrollArea(self.sec_tab)
        sec_scroll.setWidgetResizable(True)
        sec_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sec_scroll.setFrameShape(QFrame.Shape.NoFrame)
        sec_host = QWidget(sec_scroll)
        sec_layout = QVBoxLayout(sec_host)
        sec_layout.setContentsMargins(14, 14, 14, 14)
        sec_layout.setSpacing(14)

        # Notice banner when Vault is not unlocked yet
        self.sec_locked_banner = QFrame(sec_host)
        self.sec_locked_banner.setObjectName("InfoBanner")
        locked_row = QHBoxLayout(self.sec_locked_banner)
        locked_row.setContentsMargins(12, 10, 12, 10)
        locked_row.setSpacing(10)
        self.sec_locked_icon = QLabel(self.sec_locked_banner)
        self.sec_locked_icon.setPixmap(themed_icon("lock", theme_name, size=18).pixmap(18, 18))
        self.sec_locked_lbl = QLabel(self.sec_locked_banner)
        self.sec_locked_lbl.setWordWrap(True)
        self.sec_unlock_btn = QPushButton(self.sec_locked_banner)
        self.sec_unlock_btn.setObjectName("PrimaryButton")
        self.sec_unlock_btn.setIcon(themed_icon("unlock", theme_name, on_accent=True, size=15))
        self.sec_unlock_btn.setIconSize(QSize(15, 15))
        self.sec_unlock_btn.setMinimumHeight(32)
        locked_row.addWidget(self.sec_locked_icon, alignment=Qt.AlignmentFlag.AlignTop)
        locked_row.addWidget(self.sec_locked_lbl, stretch=1)
        locked_row.addWidget(self.sec_unlock_btn)
        sec_layout.addWidget(self.sec_locked_banner)

        # Inner Security & Backup controls hidden completely until Vault is unlocked
        self.sec_content_host = QWidget(sec_host)
        self.sec_content_host.setObjectName("TransparentRow")
        sec_content_layout = QVBoxLayout(self.sec_content_host)
        sec_content_layout.setContentsMargins(0, 0, 0, 0)
        sec_content_layout.setSpacing(14)

        cipher_block = QVBoxLayout()
        cipher_block.setSpacing(8)
        cipher_row = QHBoxLayout()
        cipher_row.setSpacing(10)
        self.cipher_lbl = QLabel(self.sec_content_host)
        self.cipher_combo = QComboBox(self.sec_content_host)
        self.cipher_combo.addItem("AES-256-GCM", CipherAlgorithm.AES_256_GCM.value)
        self.cipher_combo.addItem("ChaCha20-Poly1305", CipherAlgorithm.CHACHA20_POLY1305.value)
        self.reencrypt_btn = QPushButton(self.sec_content_host)
        self.reencrypt_btn.setIcon(themed_icon("refresh", theme_name, size=16))
        self.reencrypt_btn.setIconSize(QSize(16, 16))
        self.reencrypt_btn.setMinimumHeight(34)
        cipher_row.addWidget(self.cipher_lbl)
        cipher_row.addWidget(self.cipher_combo, stretch=1)
        cipher_block.addLayout(cipher_row)
        cipher_block.addWidget(self.reencrypt_btn)
        sec_content_layout.addLayout(cipher_block)

        # Change Master Password Group
        self.pw_group = QGroupBox(self.sec_content_host)
        pw_form = QFormLayout(self.pw_group)
        pw_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        pw_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        pw_form.setHorizontalSpacing(14)
        pw_form.setVerticalSpacing(10)
        self.cur_pw_field = PasswordField(
            translator,
            theme_name=theme_name,
            parent=self.pw_group,
        )
        self.new_pw_field = PasswordField(
            translator,
            theme_name=theme_name,
            parent=self.pw_group,
        )
        self.pw_meter = StrengthMeter(translator, theme_name=theme_name, parent=self.pw_group)
        self.rotate_dek_chk = QCheckBox(self.pw_group)
        self.change_pw_btn = QPushButton(self.pw_group)
        self.change_pw_btn.setIcon(themed_icon("key", theme_name, size=16))
        self.change_pw_btn.setIconSize(QSize(16, 16))
        self.change_pw_btn.setMinimumHeight(34)
        self.cur_pw_lbl = QLabel(self.pw_group)
        self.new_pw_lbl = QLabel(self.pw_group)
        pw_form.addRow(self.cur_pw_lbl, self.cur_pw_field)
        pw_form.addRow(self.new_pw_lbl, self.new_pw_field)
        pw_form.addRow("", self.pw_meter)
        pw_form.addRow("", self.rotate_dek_chk)
        pw_form.addRow("", self.change_pw_btn)
        sec_content_layout.addWidget(self.pw_group)

        # Backup Group
        self.backup_group = QGroupBox(self.sec_content_host)
        b_flow = FlowLayout(self.backup_group, margin=12, h_spacing=10, v_spacing=8)
        self.export_vault_btn = QPushButton(self.backup_group)
        self.export_vault_btn.setIcon(themed_icon("upload", theme_name, size=16))
        self.export_vault_btn.setIconSize(QSize(16, 16))
        self.export_vault_btn.setMinimumHeight(34)
        b_flow.addWidget(self.export_vault_btn)
        sec_content_layout.addWidget(self.backup_group)

        # Keyfile 2FA Group
        self.keyfile_group = QGroupBox(self.sec_content_host)
        kf_outer = QVBoxLayout(self.keyfile_group)
        kf_outer.setContentsMargins(12, 12, 12, 12)
        kf_outer.setSpacing(8)
        self.keyfile_status_lbl = QLabel(self.keyfile_group)
        self.keyfile_status_lbl.setObjectName("MutedLabel")
        self.keyfile_status_lbl.setWordWrap(True)
        kf_outer.addWidget(self.keyfile_status_lbl)

        kf_btn_host = QWidget(self.keyfile_group)
        kf_btn_host.setObjectName("TransparentRow")
        kf_flow = FlowLayout(kf_btn_host, margin=0, h_spacing=10, v_spacing=8)
        self.generate_keyfile_btn = QPushButton(kf_btn_host)
        self.generate_keyfile_btn.setIcon(themed_icon("key", theme_name, size=16))
        self.generate_keyfile_btn.setIconSize(QSize(16, 16))
        self.generate_keyfile_btn.setMinimumHeight(34)
        self.enable_keyfile_btn = QPushButton(kf_btn_host)
        self.enable_keyfile_btn.setIcon(themed_icon("shield_check", theme_name, size=16))
        self.enable_keyfile_btn.setIconSize(QSize(16, 16))
        self.enable_keyfile_btn.setMinimumHeight(34)
        self.disable_keyfile_btn = QPushButton(kf_btn_host)
        self.disable_keyfile_btn.setIcon(themed_icon("lock", theme_name, size=16))
        self.disable_keyfile_btn.setIconSize(QSize(16, 16))
        self.disable_keyfile_btn.setMinimumHeight(34)
        kf_flow.addWidget(self.generate_keyfile_btn)
        kf_flow.addWidget(self.enable_keyfile_btn)
        kf_flow.addWidget(self.disable_keyfile_btn)
        kf_outer.addWidget(kf_btn_host)
        sec_content_layout.addWidget(self.keyfile_group)

        self.status_lbl = QLabel(self.sec_content_host)
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setWordWrap(True)
        sec_content_layout.addWidget(self.status_lbl)

        sec_layout.addWidget(self.sec_content_host)
        sec_layout.addStretch()

        sec_scroll.setWidget(sec_host)
        sec_outer.addWidget(sec_scroll)

        # Tab 2: Notepad Preferences
        self.notepad_tab = QWidget(self.tabs)
        np_outer = QVBoxLayout(self.notepad_tab)
        np_outer.setContentsMargins(0, 0, 0, 0)
        np_scroll = QScrollArea(self.notepad_tab)
        np_scroll.setWidgetResizable(True)
        np_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        np_scroll.setFrameShape(QFrame.Shape.NoFrame)
        np_host = QWidget(np_scroll)
        np_form = QFormLayout(np_host)
        np_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        np_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        np_form.setContentsMargins(14, 14, 14, 14)
        np_form.setHorizontalSpacing(14)
        np_form.setVerticalSpacing(12)

        np_cfg = current_settings.notepad
        self.np_font_edit = QLineEdit(np_cfg.font_family, np_host)
        self.np_font_size_spin = QSpinBox(np_host)
        self.np_font_size_spin.setRange(8, 32)
        self.np_font_size_spin.setValue(np_cfg.font_size)

        self.np_tab_size_spin = QSpinBox(np_host)
        self.np_tab_size_spin.setRange(2, 8)
        self.np_tab_size_spin.setValue(np_cfg.tab_size)

        self.np_line_spacing_combo = QComboBox(np_host)
        for spacing_val in VALID_NOTEPAD_LINE_SPACINGS:
            self.np_line_spacing_combo.addItem(f"{spacing_val:.1f}\u00d7", spacing_val)
        best_ls_idx = min(
            range(len(VALID_NOTEPAD_LINE_SPACINGS)),
            key=lambda i: abs(VALID_NOTEPAD_LINE_SPACINGS[i] - np_cfg.line_spacing),
        )
        self.np_line_spacing_combo.setCurrentIndex(best_ls_idx)

        self.np_view_combo = QComboBox(np_host)
        self.np_view_combo.addItem("", "edit")
        self.np_view_combo.addItem("", "split")
        self.np_view_combo.addItem("", "preview")
        view_idx = self.np_view_combo.findData(np_cfg.default_view_mode)
        if view_idx >= 0:
            self.np_view_combo.setCurrentIndex(view_idx)

        self.np_wrap_chk = QCheckBox(np_host)
        self.np_wrap_chk.setChecked(np_cfg.word_wrap)
        self.np_line_num_chk = QCheckBox(np_host)
        self.np_line_num_chk.setChecked(np_cfg.show_line_numbers)
        self.np_auto_pair_chk = QCheckBox(np_host)
        self.np_auto_pair_chk.setChecked(np_cfg.auto_pair)
        self.np_format_on_save_chk = QCheckBox(np_host)
        self.np_format_on_save_chk.setChecked(np_cfg.format_on_save)
        self.np_restore_chk = QCheckBox(np_host)
        self.np_restore_chk.setChecked(np_cfg.restore_session)
        self.np_auto_save_chk = QCheckBox(np_host)
        self.np_auto_save_chk.setChecked(np_cfg.auto_save)
        self.np_auto_save_interval_spin = QSpinBox(np_host)
        self.np_auto_save_interval_spin.setRange(3, 5)
        self.np_auto_save_interval_spin.setValue(np_cfg.auto_save_interval_seconds)
        self.np_auto_save_interval_spin.setEnabled(np_cfg.auto_save)

        self.np_font_lbl = QLabel(np_host)
        self.np_font_size_lbl = QLabel(np_host)
        self.np_tab_size_lbl = QLabel(np_host)
        self.np_line_spacing_lbl = QLabel(np_host)
        self.np_view_lbl = QLabel(np_host)
        self.np_auto_save_interval_lbl = QLabel(np_host)

        np_form.addRow(self.np_font_lbl, self.np_font_edit)
        np_form.addRow(self.np_font_size_lbl, self.np_font_size_spin)
        np_form.addRow(self.np_tab_size_lbl, self.np_tab_size_spin)
        np_form.addRow(self.np_line_spacing_lbl, self.np_line_spacing_combo)
        np_form.addRow(self.np_view_lbl, self.np_view_combo)
        np_form.addRow("", self.np_wrap_chk)
        np_form.addRow("", self.np_line_num_chk)
        np_form.addRow("", self.np_auto_pair_chk)
        np_form.addRow("", self.np_format_on_save_chk)
        np_form.addRow("", self.np_restore_chk)
        np_form.addRow("", self.np_auto_save_chk)
        np_form.addRow(self.np_auto_save_interval_lbl, self.np_auto_save_interval_spin)

        self.open_with_group = QGroupBox(np_host)
        ow_layout = QVBoxLayout(self.open_with_group)
        ow_layout.setContentsMargins(12, 12, 12, 12)
        ow_layout.setSpacing(8)
        self.open_with_desc_lbl = QLabel(self.open_with_group)
        self.open_with_desc_lbl.setWordWrap(True)
        self.open_with_desc_lbl.setObjectName("MutedLabel")
        ow_layout.addWidget(self.open_with_desc_lbl)
        ow_row_host = QWidget(self.open_with_group)
        ow_row_host.setObjectName("TransparentRow")
        ow_row = FlowLayout(ow_row_host, margin=0, h_spacing=10, v_spacing=8)
        self.open_with_register_btn = QPushButton(ow_row_host)
        self.open_with_register_btn.setIcon(themed_icon("file_text", theme_name, size=16))
        self.open_with_register_btn.setIconSize(QSize(16, 16))
        self.open_with_register_btn.setMinimumHeight(34)
        self.open_with_unregister_btn = QPushButton(ow_row_host)
        self.open_with_unregister_btn.setIcon(themed_icon("x", theme_name, size=16))
        self.open_with_unregister_btn.setIconSize(QSize(16, 16))
        self.open_with_unregister_btn.setMinimumHeight(34)
        ow_row.addWidget(self.open_with_register_btn)
        ow_row.addWidget(self.open_with_unregister_btn)
        ow_layout.addWidget(ow_row_host)
        self.open_with_status_lbl = QLabel(self.open_with_group)
        self.open_with_status_lbl.setWordWrap(True)
        self.open_with_status_lbl.setObjectName("MutedLabel")
        ow_layout.addWidget(self.open_with_status_lbl)
        np_form.addRow(self.open_with_group)
        self.open_with_group.setVisible(sys.platform == "win32" or registry_backend is not None)

        np_scroll.setWidget(np_host)
        np_outer.addWidget(np_scroll)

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
        self.lang_lbl.setText(t("settings.language_label"))
        self.theme_lbl.setText(t("settings.theme_label"))
        self.theme_combo.setItemText(0, t("settings.theme_dark"))
        self.theme_combo.setItemText(1, t("settings.theme_light"))
        self.startup_lbl.setText(t("settings.startup_module_label"))
        self.startup_combo.setItemText(0, t("settings.startup_last_used"))
        self.startup_combo.setItemText(1, t("settings.startup_notepad"))
        self.startup_combo.setItemText(2, t("settings.startup_vault"))
        self.startup_combo.setItemText(3, t("settings.startup_scheduler"))
        self.np_font_lbl.setText(t("settings.notepad_font_label"))
        self.np_font_size_lbl.setText(t("settings.notepad_font_size_label"))
        self.np_tab_size_lbl.setText(t("settings.notepad_tab_size_label"))
        self.np_line_spacing_lbl.setText(t("settings.notepad_line_spacing_label"))
        self.np_view_lbl.setText(t("settings.notepad_view_mode_label"))
        self.np_view_combo.setItemText(0, t("settings.notepad_view_edit"))
        self.np_view_combo.setItemText(1, t("settings.notepad_view_split"))
        self.np_view_combo.setItemText(2, t("settings.notepad_view_preview"))
        self.np_wrap_chk.setText(t("settings.notepad_word_wrap"))
        self.np_line_num_chk.setText(t("settings.notepad_line_numbers"))
        self.np_auto_pair_chk.setText(t("settings.notepad_auto_pair"))
        self.np_format_on_save_chk.setText(t("settings.notepad_format_on_save"))
        self.np_restore_chk.setText(t("settings.notepad_restore_session"))
        self.np_auto_save_chk.setText(t("settings.notepad_auto_save"))
        self.np_auto_save_interval_lbl.setText(t("settings.notepad_auto_save_interval"))
        self.sec_locked_lbl.setText(t("settings.sec_locked_notice"))
        self.sec_unlock_btn.setText(t("settings.sec_unlock_now_btn"))
        self.open_with_group.setTitle(t("settings.open_with_group"))
        self.open_with_desc_lbl.setText(t("settings.open_with_desc"))
        self.open_with_register_btn.setText(t("settings.open_with_register_btn"))
        self.open_with_unregister_btn.setText(t("settings.open_with_unregister_btn"))
        self._refresh_open_with_status()
        self.auto_lock_lbl.setText(t("settings.auto_lock_label"))
        self.clip_clear_lbl.setText(t("settings.clipboard_clear_label"))
        self.lock_min_chk.setText(t("settings.lock_on_minimize"))
        self.enable_scratchpad_chk.setText(t("settings.enable_scratchpad"))
        self.enable_scheduler_chk.setText(t("settings.enable_scheduler"))
        self.minimize_to_tray_chk.setText(t("settings.minimize_to_tray"))
        self.win_autostart_chk.setText(t("settings.win_autostart"))
        self.cipher_lbl.setText(t("settings.cipher_label"))
        self.reencrypt_btn.setText(t("settings.reencrypt_all_btn"))
        self.pw_group.setTitle(t("settings.change_pw_group"))
        self.cur_pw_lbl.setText(t("settings.current_pw_label"))
        self.new_pw_lbl.setText(t("settings.new_pw_label"))
        self.rotate_dek_chk.setText(t("settings.rotate_dek_check"))
        self.change_pw_btn.setText(t("settings.change_pw_btn"))
        self.backup_group.setTitle(t("settings.backup_group"))
        self.export_vault_btn.setText(t("settings.export_vault_btn"))
        self.keyfile_group.setTitle(t("settings.keyfile_group"))
        self.generate_keyfile_btn.setText(t("settings.generate_keyfile_btn"))
        self.enable_keyfile_btn.setText(t("settings.enable_keyfile_btn"))
        self.disable_keyfile_btn.setText(t("settings.disable_keyfile_btn"))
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
        enabled = (not busy) and unlocked
        self.sec_locked_banner.setVisible(not unlocked)
        self.sec_content_host.setVisible(unlocked)
        self.sec_unlock_btn.setEnabled(not busy)
        self.cipher_combo.setEnabled(enabled)
        self.reencrypt_btn.setEnabled(enabled)
        self.pw_group.setEnabled(enabled)
        self.backup_group.setEnabled(enabled)
        self.keyfile_group.setEnabled(enabled)
        self._refresh_keyfile_ui(busy=busy)

    def _set_busy(self, busy: bool) -> None:
        self._apply_session_controls_state(busy=busy)
        self.save_btn.setEnabled(not busy)
        self.status_lbl.setText(self._translator.t("app.loading") if busy else "")

    def _on_unlock_vault_clicked(self) -> None:
        self.unlock_vault_requested.emit()
        self.reject()

    def _on_save_general(self) -> None:
        extra_modules = [
            mod_id
            for mod_id in self._settings.platform.enabled_modules
            if mod_id not in {"notepad", "vault", "scratchpad", "scheduler"}
        ]
        enabled_modules = ["notepad", "vault"]
        disabled_modules: list[str] = []
        if self.enable_scratchpad_chk.isChecked():
            enabled_modules.append("scratchpad")
        else:
            disabled_modules.append("scratchpad")
        if self.enable_scheduler_chk.isChecked():
            enabled_modules.append("scheduler")
        else:
            disabled_modules.append("scheduler")
        enabled_modules.extend(extra_modules)

        if self.win_autostart_chk.isVisible():
            if self.win_autostart_chk.isChecked():
                register_windows_autostart(backend=self._registry_backend)
            else:
                unregister_windows_autostart(backend=self._registry_backend)

        updated_platform = PlatformSettings(
            startup_module=str(self.startup_combo.currentData()),
            last_active_module=self._settings.platform.last_active_module,
            single_instance=self._settings.platform.single_instance,
            minimize_to_tray_on_close=self.minimize_to_tray_chk.isChecked(),
            enabled_modules=enabled_modules,
            disabled_modules=disabled_modules,
        )
        spacing_data = self.np_line_spacing_combo.currentData()
        line_spacing = (
            float(spacing_data)
            if isinstance(spacing_data, (int, float))
            else self._settings.notepad.line_spacing
        )
        updated_notepad = NotepadSettings(
            font_family=self.np_font_edit.text().strip() or "Consolas",
            font_size=self.np_font_size_spin.value(),
            zoom_percent=self._settings.notepad.zoom_percent,
            tab_size=self.np_tab_size_spin.value(),
            word_wrap=self.np_wrap_chk.isChecked(),
            show_line_numbers=self.np_line_num_chk.isChecked(),
            auto_pair=self.np_auto_pair_chk.isChecked(),
            show_format_toolbar=self._settings.notepad.show_format_toolbar,
            line_spacing=line_spacing,
            format_on_save=self.np_format_on_save_chk.isChecked(),
            default_view_mode=str(self.np_view_combo.currentData()),
            restore_session=self.np_restore_chk.isChecked(),
            auto_save=self.np_auto_save_chk.isChecked(),
            auto_save_interval_seconds=self.np_auto_save_interval_spin.value(),
            large_file_preview_limit_bytes=self._settings.notepad.large_file_preview_limit_bytes,
            recent_files=list(self._settings.notepad.recent_files),
            recent_folders=list(self._settings.notepad.recent_folders),
        )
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
        self.cur_pw_field.clear_secret()
        self.new_pw_field.clear_secret()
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
        self.cur_pw_field.clear_secret()
        self.new_pw_field.clear_secret()

    def reject(self) -> None:
        """Clear sensitive inputs and dismiss floating toast timer before closing."""
        self.clear_sensitive_ui()
        super().reject()

    def accept(self) -> None:
        """Clear sensitive inputs and dismiss floating toast timer before accepting."""
        self.clear_sensitive_ui()
        super().accept()
