"""Main application window coordinating views, timers, themes, and lock lifecycle."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow, QStackedWidget

from sap.application import (
    AppSettings,
    AuditService,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
    UnlockedSession,
)
from sap.core.interfaces import QuickUnlockPort, SessionMonitorPort
from sap.core.models import VaultEntry
from sap.infrastructure.resources import resource_path
from sap.presentation.i18n import Translator
from sap.presentation.themes import load_stylesheet
from sap.presentation.views.audit_dialog import AuditDialog
from sap.presentation.views.entry_dialog import EntryDialog
from sap.presentation.views.generator_dialog import GeneratorDialog
from sap.presentation.views.main_vault_view import MainVaultView
from sap.presentation.views.sensitive_auth_dialog import SensitiveAuthDialog
from sap.presentation.views.settings_dialog import SettingsDialog
from sap.presentation.views.unlock_view import UnlockView


class MainWindow(QMainWindow):
    """Top-level SAP window orchestrating Unlock <-> MainVault, Auto-Lock, and Clipboard."""

    _os_lock_signal = Signal()

    def __init__(
        self,
        *,
        translator: Translator,
        settings_service: SettingsService,
        auth_service: AuthService,
        entry_service: EntryService,
        clipboard_service: ClipboardService,
        backup_service: BackupService,
        session_monitor: SessionMonitorPort,
        quick_unlock: QuickUnlockPort | None = None,
    ) -> None:
        super().__init__()
        self._translator = translator
        self._settings_svc = settings_service
        self._settings: AppSettings = settings_service.load()
        self._auth = auth_service
        self._entries = entry_service
        self._clipboard = clipboard_service
        self._backup = backup_service
        self._session_monitor = session_monitor
        self._quick_unlock = quick_unlock
        self._session: UnlockedSession | None = None
        self._open_dialogs: list[QDialog] = []
        self._clip_remaining_s = 0

        self.setMinimumSize(880, 580)
        self.resize(1180, 720)
        icon_path = resource_path("assets/icons/sap_shield.svg")
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._translator.set_language(self._settings.language)
        self._apply_theme(self._settings.theme)

        self.stack = QStackedWidget(self)
        self.setCentralWidget(self.stack)

        self.unlock_view = UnlockView(
            translator,
            auth_service,
            backup_service,
            clipboard_service,
            self._settings,
            quick_unlock=quick_unlock,
            parent=self.stack,
        )
        self.vault_view = MainVaultView(
            translator,
            entry_service,
            theme_name=self._settings.theme,
            authorize_sensitive_cb=self.authorize_sensitive_access,
            parent=self.stack,
        )
        self.stack.addWidget(self.unlock_view)
        self.stack.addWidget(self.vault_view)

        # Timers
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self.lock_vault)

        self._sensitive_timer = QTimer(self)
        self._sensitive_timer.setSingleShot(True)
        self._sensitive_timer.timeout.connect(self._on_sensitive_window_expired)

        self._clipboard_timer = QTimer(self)
        self._clipboard_timer.setInterval(1000)
        self._clipboard_timer.timeout.connect(self._on_clipboard_tick)

        # Wiring
        self._os_lock_signal.connect(self.lock_vault, Qt.ConnectionType.QueuedConnection)
        self._session_monitor.start(self._os_lock_signal.emit)

        self.unlock_view.unlocked.connect(self._on_vault_unlocked)
        self.unlock_view.language_toggled.connect(self._on_quick_language)
        self.unlock_view.theme_toggled.connect(self._on_quick_theme)

        self.vault_view.lock_requested.connect(self.lock_vault)
        self.vault_view.copy_secret_requested.connect(self._on_copy_secret)
        self.vault_view.open_generator_requested.connect(self._on_open_generator)
        self.vault_view.open_settings_requested.connect(self._on_open_settings)
        self.vault_view.open_entry_editor_requested.connect(self._on_open_entry_editor)
        self.vault_view.audit_requested.connect(self._on_show_audit_placeholder)

        self._translator.language_changed.connect(self._retranslate_title)
        self._retranslate_title()

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def _retranslate_title(self) -> None:
        self.setWindowTitle(
            f"{self._translator.t('app.name')} — {self._translator.t('app.subtitle')}"
        )

    def _apply_theme(self, theme_name: str) -> None:
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setStyleSheet(load_stylesheet(theme_name))

    def _on_quick_language(self, lang: str) -> None:
        self._settings.language = lang
        self._settings_svc.save(self._settings)
        self._translator.set_language(lang)
        self.unlock_view.update_settings(self._settings)

    def _on_quick_theme(self, theme: str) -> None:
        self._settings.theme = theme
        self._settings_svc.save(self._settings)
        self._apply_theme(theme)
        self.unlock_view.update_settings(self._settings)
        self.vault_view.set_theme(theme)

    def _on_vault_unlocked(self, session: object) -> None:
        if not isinstance(session, UnlockedSession):
            return
        self._session = session
        self._settings.add_recent_vault(session.vault_path)
        self._settings_svc.save(self._settings)
        self.unlock_view.update_settings(self._settings)
        self.vault_view.set_session(session)
        self.stack.setCurrentWidget(self.vault_view)
        self._reset_idle_timer()

    def _reset_idle_timer(self) -> None:
        if self._session is not None and not self._session.is_locked:
            self._idle_timer.start(self._settings.auto_lock_minutes * 60_000)

    def _on_copy_secret(self, secret: str) -> None:
        self._clipboard.copy_secret(secret)
        self._clip_remaining_s = self._settings.clipboard_clear_seconds
        self.vault_view.copy_toast.show_countdown(self._clip_remaining_s)
        self._clipboard_timer.start()

    def _on_clipboard_tick(self) -> None:
        self._clip_remaining_s -= 1
        if self._clip_remaining_s > 0:
            self.vault_view.copy_toast.show_countdown(self._clip_remaining_s)
            return
        self._clipboard_timer.stop()
        cleared = self._clipboard.clear_if_matches()
        if cleared:
            self.vault_view.copy_toast.show_cleared()
        else:
            self.vault_view.copy_toast.reset()

    def _track_and_exec_dialog(self, dlg: QDialog) -> int:
        self._open_dialogs.append(dlg)
        try:
            return dlg.exec()
        finally:
            if dlg in self._open_dialogs:
                self._open_dialogs.remove(dlg)

    def _on_open_generator(self) -> None:
        dlg = GeneratorDialog(
            self._translator,
            self._clipboard,
            theme_name=self._settings.theme,
            parent=self,
        )
        self._track_and_exec_dialog(dlg)

    def _on_sensitive_window_expired(self) -> None:
        """Automatically re-mask revealed password fields when the 5-minute window expires."""
        self.vault_view.mask_sensitive_fields()
        for dlg in list(self._open_dialogs):
            if hasattr(dlg, "mask_sensitive_ui"):
                dlg.mask_sensitive_ui()

    def authorize_sensitive_access(self) -> bool:
        """Require Master Password re-auth every 5 minutes after Quick Unlock."""
        if self._session is None or self._session.is_locked:
            return False
        if not self._session.requires_sensitive_reauth():
            return True

        dlg = SensitiveAuthDialog(
            self._translator,
            self._auth,
            self._session,
            theme_name=self._settings.theme,
            parent=self,
        )
        if (
            self._track_and_exec_dialog(dlg) == QDialog.DialogCode.Accepted
            and not self._session.requires_sensitive_reauth()
        ):
            remaining_ms = max(1000, self._session.remaining_sensitive_auth_seconds() * 1000)
            self._sensitive_timer.start(remaining_ms)
            return True
        return False

    def _on_open_entry_editor(self, entry: object) -> None:
        if self._session is None:
            return
        existing = entry if isinstance(entry, VaultEntry) else None
        initial_category = (
            None if existing is not None else self.vault_view.current_category_filter()
        )
        dlg = EntryDialog(
            self._translator,
            self._clipboard,
            theme_name=self._settings.theme,
            existing=existing,
            categories=self._entries.list_categories(self._session),
            initial_category=initial_category,
            authorize_sensitive_cb=self.authorize_sensitive_access,
            parent=self,
        )
        if (
            self._track_and_exec_dialog(dlg) == QDialog.DialogCode.Accepted
            and dlg.form_data is not None
        ):
            data = dlg.form_data
            if existing is None:
                self._entries.create_entry(
                    self._session,
                    title=data.title,
                    category=data.category,
                    tags=data.tags,
                    username=data.username,
                    password=data.password,
                    url=data.url,
                    notes=data.notes,
                    favorite=data.favorite,
                    totp_secret=data.totp_secret,
                )
            else:
                self._entries.update_entry(
                    self._session,
                    existing.entry_id,
                    title=data.title,
                    category=data.category,
                    tags=data.tags,
                    username=data.username,
                    password=data.password,
                    url=data.url,
                    notes=data.notes,
                    favorite=data.favorite,
                    totp_secret=data.totp_secret,
                )
            self.vault_view.refresh_entries()

    def _on_open_settings(self) -> None:
        dlg = SettingsDialog(
            self._translator,
            self._settings_svc,
            self._settings,
            self._auth,
            self._backup,
            session=self._session,
            quick_unlock=self._quick_unlock,
            parent=self,
        )
        dlg.settings_applied.connect(self._on_settings_applied)
        dlg.vault_mutated.connect(self.vault_view.refresh_entries)
        self._track_and_exec_dialog(dlg)

    def _on_settings_applied(self, new_settings: object) -> None:
        if isinstance(new_settings, AppSettings):
            self._settings = new_settings
            self._translator.set_language(new_settings.language)
            self._apply_theme(new_settings.theme)
            self.unlock_view.update_settings(new_settings)
            self.vault_view.set_theme(new_settings.theme)
            self._reset_idle_timer()

    def _on_show_audit_placeholder(self) -> None:
        if self._session is None:
            return
        report = AuditService().audit_session(self._session)
        dlg = AuditDialog(
            self._translator,
            report,
            theme_name=self._settings.theme,
            parent=self,
        )
        self._track_and_exec_dialog(dlg)

    def lock_vault(self) -> None:
        """Close open modals, clear UI/clipboard, zero DEK, and return to UnlockView."""
        self._idle_timer.stop()
        self._sensitive_timer.stop()
        self._clipboard_timer.stop()
        self._clipboard.clear_if_matches()

        for dlg in list(self._open_dialogs):
            if hasattr(dlg, "clear_sensitive_ui"):
                dlg.clear_sensitive_ui()
            dlg.reject()
        self._open_dialogs.clear()

        self.vault_view.set_session(None)
        if self._session is not None:
            self._auth.lock(self._session)
            self._session = None

        self.unlock_view.clear_sensitive_ui()
        self.stack.setCurrentWidget(self.unlock_view)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Reset idle auto-lock timer on user input while vault is unlocked."""
        if event.type() in {
            QEvent.Type.KeyPress,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseMove,
            QEvent.Type.Wheel,
        }:
            self._reset_idle_timer()
        return super().eventFilter(watched, event)

    def changeEvent(self, event: QEvent) -> None:
        """Lock vault on minimize when configured in settings."""
        if (
            event.type() == QEvent.Type.WindowStateChange
            and self._settings.lock_on_minimize
            and bool(self.windowState() & Qt.WindowState.WindowMinimized)
        ):
            self.lock_vault()
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Ensure RAM cleanup, clipboard check, and session monitor shutdown on exit."""
        self.lock_vault()
        self._session_monitor.stop()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        super().closeEvent(event)
