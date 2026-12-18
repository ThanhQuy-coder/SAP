"""Isolated Password Vault module adapter for SAP's Multi-App Platform Shell."""

from __future__ import annotations

from dataclasses import replace
from functools import partial

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QDialog, QStackedWidget, QVBoxLayout, QWidget

from sap.application import (
    AppSettings,
    AuditService,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SecurityAuditReport,
    SettingsService,
    UnlockedSession,
)
from sap.core.interfaces import QuickUnlockPort, SessionMonitorPort
from sap.core.models import VaultEntry
from sap.platform.app_module import CommandAction, ModuleBadge
from sap.presentation.i18n import Translator
from sap.presentation.views.audit_dialog import AuditDialog
from sap.presentation.views.entry_dialog import EntryDialog
from sap.presentation.views.generator_dialog import GeneratorDialog
from sap.presentation.views.main_vault_view import MainVaultView
from sap.presentation.views.sensitive_auth_dialog import SensitiveAuthDialog
from sap.presentation.views.settings_dialog import SettingsDialog
from sap.presentation.views.unlock_view import UnlockView
from sap.presentation.workers.background import WorkerRunnable, run_in_background


class VaultModule(QWidget):
    """Self-contained Password Vault module with an isolated lock & DEK-wipe lifecycle."""

    _os_lock_signal = Signal()
    badge_changed = Signal()
    language_requested = Signal(str)
    theme_requested = Signal(str)
    settings_updated = Signal(object)
    unlock_requested = Signal()

    def __init__(
        self,
        *,
        translator: Translator,
        settings_service: SettingsService,
        settings: AppSettings,
        auth_service: AuthService,
        entry_service: EntryService,
        clipboard_service: ClipboardService,
        backup_service: BackupService,
        session_monitor: SessionMonitorPort,
        quick_unlock: QuickUnlockPort | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._settings_svc = settings_service
        self._settings = settings
        self._auth = auth_service
        self._entries = entry_service
        self._clipboard = clipboard_service
        self._backup = backup_service
        self._session_monitor = session_monitor
        self._quick_unlock = quick_unlock
        self._session: UnlockedSession | None = None
        self._open_dialogs: list[QDialog] = []
        self._clip_remaining_s = 0
        self._audit_running = False
        self._audit_worker: WorkerRunnable | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.stack = QStackedWidget(self)
        layout.addWidget(self.stack)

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
            verify_action_cb=self.verify_protected_action,
            parent=self.stack,
        )
        self.stack.addWidget(self.unlock_view)
        self.stack.addWidget(self.vault_view)

        # Isolated Vault security timers
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self.lock_vault)

        self._sensitive_timer = QTimer(self)
        self._sensitive_timer.setSingleShot(True)
        self._sensitive_timer.timeout.connect(self._on_sensitive_window_expired)

        self._clipboard_timer = QTimer(self)
        self._clipboard_timer.setInterval(1000)
        self._clipboard_timer.timeout.connect(self._on_clipboard_tick)

        # Wire OS session lock / sleep monitor cleanly to VaultModule only
        self._os_lock_signal.connect(self.lock_vault, Qt.ConnectionType.QueuedConnection)
        self._session_monitor.start(self._os_lock_signal.emit)

        self.unlock_view.unlocked.connect(self._on_vault_unlocked)
        self.unlock_view.language_toggled.connect(self.language_requested.emit)
        self.unlock_view.theme_toggled.connect(self.theme_requested.emit)
        self.unlock_view.copy_secret_requested.connect(self._on_copy_secret)

        self.vault_view.lock_requested.connect(self.lock_vault)
        self.vault_view.copy_secret_requested.connect(self._on_copy_secret)
        self.vault_view.open_generator_requested.connect(self._on_open_generator)
        self.vault_view.open_settings_requested.connect(self.open_settings)
        self.vault_view.open_entry_editor_requested.connect(self._on_open_entry_editor)
        self.vault_view.audit_requested.connect(self._on_show_audit_placeholder)

    @property
    def module_id(self) -> str:
        """Unique stable module identifier."""
        return "vault"

    @property
    def title_key(self) -> str:
        """i18n translation key for the Vault module."""
        return "platform.module_vault"

    @property
    def icon_name(self) -> str:
        """SVG icon stem representing Password Vault."""
        return "shield_check"

    @property
    def session(self) -> UnlockedSession | None:
        """Return active unlocked session if Vault is currently unlocked."""
        return self._session

    @property
    def is_unlocked(self) -> bool:
        """Return True when a live unlocked Vault session is active."""
        return self._session is not None and not self._session.is_locked

    def widget(self) -> QWidget:
        """Return this module's root QWidget."""
        return self

    def on_activate(self) -> None:
        """Focus appropriate input when user switches into Vault."""
        if self.is_unlocked:
            self.record_user_activity()
            self.vault_view.search_edit.setFocus()
        else:
            self.unlock_view.pw_field.line_edit.setFocus()

    def on_deactivate(self) -> None:
        """Leave Vault background idle timer running without interrupting other apps."""

    def on_theme_changed(self, theme_name: str) -> None:
        """Sync Vault subviews with the active Dark/Light theme."""
        self._settings.theme = theme_name
        self.unlock_view.update_settings(self._settings)
        self.vault_view.set_theme(theme_name)

    def on_language_changed(self, language: str) -> None:
        """Sync Vault subviews after a live language switch."""
        self._settings.language = language
        self.unlock_view.update_settings(self._settings)
        self.badge_changed.emit()

    def on_settings_updated(self, settings: AppSettings) -> None:
        """Apply updated AppSettings (auto-lock, clipboard clear, theme)."""
        self._settings = settings
        self.unlock_view.update_settings(settings)
        self.vault_view.set_theme(settings.theme)
        self.record_user_activity()

    def command_actions(self) -> list[CommandAction]:
        """Expose Vault commands for the platform Command Palette."""
        t = self._translator.t
        cat = t("platform.cmd_category_vault")
        actions: list[CommandAction] = []
        if self.is_unlocked:
            actions.extend(
                [
                    CommandAction(
                        action_id="vault.lock",
                        title=t("platform.cmd_lock_vault"),
                        shortcut="Ctrl+Alt+L",
                        callback=self.lock_vault,
                        category=cat,
                    ),
                    CommandAction(
                        action_id="vault.new_entry",
                        title=t("vault.new_btn"),
                        shortcut="Ctrl+N",
                        callback=lambda: self._on_open_entry_editor(None),
                        category=cat,
                    ),
                    CommandAction(
                        action_id="vault.generator",
                        title=t("vault.generator_btn"),
                        callback=self._on_open_generator,
                        category=cat,
                    ),
                    CommandAction(
                        action_id="vault.audit",
                        title=t("vault.audit_btn"),
                        callback=self._on_show_audit_placeholder,
                        category=cat,
                    ),
                ]
            )
        return actions

    def badge_state(self) -> ModuleBadge:
        """Return locked/unlocked status pill for the Activity Rail."""
        t = self._translator.t
        if self.is_unlocked:
            return ModuleBadge(
                text=t("platform.vault_unlocked_badge"),
                tone="unlocked",
                tooltip=t("platform.vault_unlocked_tooltip"),
            )
        return ModuleBadge(
            text=t("platform.vault_locked_badge"),
            tone="locked",
            tooltip=t("platform.vault_locked_tooltip"),
        )

    def can_close(self) -> bool:
        """Vault always supports deterministic auto-lock on close."""
        return True

    def shutdown(self) -> None:
        """Lock Vault, zero DEK RAM, and stop Win32 session monitor."""
        self.lock_vault()
        self._session_monitor.stop()

    def on_window_minimized(self) -> None:
        """Lock Vault independently on minimize when configured."""
        if self._settings.lock_on_minimize:
            self.lock_vault()

    def record_user_activity(self) -> None:
        """Reset Vault idle timer only while a Vault session is unlocked."""
        if self.is_unlocked:
            self._idle_timer.start(self._settings.auto_lock_minutes * 60_000)

    def open_settings(self) -> None:
        """Open SettingsDialog bound to the current Vault session if unlocked."""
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
        dlg.settings_applied.connect(self._on_dialog_settings_applied)
        dlg.vault_mutated.connect(self.vault_view.refresh_entries)
        dlg.unlock_vault_requested.connect(self.unlock_requested.emit)
        self._track_and_exec_dialog(dlg)

    def authorize_sensitive_access(self) -> bool:
        """Require Master Password re-auth every 2 minutes after Quick Unlock."""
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
            self.vault_view.refresh_selected_detail()
            return True
        return False

    def verify_protected_action(self, prompt_key: str) -> bool:
        """Always require fresh Master Password (+ Keyfile if 2FA) for a protected action."""
        if self._session is None or self._session.is_locked:
            return False
        dlg = SensitiveAuthDialog(
            self._translator,
            self._auth,
            self._session,
            theme_name=self._settings.theme,
            prompt_key=prompt_key,
            update_sensitive_window=False,
            parent=self,
        )
        return (
            self._track_and_exec_dialog(dlg) == QDialog.DialogCode.Accepted
            and self._session is not None
            and not self._session.is_locked
        )

    def lock_vault(self) -> None:
        """Close Vault modals, clear UI/clipboard, zero DEK, and show UnlockView."""
        self._idle_timer.stop()
        self._sensitive_timer.stop()
        self._clipboard_timer.stop()
        self._clipboard.clear_if_matches()
        self._audit_running = False
        self._audit_worker = None
        self.vault_view.audit_btn.setEnabled(True)

        for dlg in reversed(list(self._open_dialogs)):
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
        self.badge_changed.emit()

    def _on_vault_unlocked(self, session: object) -> None:
        if not isinstance(session, UnlockedSession):
            return
        self._session = session
        self._settings.add_recent_vault(session.vault_path)
        self._settings_svc.save(self._settings)
        self.unlock_view.update_settings(self._settings)
        self.vault_view.set_session(session)
        self.stack.setCurrentWidget(self.vault_view)
        self.record_user_activity()
        self.badge_changed.emit()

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
            on_copy_secret=self._on_copy_secret,
            parent=self,
        )
        self._track_and_exec_dialog(dlg)

    def _on_sensitive_window_expired(self) -> None:
        """Re-mask revealed fields and notes when the 2-minute window expires."""
        self.vault_view.mask_sensitive_fields()
        for dlg in list(self._open_dialogs):
            if hasattr(dlg, "mask_sensitive_ui"):
                dlg.mask_sensitive_ui()

    def _on_open_entry_editor(self, entry: object) -> None:
        if self._session is None:
            return
        existing = entry if isinstance(entry, VaultEntry) else None
        if existing is not None and not self.authorize_sensitive_access():
            return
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
            verify_action_cb=self.verify_protected_action,
            on_copy_secret=self._on_copy_secret,
            parent=self,
        )
        if (
            self._track_and_exec_dialog(dlg) == QDialog.DialogCode.Accepted
            and dlg.form_data is not None
        ):
            if self._session is None or self._session.is_locked:
                return
            data = dlg.form_data
            if existing is None:
                created = self._entries.create_entry(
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
                target_entry_id = created.entry_id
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
                target_entry_id = existing.entry_id
            self.vault_view.refresh_entries(select_entry_id=target_entry_id)

    def _on_dialog_settings_applied(self, new_settings: object) -> None:
        if isinstance(new_settings, AppSettings):
            self._settings = new_settings
            self.settings_updated.emit(new_settings)

    @staticmethod
    def _run_audit_on_snapshot(entries_snapshot: list[VaultEntry]) -> SecurityAuditReport:
        try:
            return AuditService().audit_entries(entries_snapshot)
        finally:
            for entry in entries_snapshot:
                entry.password = ""
                entry.notes = ""
                entry.totp_secret = ""
            entries_snapshot.clear()

    def _on_show_audit_placeholder(self) -> None:
        if self._session is None or self._session.is_locked or self._audit_running:
            return
        target_session = self._session
        snapshot = [
            replace(entry) for entry in target_session.list_entries() if entry.deleted_at is None
        ]
        self._audit_running = True
        self.vault_view.audit_btn.setEnabled(False)
        self._audit_worker = run_in_background(
            self._run_audit_on_snapshot,
            snapshot,
            on_success=partial(self._on_audit_ready, target_session),
            on_error=lambda _exc: self._on_audit_failed(),
        )

    def _on_audit_ready(self, target_session: UnlockedSession, report: object) -> None:
        self._audit_running = False
        self._audit_worker = None
        self.vault_view.audit_btn.setEnabled(True)
        if self._session is not target_session or target_session.is_locked:
            return
        if not isinstance(report, SecurityAuditReport):
            return
        dlg = AuditDialog(
            self._translator,
            report,
            theme_name=self._settings.theme,
            parent=self,
        )
        self._track_and_exec_dialog(dlg)

    def _on_audit_failed(self) -> None:
        self._audit_running = False
        self._audit_worker = None
        self.vault_view.audit_btn.setEnabled(True)
