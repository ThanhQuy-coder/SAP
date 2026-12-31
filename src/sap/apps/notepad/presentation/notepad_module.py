"""AppModulePort adapter hosting SAP Notepad inside MainShellWindow."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QMessageBox, QVBoxLayout, QWidget

from sap.apps.notepad.application import (
    DocumentService,
    SearchService,
    SessionService,
    WorkspaceService,
)
from sap.apps.notepad.core import DocumentStorageError
from sap.apps.notepad.infrastructure import JsonSessionStoreAdapter, LocalFileStorageAdapter
from sap.apps.notepad.presentation.notepad_view import NotepadWorkspaceView
from sap.platform.app_module import CommandAction, ModuleBadge
from sap.platform.settings_service import AppSettings, SettingsService, default_notepad_dir
from sap.presentation.i18n import Translator


class NotepadModule(QWidget):
    """Isolated AppModulePort implementation for SAP Notepad."""

    badge_changed = Signal()

    def __init__(
        self,
        *,
        translator: Translator,
        settings_service: SettingsService,
        settings: AppSettings,
        session_dir: Path | None = None,
        autosave_dir: Path | None = None,
        workspace_service: WorkspaceService | None = None,
        open_explorer_cb: Callable[[Path, bool], bool] | None = None,
        open_external_cb: Callable[[Path], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._settings_svc = settings_service
        self._settings = settings
        self._autosave_dir = autosave_dir or (default_notepad_dir() / "autosave")

        storage = LocalFileStorageAdapter()
        store = JsonSessionStoreAdapter(
            session_dir if session_dir is not None else (default_notepad_dir() / "sessions")
        )
        self.document_service = DocumentService(storage)
        self.session_service = SessionService(store)
        self.search_service = SearchService()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.workspace_view = NotepadWorkspaceView(
            translator=translator,
            settings_service=settings_service,
            settings=settings,
            document_service=self.document_service,
            session_service=self.session_service,
            search_service=self.search_service,
            workspace_service=workspace_service,
            open_explorer_cb=open_explorer_cb,
            open_external_cb=open_external_cb,
            parent=self,
        )
        layout.addWidget(self.workspace_view)

        self._saved_on_close = False
        self.workspace_view.dirty_count_changed.connect(self._on_dirty_count_changed)

    @property
    def module_id(self) -> str:
        """Unique stable identifier for SAP Notepad."""
        return "notepad"

    @property
    def title_key(self) -> str:
        """i18n translation key for Notepad module."""
        return "platform.module_notepad"

    @property
    def icon_name(self) -> str:
        """SVG icon stem representing Notepad."""
        return "file_text"

    def widget(self) -> QWidget:
        """Return root QWidget for the shell stack."""
        return self

    def open_files(self, paths: Sequence[Path]) -> None:
        """Open external file paths (CLI / IPC / Drag-Drop) in Notepad tabs."""
        self.workspace_view.open_files(paths)

    def open_md_paths(self) -> list[Path]:
        """Return disk paths of currently open Markdown tabs."""
        return self.workspace_view.open_md_paths()

    def on_activate(self) -> None:
        """Focus active editor when switching to Notepad."""
        editor = self.workspace_view.current_editor()
        if editor is not None:
            editor.setFocus()

    def on_deactivate(self) -> None:
        """Flush session draft snapshot cleanly when leaving Notepad tab."""
        self.workspace_view.flush_session()

    def on_theme_changed(self, theme_name: str) -> None:
        """Apply Dark/Light theme across Notepad editors and toolbar."""
        self.workspace_view.set_theme(theme_name)

    def on_language_changed(self, language: str) -> None:
        """Update localized Notepad labels and Activity Rail badge."""
        self._settings.language = language
        self.badge_changed.emit()

    def on_settings_updated(self, settings: AppSettings) -> None:
        """Apply updated AppSettings to all Notepad editors."""
        self._settings = settings
        self.workspace_view.apply_settings(settings)

    def command_actions(self) -> list[CommandAction]:
        """Expose Notepad actions to the global Command Palette."""
        t = self._translator.t
        cat = t("platform.cmd_category_notepad")
        return [
            CommandAction(
                action_id="notepad.new",
                title=t("notepad.cmd_new"),
                shortcut="Ctrl+N",
                callback=lambda: self.workspace_view.new_tab(),
                category=cat,
            ),
            CommandAction(
                action_id="notepad.open",
                title=t("notepad.cmd_open"),
                shortcut="Ctrl+O",
                callback=self.workspace_view.open_file_dialog,
                category=cat,
            ),
            CommandAction(
                action_id="notepad.save",
                title=t("notepad.cmd_save"),
                shortcut="Ctrl+S",
                callback=lambda: self.workspace_view.save_current_tab(),
                category=cat,
            ),
            CommandAction(
                action_id="notepad.find",
                title=t("notepad.cmd_find"),
                shortcut="Ctrl+F",
                callback=lambda: self.workspace_view.open_find(show_replace=False),
                category=cat,
            ),
            CommandAction(
                action_id="notepad.reopen_tab",
                title=t("notepad.cmd_reopen_tab"),
                shortcut="Ctrl+Shift+T",
                callback=lambda: self.workspace_view.reopen_closed_tab(),
                category=cat,
            ),
            CommandAction(
                action_id="notepad.toggle_view",
                title=t("notepad.cmd_toggle_view"),
                shortcut="Ctrl+\\",
                callback=lambda: self.workspace_view.cycle_active_view_mode(),
                category=cat,
            ),
            CommandAction(
                action_id="notepad.toggle_sidebar",
                title=t("notepad.cmd_toggle_sidebar"),
                shortcut="Ctrl+Shift+E",
                callback=self.workspace_view.toggle_sidebar,
                category=cat,
            ),
            CommandAction(
                action_id="notepad.open_folder",
                title=t("notepad.cmd_open_folder"),
                shortcut="Ctrl+Shift+O",
                callback=self.workspace_view.open_workspace_folder_dialog,
                category=cat,
            ),
            CommandAction(
                action_id="notepad.find_in_files",
                title=t("notepad.cmd_find_in_files"),
                shortcut="Ctrl+Shift+F",
                callback=self.workspace_view.open_find_in_files,
                category=cat,
            ),
            CommandAction(
                action_id="notepad.export_html",
                title=t("notepad.cmd_export_html"),
                callback=lambda: self.workspace_view.export_current_html_dialog(),
                category=cat,
            ),
            CommandAction(
                action_id="notepad.export_pdf",
                title=t("notepad.cmd_export_pdf"),
                callback=lambda: self.workspace_view.export_current_pdf_dialog(),
                category=cat,
            ),
            CommandAction(
                action_id="notepad.reveal_explorer",
                title=t("notepad.cmd_reveal_explorer"),
                callback=lambda: self.workspace_view.reveal_current_in_explorer(),
                category=cat,
            ),
            CommandAction(
                action_id="notepad.toggle_auto_save",
                title=t("notepad.cmd_toggle_auto_save"),
                callback=self.workspace_view.toggle_auto_save,
                category=cat,
            ),
            CommandAction(
                action_id="notepad.zoom_in",
                title=t("notepad.cmd_zoom_in"),
                shortcut="Ctrl+=",
                callback=lambda: self.workspace_view.set_zoom_percent(
                    self.workspace_view.zoom_percent + 10
                ),
                category=cat,
            ),
            CommandAction(
                action_id="notepad.zoom_out",
                title=t("notepad.cmd_zoom_out"),
                shortcut="Ctrl+-",
                callback=lambda: self.workspace_view.set_zoom_percent(
                    self.workspace_view.zoom_percent - 10
                ),
                category=cat,
            ),
            CommandAction(
                action_id="notepad.zoom_reset",
                title=t("notepad.cmd_zoom_reset"),
                shortcut="Ctrl+0",
                callback=lambda: self.workspace_view.set_zoom_percent(100),
                category=cat,
            ),
            CommandAction(
                action_id="notepad.format_document",
                title=t("notepad.cmd_format_md"),
                shortcut="Shift+Alt+F",
                callback=lambda: self.workspace_view.format_current_document(),
                category=cat,
            ),
        ]

    def badge_state(self) -> ModuleBadge | None:
        """Display unsaved edit count on Activity Rail when drafts are dirty."""
        dirty = self.workspace_view.dirty_count()
        if dirty <= 0:
            return None
        return ModuleBadge(
            text=self._translator.t("notepad.dirty_badge", count=dirty),
            tone="dirty",
            tooltip=self._translator.t("platform.module_notepad"),
        )

    def _on_dirty_count_changed(self, _count: int) -> None:
        self._saved_on_close = False
        self.badge_changed.emit()

    def can_close(self) -> bool:
        """Auto-save all unsaved disk files and persist drafts cleanly without prompting."""
        self._saved_on_close = False
        try:
            self.workspace_view.save_all_before_close(autosave_dir=self._autosave_dir)
        except (DocumentStorageError, OSError) as exc:
            message = self._translator.t("notepad.close_failed")
            if isinstance(exc, DocumentStorageError):
                message += "\n" + str(exc)
            QMessageBox.warning(self, self._translator.t("errors.title"), message)
            return False
        self._saved_on_close = True
        return True

    def shutdown(self) -> None:
        """Persist final unsaved edits/session snapshot and stop timers on exit."""
        if not self._saved_on_close:
            self.workspace_view.save_all_before_close(autosave_dir=self._autosave_dir)
        self._saved_on_close = False
        self.workspace_view.shutdown_timers()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Ensure background timers and floating toast stop cleanly when widget closes."""
        self.workspace_view.shutdown_timers()
        super().closeEvent(event)
