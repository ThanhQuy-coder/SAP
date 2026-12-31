"""Modal Master Password re-authentication dialog for Quick Unlock sensitive access."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sap.apps.vault.application import AuthService, UnlockedSession, read_keyfile_bytes
from sap.presentation.components import PasswordField
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon
from sap.presentation.workers import WorkerRunnable, map_error_to_i18n_key, run_in_background


class SensitiveAuthDialog(QDialog):
    """Prompts for Master Password (plus optional Keyfile) for protected Vault actions."""

    def __init__(
        self,
        translator: Translator,
        auth_service: AuthService,
        session: UnlockedSession,
        *,
        theme_name: str = "dark",
        prompt_key: str = "sensitive_auth.prompt_edit_secret",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._auth = auth_service
        self._session = session
        self._theme_name = theme_name
        self._prompt_key = prompt_key
        self._worker: WorkerRunnable | None = None
        self._has_keyfile = auth_service.is_keyfile_enabled()

        self.setMinimumSize(460, 220)
        self.resize(500, 260)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        self.banner_lbl = QLabel(self)
        self.banner_lbl.setWordWrap(True)
        root.addWidget(self.banner_lbl)

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)

        self.pw_lbl = QLabel(self)
        self.pw_field = PasswordField(
            translator,
            placeholder_key="unlock.password_placeholder",
            theme_name=theme_name,
            parent=self,
        )
        form.addRow(self.pw_lbl, self.pw_field)

        self.keyfile_lbl = QLabel(self)
        keyfile_box = QWidget(self)
        keyfile_box.setObjectName("TransparentRow")
        kf_row = QHBoxLayout(keyfile_box)
        kf_row.setContentsMargins(0, 0, 0, 0)
        kf_row.setSpacing(8)
        self.keyfile_edit = QLineEdit(keyfile_box)
        self.keyfile_browse_btn = QPushButton(keyfile_box)
        self.keyfile_browse_btn.setIcon(themed_icon("folder", theme_name, size=16))
        self.keyfile_browse_btn.setIconSize(QSize(16, 16))
        self.keyfile_browse_btn.setMinimumHeight(34)
        kf_row.addWidget(self.keyfile_edit, stretch=1)
        kf_row.addWidget(self.keyfile_browse_btn)
        form.addRow(self.keyfile_lbl, keyfile_box)
        self.keyfile_lbl.setVisible(self._has_keyfile)
        keyfile_box.setVisible(self._has_keyfile)

        root.addLayout(form)

        self.status_lbl = QLabel(self)
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setWordWrap(True)
        root.addWidget(self.status_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()
        self.cancel_btn = QPushButton(self)
        self.cancel_btn.setIcon(themed_icon("x", theme_name, size=16))
        self.cancel_btn.setIconSize(QSize(16, 16))
        self.cancel_btn.setMinimumHeight(36)
        self.verify_btn = QPushButton(self)
        self.verify_btn.setObjectName("PrimaryButton")
        self.verify_btn.setIcon(themed_icon("key", theme_name, on_accent=True, size=16))
        self.verify_btn.setIconSize(QSize(16, 16))
        self.verify_btn.setMinimumHeight(36)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.verify_btn)
        root.addLayout(btn_row)

        self.keyfile_browse_btn.clicked.connect(self._choose_keyfile)
        self.pw_field.return_pressed.connect(self._on_verify)
        self.cancel_btn.clicked.connect(self.reject)
        self.verify_btn.clicked.connect(self._on_verify)
        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        self.pw_field.line_edit.setFocus()

    def retranslate_ui(self) -> None:
        """Update localized dialog labels."""
        t = self._translator.t
        self.setWindowTitle(t("sensitive_auth.title"))
        self.banner_lbl.setText(t(self._prompt_key))
        self.pw_lbl.setText(t("sensitive_auth.password_label"))
        self.keyfile_lbl.setText(t("sensitive_auth.keyfile_label"))
        self.keyfile_browse_btn.setText(t("app.browse"))
        self.cancel_btn.setText(t("app.cancel"))
        self.verify_btn.setText(t("sensitive_auth.verify_btn"))

    def _choose_keyfile(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            self._translator.t("sensitive_auth.keyfile_label"),
            "",
            "*.*",
        )
        if selected:
            self.keyfile_edit.setText(selected)

    def _set_busy(self, busy: bool) -> None:
        self.verify_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(not busy)
        self.pw_field.setEnabled(not busy)
        self.status_lbl.setText(self._translator.t("app.loading") if busy else "")

    def _on_verify(self) -> None:
        password = self.pw_field.text()
        if not password:
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("errors.invalid_credentials"),
            )
            return

        kf_path: Path | None = None
        if self._has_keyfile:
            kf_path = Path(self.keyfile_edit.text().strip())
            if not kf_path.is_file():
                QMessageBox.warning(
                    self,
                    self._translator.t("errors.title"),
                    self._translator.t("sensitive_auth.keyfile_required"),
                )
                return

        self._set_busy(True)

        def _verify_task(
            sess: UnlockedSession,
            pw: str,
            keyfile_path: Path | None,
        ) -> None:
            kf_bytes = read_keyfile_bytes(keyfile_path) if keyfile_path is not None else None
            self._auth.require_master_password(sess, pw, keyfile_bytes=kf_bytes)

        self._worker = run_in_background(
            _verify_task,
            self._session,
            password,
            kf_path,
            on_success=self._on_verified,
            on_error=self._on_error,
        )

    def _on_verified(self, _: object) -> None:
        self._set_busy(False)
        self.pw_field.clear_secret()
        if self._session.is_locked:
            self.reject()
            return
        self.accept()

    def _on_error(self, exc: Exception) -> None:
        self._set_busy(False)
        self.pw_field.clear_secret()
        QMessageBox.critical(
            self,
            self._translator.t("errors.title"),
            self._translator.t(map_error_to_i18n_key(exc)),
        )
        self.pw_field.line_edit.setFocus()

    def clear_sensitive_ui(self) -> None:
        """Scrub typed Master Password and Keyfile path before closing."""
        self.pw_field.clear_secret()
        self.keyfile_edit.clear()

    def reject(self) -> None:
        """Clear sensitive inputs when the dialog is canceled or dismissed."""
        self.clear_sensitive_ui()
        super().reject()
