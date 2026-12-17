"""Main application window facade integrating MainShellWindow and VaultModule."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QStackedWidget

from sap.application import (
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
    UnlockedSession,
)
from sap.core.interfaces import QuickUnlockPort, SessionMonitorPort
from sap.platform.shell_window import MainShellWindow
from sap.presentation.i18n import Translator
from sap.presentation.views.main_vault_view import MainVaultView
from sap.presentation.views.unlock_view import UnlockView

if TYPE_CHECKING:
    from sap.platform.vault_module import VaultModule


class MainWindow(MainShellWindow):
    """Backward-compatible top-level SAP shell window pre-wired with VaultModule."""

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
        settings = settings_service.load()
        super().__init__(
            translator=translator,
            settings_service=settings_service,
            settings=settings,
        )
        from sap.platform.vault_module import VaultModule

        self.vault_module: VaultModule = VaultModule(
            translator=translator,
            settings_service=settings_service,
            settings=self.settings,
            auth_service=auth_service,
            entry_service=entry_service,
            clipboard_service=clipboard_service,
            backup_service=backup_service,
            session_monitor=session_monitor,
            quick_unlock=quick_unlock,
            parent=self,
        )
        self.register_module(self.vault_module)

    @property
    def stack(self) -> QStackedWidget:
        """Expose VaultModule's inner Unlock <-> Vault stack."""
        return self.vault_module.stack

    @property
    def unlock_view(self) -> UnlockView:
        """Expose VaultModule's UnlockView."""
        return self.vault_module.unlock_view

    @property
    def vault_view(self) -> MainVaultView:
        """Expose VaultModule's MainVaultView."""
        return self.vault_module.vault_view

    @property
    def _session(self) -> UnlockedSession | None:
        """Expose current unlocked Vault session if active."""
        return self.vault_module.session

    def _on_quick_language(self, lang: str) -> None:
        self.apply_language(lang)

    def _on_quick_theme(self, theme: str) -> None:
        self.apply_theme(theme)

    def _on_sensitive_window_expired(self) -> None:
        self.vault_module._on_sensitive_window_expired()

    def authorize_sensitive_access(self) -> bool:
        """Delegate 2-minute Quick Unlock re-auth to VaultModule."""
        return self.vault_module.authorize_sensitive_access()

    def verify_protected_action(self, prompt_key: str) -> bool:
        """Delegate mandatory per-action Master Key verification to VaultModule."""
        return self.vault_module.verify_protected_action(prompt_key)

    def lock_vault(self) -> None:
        """Lock VaultModule cleanly without affecting other platform modules."""
        self.vault_module.lock_vault()
