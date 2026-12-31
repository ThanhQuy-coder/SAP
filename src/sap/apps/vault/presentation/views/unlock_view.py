"""Unlock Vault screen with Multi-Vault selection, responsive layout, and SVG icons."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from sap.apps.vault.application import (
    AuthService,
    BackupService,
    ClipboardService,
    UnlockedSession,
    read_keyfile_bytes,
)
from sap.apps.vault.presentation.views.create_vault_dialog import CreateVaultDialog
from sap.apps.vault.presentation.views.recovery_dialog import RecoveryDialog
from sap.infrastructure.resources import resource_path
from sap.platform.settings_service import AppSettings, default_vaults_dir
from sap.presentation.components import PasswordField
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon
from sap.presentation.workers import WorkerRunnable, map_error_to_i18n_key, run_in_background


class UnlockView(QWidget):
    """Initial view for selecting, creating, importing, recovering, or unlocking a vault."""

    unlocked = Signal(object)
    language_toggled = Signal(str)
    theme_toggled = Signal(str)
    copy_secret_requested = Signal(str)

    def __init__(
        self,
        translator: Translator,
        auth_service: AuthService,
        backup_service: BackupService,
        clipboard_service: ClipboardService,
        settings: AppSettings,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._auth = auth_service
        self._backup = backup_service
        self._clipboard = clipboard_service
        self._settings = settings
        self._discard_unlock = False
        self._dialog: CreateVaultDialog | RecoveryDialog | None = None
        self._worker: WorkerRunnable | None = None
        self._requires_keyfile = False

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(8)

        # Top utility bar (lang/theme quick toggles)
        top_bar = QHBoxLayout()
        top_bar.addStretch()
        self.lang_btn = QPushButton(self)
        self.lang_btn.setIconSize(QSize(16, 16))
        self.theme_btn = QPushButton(self)
        self.theme_btn.setIconSize(QSize(16, 16))
        top_bar.addWidget(self.lang_btn)
        top_bar.addWidget(self.theme_btn)
        root.addLayout(top_bar)

        # Responsive scrollable center stage
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        stage = QWidget(scroll)
        stage_layout = QVBoxLayout(stage)
        stage_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        stage_layout.addStretch()

        self.card = QFrame(stage)
        self.card.setObjectName("Card")
        self.card.setMinimumWidth(0)
        self.card.setMaximumWidth(560)
        self.card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(28, 26, 28, 26)
        card_layout.setSpacing(10)

        logo_row = QHBoxLayout()
        logo_row.setSpacing(12)
        logo_lbl = QLabel(self.card)
        icon_path = resource_path("assets/icons/sap_shield.svg")
        if icon_path.is_file():
            logo_lbl.setPixmap(QIcon(str(icon_path)).pixmap(44, 44))
        self.title_lbl = QLabel(self.card)
        self.title_lbl.setObjectName("WorkspaceHeading")
        self.title_lbl.setWordWrap(True)
        self.title_lbl.setWordWrap(True)
        self.subtitle_lbl = QLabel(self.card)
        self.subtitle_lbl.setObjectName("MutedLabel")
        self.subtitle_lbl.setWordWrap(True)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(self.title_lbl)
        title_col.addWidget(self.subtitle_lbl)
        logo_row.addWidget(logo_lbl)
        logo_row.addLayout(title_col, stretch=1)
        card_layout.addLayout(logo_row)

        self.recent_lbl = QLabel(self.card)
        self.recent_combo = QComboBox(self.card)
        card_layout.addWidget(self.recent_lbl)
        card_layout.addWidget(self.recent_combo)

        self.path_lbl = QLabel(self.card)
        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        self.path_edit = QLineEdit(self.card)
        self.browse_btn = QPushButton(self.card)
        self.browse_btn.setIconSize(QSize(16, 16))
        path_row.addWidget(self.path_edit, stretch=1)
        path_row.addWidget(self.browse_btn)
        card_layout.addWidget(self.path_lbl)
        card_layout.addLayout(path_row)

        self.pw_lbl = QLabel(self.card)
        self.pw_field = PasswordField(
            translator,
            placeholder_key="unlock.password_placeholder",
            theme_name=settings.theme,
            parent=self.card,
        )
        card_layout.addWidget(self.pw_lbl)
        card_layout.addWidget(self.pw_field)

        self.keyfile_lbl = QLabel(self.card)
        self.keyfile_row_widget = QWidget(self.card)
        self.keyfile_row_widget.setObjectName("TransparentRow")
        kf_row = QHBoxLayout(self.keyfile_row_widget)
        kf_row.setContentsMargins(0, 0, 0, 0)
        kf_row.setSpacing(8)
        self.keyfile_edit = QLineEdit(self.keyfile_row_widget)
        self.keyfile_browse_btn = QPushButton(self.keyfile_row_widget)
        self.keyfile_browse_btn.setIconSize(QSize(16, 16))
        kf_row.addWidget(self.keyfile_edit, stretch=1)
        kf_row.addWidget(self.keyfile_browse_btn)
        card_layout.addWidget(self.keyfile_lbl)
        card_layout.addWidget(self.keyfile_row_widget)
        self.keyfile_lbl.hide()
        self.keyfile_row_widget.hide()

        self.status_lbl = QLabel(self.card)
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setWordWrap(True)
        card_layout.addWidget(self.status_lbl)

        self.unlock_btn = QPushButton(self.card)
        self.unlock_btn.setObjectName("PrimaryButton")
        self.unlock_btn.setIconSize(QSize(16, 16))
        self.unlock_btn.setMinimumHeight(36)
        card_layout.addWidget(self.unlock_btn)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(8)
        self.create_btn = QPushButton(self.card)
        self.create_btn.setIconSize(QSize(16, 16))
        self.import_btn = QPushButton(self.card)
        self.import_btn.setIconSize(QSize(16, 16))
        actions_row.addWidget(self.create_btn)
        actions_row.addWidget(self.import_btn)
        card_layout.addLayout(actions_row)

        self.recover_btn = QPushButton(self.card)
        self.recover_btn.setObjectName("LinkButton")
        self.recover_btn.setIconSize(QSize(15, 15))
        card_layout.addWidget(self.recover_btn)

        stage_layout.addWidget(self.card, alignment=Qt.AlignmentFlag.AlignCenter)
        stage_layout.addStretch()
        scroll.setWidget(stage)
        root.addWidget(scroll, stretch=1)

        self.refresh_recent_vaults(settings)

        self.lang_btn.clicked.connect(self._toggle_language)
        self.theme_btn.clicked.connect(self._toggle_theme)
        self.recent_combo.currentIndexChanged.connect(self._on_recent_selected)
        self.path_edit.textChanged.connect(lambda _: self._refresh_keyfile_visibility())
        self.browse_btn.clicked.connect(self._browse_vault)
        self.keyfile_browse_btn.clicked.connect(self._browse_keyfile)
        self.unlock_btn.clicked.connect(self._on_unlock)
        self.pw_field.return_pressed.connect(self._on_unlock)
        self.create_btn.clicked.connect(self._on_create_vault)
        self.import_btn.clicked.connect(self._on_import_vault)
        self.recover_btn.clicked.connect(self._on_recover)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        self._apply_icons()
        self._refresh_keyfile_visibility()

    def update_settings(self, settings: AppSettings) -> None:
        """Refresh displayed settings, theme icons, and recent vaults list."""
        self._settings = settings
        self.pw_field.set_theme(settings.theme)
        self.refresh_recent_vaults(settings)
        self._refresh_keyfile_visibility()
        self.retranslate_ui()
        self._apply_icons()

    def _apply_icons(self) -> None:
        theme = self._settings.theme
        self.lang_btn.setIcon(themed_icon("globe", theme, size=16))
        self.theme_btn.setIcon(themed_icon("sun" if theme == "dark" else "moon", theme, size=16))
        self.browse_btn.setIcon(themed_icon("folder", theme, size=16))
        self.keyfile_browse_btn.setIcon(themed_icon("folder", theme, size=16))
        self.unlock_btn.setIcon(themed_icon("unlock", theme, on_accent=True, size=16))
        self.create_btn.setIcon(themed_icon("plus", theme, size=16))
        self.import_btn.setIcon(themed_icon("download", theme, size=16))
        self.recover_btn.setIcon(themed_icon("key", theme, size=15))

    def refresh_recent_vaults(self, settings: AppSettings) -> None:
        """Populate recent vaults dropdown without losing current selection."""
        current_text = self.path_edit.text().strip()
        self.recent_combo.blockSignals(True)
        self.recent_combo.clear()
        for vault in settings.recent_vaults:
            self.recent_combo.addItem(Path(vault).name, vault)
        self.recent_combo.blockSignals(False)
        if not current_text and settings.recent_vaults:
            self.path_edit.setText(settings.recent_vaults[0])

    def retranslate_ui(self) -> None:
        """Refresh localized strings."""
        t = self._translator.t
        self.title_lbl.setText(t("unlock.title"))
        self.subtitle_lbl.setText(t("app.subtitle"))
        self.recent_lbl.setText(t("unlock.recent_label"))
        self.path_lbl.setText(t("unlock.vault_path_label"))
        self.browse_btn.setText(t("app.browse"))
        self.pw_lbl.setText(t("unlock.password_label"))
        self.keyfile_lbl.setText(t("sensitive_auth.keyfile_label"))
        self.keyfile_browse_btn.setText(t("app.browse"))
        self.unlock_btn.setText(t("unlock.submit_btn"))
        self.create_btn.setText(t("unlock.create_btn"))
        self.import_btn.setText(t("unlock.import_btn"))
        self.recover_btn.setText(t("unlock.recover_btn"))
        self.lang_btn.setText(
            "English (EN)" if self._translator.language == "vi" else "Tiếng Việt (VI)"
        )
        self.lang_btn.setToolTip(t("platform.cmd_toggle_language"))
        self.theme_btn.setText(
            t("settings.theme_light")
            if self._settings.theme == "dark"
            else t("settings.theme_dark")
        )

    def _toggle_language(self) -> None:
        next_lang = "en" if self._translator.language == "vi" else "vi"
        self.language_toggled.emit(next_lang)

    def _toggle_theme(self) -> None:
        next_theme = "light" if self._settings.theme == "dark" else "dark"
        self.theme_toggled.emit(next_theme)

    def _on_recent_selected(self, index: int) -> None:
        if index >= 0:
            val = self.recent_combo.itemData(index)
            if isinstance(val, str):
                self.path_edit.setText(val)

    def _browse_vault(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            self._translator.t("unlock.select_vault_title"),
            str(default_vaults_dir()),
            self._translator.t("unlock.select_vault_filter"),
        )
        if selected:
            self.path_edit.setText(selected)

    def _browse_keyfile(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            self._translator.t("sensitive_auth.keyfile_label"),
            "",
            "*.*",
        )
        if selected:
            self.keyfile_edit.setText(selected)

    def _set_busy(self, busy: bool) -> None:
        self.unlock_btn.setEnabled(not busy)
        self.keyfile_browse_btn.setEnabled(not busy)
        self.create_btn.setEnabled(not busy)
        self.import_btn.setEnabled(not busy)
        self.recover_btn.setEnabled(not busy)
        self.status_lbl.setText(self._translator.t("app.loading") if busy else "")

    def _refresh_keyfile_visibility(self) -> None:
        raw_path = self.path_edit.text().strip()
        required = False
        if raw_path:
            vault_path = Path(raw_path)
            if vault_path.is_file():
                required = self._auth.is_keyfile_required_for_path(vault_path)
        self._requires_keyfile = required
        self.keyfile_lbl.setVisible(required)
        self.keyfile_row_widget.setVisible(required)
        if not required:
            self.keyfile_edit.clear()

    def _on_unlock(self) -> None:
        # Return in the password field can fire even when the button is disabled.
        if not self.unlock_btn.isEnabled():
            return
        self._discard_unlock = False
        vault_path = Path(self.path_edit.text().strip())
        if not vault_path.is_file():
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("unlock.missing_vault_path"),
            )
            return
        self._refresh_keyfile_visibility()
        kf_path: Path | None = None
        if self._requires_keyfile:
            raw_kf = self.keyfile_edit.text().strip()
            if not raw_kf or not Path(raw_kf).is_file():
                QMessageBox.warning(
                    self,
                    self._translator.t("errors.title"),
                    self._translator.t("sensitive_auth.keyfile_required"),
                )
                return
            kf_path = Path(raw_kf)

        password = self.pw_field.text()
        self._set_busy(True)

        def _unlock_task(v_path: Path, pw: str, keyfile_path: Path | None) -> UnlockedSession:
            kf_bytes = read_keyfile_bytes(keyfile_path) if keyfile_path is not None else None
            return self._auth.unlock_with_password(v_path, pw, keyfile_bytes=kf_bytes)

        self._worker = run_in_background(
            _unlock_task,
            vault_path,
            password,
            kf_path,
            on_success=self._on_unlock_success,
            on_error=self._on_unlock_error,
        )

    def _on_unlock_success(self, result: object) -> None:
        self._worker = None
        if self._discard_unlock:
            if isinstance(result, UnlockedSession):
                self._auth.lock(result)
            self._set_busy(False)
            return
        self._set_busy(False)
        self.pw_field.clear_secret()
        if isinstance(result, UnlockedSession):
            self.unlocked.emit(result)

    def _on_unlock_error(self, exc: Exception) -> None:
        self._worker = None
        if self._discard_unlock:
            self._set_busy(False)
            return
        self._set_busy(False)
        self.pw_field.clear_secret()
        QMessageBox.critical(
            self,
            self._translator.t("errors.title"),
            self._translator.t(map_error_to_i18n_key(exc)),
        )

    def _exec_dialog(self, dlg: CreateVaultDialog | RecoveryDialog) -> int:
        self._dialog = dlg
        try:
            return dlg.exec()
        finally:
            self._dialog = None
            # Keep the shared repository exclusive until a rejected job drains.
            if dlg.worker_pending:
                self._set_busy(True)
                dlg.drained.connect(self._dialog_drained)

    def _dialog_drained(self) -> None:
        self._set_busy(False)

    def _on_create_vault(self) -> None:
        dlg = CreateVaultDialog(
            self._translator,
            self._auth,
            self._clipboard,
            theme_name=self._settings.theme,
            on_copy_secret=self.copy_secret_requested.emit,
            parent=self,
        )
        if self._exec_dialog(dlg) == QDialog.DialogCode.Accepted and dlg.created_result is not None:
            session = dlg.created_result.session
            dlg.created_result = None
            self.path_edit.setText(str(session.vault_path))
            self.unlocked.emit(session)

    def _on_import_vault(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            self._translator.t("unlock.select_vault_title"),
            "",
            self._translator.t("unlock.select_vault_filter"),
        )
        if not selected:
            return
        try:
            imported = self._backup.import_encrypted_vault(
                Path(selected),
                dest_dir=default_vaults_dir(),
            )
        except Exception as exc:
            QMessageBox.critical(
                self,
                self._translator.t("errors.title"),
                self._translator.t(map_error_to_i18n_key(exc)),
            )
            return

        self.path_edit.setText(str(imported))
        QMessageBox.information(
            self,
            self._translator.t("unlock.title"),
            self._translator.t("unlock.import_success"),
        )

    def _on_recover(self) -> None:
        dlg = RecoveryDialog(
            self._translator,
            self._auth,
            self._clipboard,
            initial_vault_path=self.path_edit.text().strip(),
            theme_name=self._settings.theme,
            on_copy_secret=self.copy_secret_requested.emit,
            parent=self,
        )
        if (
            self._exec_dialog(dlg) == QDialog.DialogCode.Accepted
            and dlg.recovered_session is not None
        ):
            session = dlg.recovered_session
            dlg.recovered_session = None
            self.path_edit.setText(str(session.vault_path))
            self.unlocked.emit(session)

    def clear_sensitive_ui(self) -> None:
        """Invalidate pending authentication before clearing the form."""
        self._discard_unlock = True
        if self._dialog is not None:
            self._dialog.reject()
        self.pw_field.clear_secret()
        self.keyfile_edit.clear()
        self._refresh_keyfile_visibility()
