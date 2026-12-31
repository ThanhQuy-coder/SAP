"""SecurityPage layout and translated labels."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from sap.apps.vault.core.models import CipherAlgorithm
from sap.presentation.components import (
    FlowLayout,
    PasswordField,
    StrengthMeter,
)
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


class SecurityPage(QWidget):
    def __init__(self, translator: Translator, theme_name: str, parent: QWidget) -> None:
        super().__init__(parent)
        self._translator = translator
        sec_outer = QVBoxLayout(self)
        sec_outer.setContentsMargins(0, 0, 0, 0)
        sec_scroll = QScrollArea(self)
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

    def retranslate_ui(self) -> None:
        t = self._translator.t
        self.sec_locked_lbl.setText(t("settings.sec_locked_notice"))
        self.sec_unlock_btn.setText(t("settings.sec_unlock_now_btn"))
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

    def set_controls_state(self, *, unlocked: bool, busy: bool) -> None:
        enabled = (not busy) and unlocked
        self.sec_locked_banner.setVisible(not unlocked)
        self.sec_content_host.setVisible(unlocked)
        self.sec_unlock_btn.setEnabled(not busy)
        self.cipher_combo.setEnabled(enabled)
        self.reencrypt_btn.setEnabled(enabled)
        self.pw_group.setEnabled(enabled)
        self.backup_group.setEnabled(enabled)
        self.keyfile_group.setEnabled(enabled)

    def clear_passwords(self) -> None:
        self.cur_pw_field.clear_secret()
        self.new_pw_field.clear_secret()
