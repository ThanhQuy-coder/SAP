"""Vault user actions. Read the current session from the view on each invocation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QMessageBox

from sap.apps.vault.core.exceptions import StorageError
from sap.apps.vault.core.models import VaultEntry

if TYPE_CHECKING:
    from sap.apps.vault.presentation.views.main_vault_view import MainVaultView


class VaultCommands:
    def __init__(self, view: MainVaultView) -> None:
        # A modal prompt may process a lock event. Never cache the unlocked session here.
        self._view = view

    def verify_protected_action(self, prompt_key: str) -> bool:
        if self._view._session is None or self._view._session.is_locked:
            return False
        if self._view._verify_action_cb is None:
            return False
        return bool(self._view._verify_action_cb(prompt_key))

    def undo_trash(self) -> None:
        """Restore the most recently trashed entry immediately with zero re-auth."""
        entry_id = self._view._last_trashed_entry_id
        if self._view._session is None or self._view._session.is_locked or not entry_id:
            self._view._dismiss_undo_banner()
            return
        try:
            self._view._entries.restore_entry(self._view._session, entry_id)
        except StorageError:
            self._view._dismiss_undo_banner()
            self._view.refresh_entries()
            return
        self._view._dismiss_undo_banner()
        self._view.refresh_entries(select_entry_id=entry_id)

    def selected_entry(self) -> VaultEntry | None:
        if self._view._session is None or self._view._selected_entry_id is None:
            return None
        return self._view._session.get_entry(self._view._selected_entry_id)

    def new(self) -> None:
        if self._view._session is not None:
            self._view.open_entry_editor_requested.emit(None)

    def edit(self) -> None:
        entry = self.selected_entry()
        if entry is not None:
            self._view.open_entry_editor_requested.emit(entry)

    def copy_password(self) -> None:
        entry = self.selected_entry()
        if entry is None or not entry.password:
            return
        self._view.copy_secret_requested.emit(entry.password)

    def copy_username(self) -> None:
        entry = self.selected_entry()
        if entry is not None and entry.username:
            self._view.copy_secret_requested.emit(entry.username)

    def copy_notes(self) -> None:
        entry = self.selected_entry()
        if entry is None or not entry.notes:
            return
        self._view.copy_secret_requested.emit(entry.notes)

    def soft_delete(self) -> None:
        entry = self.selected_entry()
        if self._view._session is None or self._view._session.is_locked or entry is None:
            return
        if not self.verify_protected_action("sensitive_auth.prompt_move_trash"):
            return
        if self._view._session is None or self._view._session.is_locked:
            return
        entry_id = entry.entry_id
        entry_title = entry.title
        self._view._entries.soft_delete_entry(self._view._session, entry_id)
        self._view._show_undo_banner(entry_id, entry_title)
        self._view.refresh_entries()

    def restore(self) -> None:
        entry = self.selected_entry()
        if self._view._session is None or self._view._session.is_locked or entry is None:
            return
        self._view._entries.restore_entry(self._view._session, entry.entry_id)
        if self._view._last_trashed_entry_id == entry.entry_id:
            self._view._dismiss_undo_banner()
        self._view.refresh_entries()

    def delete_perm(self) -> None:
        entry = self.selected_entry()
        if self._view._session is None or self._view._session.is_locked or entry is None:
            return
        ans = QMessageBox.question(
            self._view,
            self._view._translator.t("vault.delete_perm_btn"),
            self._view._translator.t("vault.confirm_delete_perm"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        if not self.verify_protected_action("sensitive_auth.prompt_delete_perm"):
            return
        if self._view._session is None or self._view._session.is_locked:
            return
        entry_id = entry.entry_id
        self._view._entries.delete_entry_permanently(self._view._session, entry_id)
        if self._view._last_trashed_entry_id == entry_id:
            self._view._dismiss_undo_banner()
        self._view.refresh_entries()

    def empty_trash(self) -> None:
        if self._view._session is None or self._view._session.is_locked:
            return
        if not any(entry.deleted_at is not None for entry in self._view._session.list_entries()):
            return
        ans = QMessageBox.question(
            self._view,
            self._view._translator.t("vault.empty_trash_btn"),
            self._view._translator.t("vault.confirm_empty_trash"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        if not self.verify_protected_action("sensitive_auth.prompt_empty_trash"):
            return
        if self._view._session is None or self._view._session.is_locked:
            return
        self._view._entries.empty_trash(self._view._session)
        self._view._dismiss_undo_banner()
        self._view.refresh_entries()
