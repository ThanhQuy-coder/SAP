"""Multi-tab workspace view for SAP Notepad with Smart Markdown, Sidebar, and Export."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from sap.application import AppSettings, NotepadSettings, SettingsService
from sap.apps.notepad.application import (
    DocumentService,
    SearchService,
    SessionService,
    WorkspaceService,
)
from sap.apps.notepad.core import (
    BinaryFileError,
    DocumentStorageError,
    EncodingKind,
    FindMatch,
    FindQuery,
    InvalidSearchRegexError,
    LineEnding,
    NotepadDocument,
    ViewMode,
    compute_document_stats,
    extract_markdown_headings,
)
from sap.apps.notepad.infrastructure import (
    MarkdownItRenderer,
    export_markdown_html,
    export_markdown_pdf,
)
from sap.apps.notepad.presentation.editor_widget import PlainCodeEditor
from sap.apps.notepad.presentation.find_replace_bar import FindReplaceBar
from sap.apps.notepad.presentation.markdown_tab_pane import MarkdownTabPane
from sap.apps.notepad.presentation.status_bar import NotepadStatusBar
from sap.apps.notepad.presentation.workspace_sidebar import WorkspaceSidebar
from sap.presentation.components import FlowLayout
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


class NotepadWorkspaceView(QWidget):
    """Multi-tab plaintext & Markdown editing workspace completely isolated from Vault."""

    dirty_count_changed = Signal(int)

    def __init__(
        self,
        translator: Translator,
        settings_service: SettingsService,
        settings: AppSettings,
        document_service: DocumentService,
        session_service: SessionService,
        search_service: SearchService,
        workspace_service: WorkspaceService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._settings_svc = settings_service
        self._settings = settings
        self._doc_svc = document_service
        self._session_svc = session_service
        self._search_svc = search_service
        self._ws_svc = workspace_service or WorkspaceService()
        self._md_renderer = MarkdownItRenderer()
        self._panes: dict[str, MarkdownTabPane] = {}
        self._editors: dict[str, PlainCodeEditor] = {}
        self._matches: list[FindMatch] = []
        self._match_idx: int = -1
        self._last_dirty_count: int = -1
        self._externally_changed_ids: set[str] = set()
        self._watcher = QFileSystemWatcher(self)

        self.setAcceptDrops(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        # Row 1: Primary File, Sidebar, Export & Search Toolbar
        toolbar_host = QWidget(self)
        toolbar_host.setObjectName("TransparentRow")
        toolbar_flow = FlowLayout(toolbar_host, margin=0, h_spacing=6, v_spacing=6)

        self.sidebar_toggle_btn = QPushButton(toolbar_host)
        self.sidebar_toggle_btn.setCheckable(True)
        self.new_btn = QPushButton(toolbar_host)
        self.new_btn.setObjectName("PrimaryButton")
        self.open_btn = QPushButton(toolbar_host)
        self.save_btn = QPushButton(toolbar_host)
        self.save_as_btn = QPushButton(toolbar_host)
        self.recent_btn = QPushButton(toolbar_host)
        self.recent_menu = QMenu(self.recent_btn)
        self.recent_btn.setMenu(self.recent_menu)
        self.export_btn = QPushButton(toolbar_host)
        self.export_menu = QMenu(self.export_btn)
        self.export_html_act = self.export_menu.addAction("")
        self.export_pdf_act = self.export_menu.addAction("")
        self.export_btn.setMenu(self.export_menu)
        self.find_btn = QPushButton(toolbar_host)

        for btn in (
            self.sidebar_toggle_btn,
            self.new_btn,
            self.open_btn,
            self.save_btn,
            self.save_as_btn,
            self.recent_btn,
            self.export_btn,
            self.find_btn,
        ):
            btn.setIconSize(QSize(16, 16))
            btn.setMinimumHeight(32)
            toolbar_flow.addWidget(btn)

        root.addWidget(toolbar_host)

        # Row 2: Compact Smart Markdown Format + View Mode Toolbar
        self.md_toolbar_host = QWidget(self)
        self.md_toolbar_host.setObjectName("TransparentRow")
        md_flow = FlowLayout(self.md_toolbar_host, margin=0, h_spacing=4, v_spacing=4)

        self.md_h1_btn = QPushButton("H1", self.md_toolbar_host)
        self.md_h2_btn = QPushButton("H2", self.md_toolbar_host)
        self.md_h3_btn = QPushButton("H3", self.md_toolbar_host)
        self.md_bold_btn = QPushButton("B", self.md_toolbar_host)
        self.md_italic_btn = QPushButton("I", self.md_toolbar_host)
        self.md_strike_btn = QPushButton("S", self.md_toolbar_host)
        self.md_code_btn = QPushButton("`code`", self.md_toolbar_host)
        self.md_code_block_btn = QPushButton("```", self.md_toolbar_host)
        self.md_quote_btn = QPushButton(">", self.md_toolbar_host)
        self.md_bullet_btn = QPushButton("• List", self.md_toolbar_host)
        self.md_num_btn = QPushButton("1. List", self.md_toolbar_host)
        self.md_task_btn = QPushButton("☑ Task", self.md_toolbar_host)
        self.md_link_btn = QPushButton("Link", self.md_toolbar_host)
        self.md_table_btn = QPushButton("Table", self.md_toolbar_host)

        for btn in (
            self.md_h1_btn,
            self.md_h2_btn,
            self.md_h3_btn,
            self.md_bold_btn,
            self.md_italic_btn,
            self.md_strike_btn,
            self.md_code_btn,
            self.md_code_block_btn,
            self.md_quote_btn,
            self.md_bullet_btn,
            self.md_num_btn,
            self.md_task_btn,
            self.md_link_btn,
            self.md_table_btn,
        ):
            btn.setObjectName("ToggleChipButton")
            md_flow.addWidget(btn)

        self.view_mode_group = QButtonGroup(self.md_toolbar_host)
        self.view_mode_group.setExclusive(True)
        self.view_edit_btn = QPushButton(self.md_toolbar_host)
        self.view_split_btn = QPushButton(self.md_toolbar_host)
        self.view_preview_btn = QPushButton(self.md_toolbar_host)
        for btn in (self.view_edit_btn, self.view_split_btn, self.view_preview_btn):
            btn.setObjectName("ToggleChipButton")
            btn.setCheckable(True)
            self.view_mode_group.addButton(btn)
            md_flow.addWidget(btn)

        root.addWidget(self.md_toolbar_host)

        # Workspace Splitter: Collapsible Sidebar | Main Editor Stack
        self.workspace_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.workspace_splitter.setChildrenCollapsible(False)

        self.sidebar = WorkspaceSidebar(
            translator,
            self._ws_svc,
            theme_name=settings.theme,
            parent=self.workspace_splitter,
        )
        self.sidebar.hide()

        editor_container = QWidget(self.workspace_splitter)
        editor_col = QVBoxLayout(editor_container)
        editor_col.setContentsMargins(0, 0, 0, 0)
        editor_col.setSpacing(6)

        # External file change non-blocking banner
        self.external_banner = QFrame(editor_container)
        self.external_banner.setObjectName("InfoBanner")
        ext_row = QHBoxLayout(self.external_banner)
        ext_row.setContentsMargins(8, 4, 8, 4)
        ext_row.setSpacing(8)
        self.external_lbl = QLabel(self.external_banner)
        self.external_lbl.setWordWrap(True)
        self.reload_disk_btn = QPushButton(self.external_banner)
        self.reload_disk_btn.setObjectName("PrimaryButton")
        self.keep_mine_btn = QPushButton(self.external_banner)
        ext_row.addWidget(self.external_lbl, stretch=1)
        ext_row.addWidget(self.reload_disk_btn)
        ext_row.addWidget(self.keep_mine_btn)
        self.external_banner.hide()
        editor_col.addWidget(self.external_banner)

        self.find_bar = FindReplaceBar(
            translator,
            theme_name=settings.theme,
            parent=editor_container,
        )
        editor_col.addWidget(self.find_bar)

        self.tabs = QTabWidget(editor_container)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        editor_col.addWidget(self.tabs, stretch=1)

        self.workspace_splitter.addWidget(self.sidebar)
        self.workspace_splitter.addWidget(editor_container)
        self.workspace_splitter.setStretchFactor(0, 0)
        self.workspace_splitter.setStretchFactor(1, 1)
        root.addWidget(self.workspace_splitter, stretch=1)

        self.status_bar = NotepadStatusBar(translator, parent=self)
        root.addWidget(self.status_bar)

        # Timers
        self._session_timer = QTimer(self)
        self._session_timer.setSingleShot(True)
        self._session_timer.setInterval(1500)
        self._session_timer.timeout.connect(self.flush_session)

        self._outline_timer = QTimer(self)
        self._outline_timer.setSingleShot(True)
        self._outline_timer.setInterval(200)
        self._outline_timer.timeout.connect(self._refresh_outline)

        # Wire UI events
        self.sidebar_toggle_btn.toggled.connect(self.set_sidebar_visible)
        self.new_btn.clicked.connect(self.new_tab)
        self.open_btn.clicked.connect(self.open_file_dialog)
        self.save_btn.clicked.connect(self.save_current_tab)
        self.save_as_btn.clicked.connect(self.save_current_tab_as)
        self.export_html_act.triggered.connect(self.export_current_html_dialog)
        self.export_pdf_act.triggered.connect(self.export_current_pdf_dialog)
        self.find_btn.clicked.connect(lambda: self.open_find(show_replace=False))
        self.tabs.currentChanged.connect(self._on_active_tab_changed)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.tabBar().tabMoved.connect(self._on_tab_moved)
        self.tabs.tabBarDoubleClicked.connect(self._on_tab_bar_double_clicked)

        self.sidebar.file_open_requested.connect(self._on_sidebar_open_file)
        self.sidebar.heading_jump_requested.connect(self._on_outline_jump)
        self.sidebar.search_match_selected.connect(self._on_workspace_match_selected)
        self.sidebar.folder_opened.connect(self._on_folder_opened)

        self.reload_disk_btn.clicked.connect(self.reload_active_from_disk)
        self.keep_mine_btn.clicked.connect(self.keep_active_buffer)
        self._watcher.fileChanged.connect(self._on_watched_file_changed)

        # Markdown formatting toolbar wiring
        self.md_h1_btn.clicked.connect(lambda: self._with_editor(lambda e: e.toggle_heading(1)))
        self.md_h2_btn.clicked.connect(lambda: self._with_editor(lambda e: e.toggle_heading(2)))
        self.md_h3_btn.clicked.connect(lambda: self._with_editor(lambda e: e.toggle_heading(3)))
        self.md_bold_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.wrap_selection("**", placeholder="bold"))
        )
        self.md_italic_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.wrap_selection("*", placeholder="italic"))
        )
        self.md_strike_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.wrap_selection("~~", placeholder="text"))
        )
        self.md_code_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.wrap_selection("`", placeholder="code"))
        )
        self.md_code_block_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.insert_code_block())
        )
        self.md_quote_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.toggle_line_prefix("> "))
        )
        self.md_bullet_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.toggle_line_prefix("- "))
        )
        self.md_num_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.toggle_line_prefix("1. "))
        )
        self.md_task_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.toggle_task_at_cursor())
        )
        self.md_link_btn.clicked.connect(lambda: self._with_editor(lambda e: e.insert_link()))
        self.md_table_btn.clicked.connect(lambda: self._with_editor(lambda e: e.insert_table()))
        self.view_edit_btn.clicked.connect(lambda: self.set_active_view_mode(ViewMode.EDIT))
        self.view_split_btn.clicked.connect(lambda: self.set_active_view_mode(ViewMode.SPLIT))
        self.view_preview_btn.clicked.connect(lambda: self.set_active_view_mode(ViewMode.PREVIEW))

        self.find_bar.query_changed.connect(self._on_find_query_changed)
        self.find_bar.find_next_requested.connect(self.find_next)
        self.find_bar.find_prev_requested.connect(self.find_prev)
        self.find_bar.replace_one_requested.connect(self.replace_one)
        self.find_bar.replace_all_requested.connect(self.replace_all)
        self.find_bar.closed.connect(self._on_find_bar_closed)

        self.status_bar.encoding_selected.connect(self._on_encoding_selected)
        self.status_bar.line_ending_toggled.connect(self._on_eol_toggled)

        # Scoped module shortcuts (never steal Vault shortcuts!)
        self._shortcuts = [
            self._bind_shortcut("Ctrl+N", self.new_tab),
            self._bind_shortcut("Ctrl+T", self.new_tab),
            self._bind_shortcut("Ctrl+O", self.open_file_dialog),
            self._bind_shortcut("Ctrl+S", self.save_current_tab),
            self._bind_shortcut("Ctrl+Shift+S", self.save_current_tab_as),
            self._bind_shortcut("Ctrl+W", self.close_current_tab),
            self._bind_shortcut("Ctrl+Shift+T", self.reopen_closed_tab),
            self._bind_shortcut("Ctrl+F", lambda: self.open_find(show_replace=False)),
            self._bind_shortcut("Ctrl+H", lambda: self.open_find(show_replace=True)),
            self._bind_shortcut("Ctrl+\\", self.cycle_active_view_mode),
            self._bind_shortcut("Ctrl+Shift+E", self.toggle_sidebar),
            self._bind_shortcut("Ctrl+Shift+O", self.open_workspace_folder_dialog),
            self._bind_shortcut("Ctrl+Shift+F", self.open_find_in_files),
            self._bind_shortcut(
                "Ctrl+B",
                lambda: self._with_editor(lambda e: e.wrap_selection("**", placeholder="bold")),
            ),
            self._bind_shortcut(
                "Ctrl+I",
                lambda: self._with_editor(lambda e: e.wrap_selection("*", placeholder="italic")),
            ),
            self._bind_shortcut(
                "Ctrl+`",
                lambda: self._with_editor(lambda e: e.wrap_selection("`", placeholder="code")),
            ),
            self._bind_shortcut("Ctrl+K", lambda: self._with_editor(lambda e: e.insert_link())),
            self._bind_shortcut(
                "Ctrl+Return",
                lambda: self._with_editor(lambda e: e.toggle_task_at_cursor()),
            ),
            self._bind_shortcut("Alt+Up", lambda: self._with_editor(lambda e: e.move_lines(-1))),
            self._bind_shortcut("Alt+Down", lambda: self._with_editor(lambda e: e.move_lines(1))),
            self._bind_shortcut(
                "Ctrl+Shift+D",
                lambda: self._with_editor(lambda e: e.duplicate_line()),
            ),
            self._bind_shortcut("Ctrl+=", lambda: self._adjust_zoom(1)),
            self._bind_shortcut("Ctrl+-", lambda: self._adjust_zoom(-1)),
            self._bind_shortcut("Ctrl+0", self._reset_zoom),
        ]

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        self._apply_icons()
        self._rebuild_recent_menu()
        self.restore_or_initialize()

    def restore_or_initialize(self) -> None:
        """Restore persisted tabs/drafts or open a clean untitled document."""
        if self._settings.notepad.recent_folders:
            first_dir = Path(self._settings.notepad.recent_folders[0])
            if first_dir.is_dir():
                self.sidebar.set_root_folder(first_dir)
        if self._settings.notepad.restore_session:
            snapshot = self._session_svc.load()
            if snapshot is not None and snapshot.tabs:
                docs, active_id = self._doc_svc.restore_snapshot(snapshot)
                for doc in docs:
                    self._attach_editor_tab(doc)
                if active_id is not None:
                    self._focus_doc(active_id)
                if self.tabs.count() > 0:
                    self._sync_markdown_toolbar()
                    self._refresh_outline()
                    self._refresh_status_bar()
                    self._emit_dirty_count()
                    return
        self.new_tab()

    def current_document(self) -> NotepadDocument | None:
        """Return currently active NotepadDocument, if any."""
        pane = self.current_pane()
        if pane is None:
            return None
        doc_id = str(pane.property("doc_id") or "")
        return self._doc_svc.get_document(doc_id)

    def current_pane(self) -> MarkdownTabPane | None:
        """Return currently active MarkdownTabPane widget, if any."""
        widget = self.tabs.currentWidget()
        return widget if isinstance(widget, MarkdownTabPane) else None

    def current_editor(self) -> PlainCodeEditor | None:
        """Return currently active PlainCodeEditor widget, if any."""
        pane = self.current_pane()
        return pane.editor if pane is not None else None

    def dirty_count(self) -> int:
        """Return total number of tabs with unsaved changes."""
        return sum(1 for doc in self._doc_svc.list_documents() if doc.dirty)

    def set_sidebar_visible(self, visible: bool) -> None:
        """Show or hide the Workspace sidebar cleanly."""
        self.sidebar.setVisible(visible)
        self.sidebar_toggle_btn.blockSignals(True)
        self.sidebar_toggle_btn.setChecked(visible)
        self.sidebar_toggle_btn.blockSignals(False)

    def toggle_sidebar(self) -> None:
        """Toggle visibility of the Workspace sidebar."""
        self.set_sidebar_visible(not self.sidebar.isVisible())

    def open_workspace_folder_dialog(self) -> None:
        """Show sidebar, prompt for a folder, and populate the file tree."""
        self.set_sidebar_visible(True)
        self.sidebar.tabs.setCurrentWidget(self.sidebar.files_tab)
        self.sidebar.prompt_open_folder()

    def open_find_in_files(self) -> None:
        """Open sidebar on the Find in Files tab and focus query box."""
        self.set_sidebar_visible(True)
        self.sidebar.focus_find_in_files()

    def set_active_view_mode(self, mode: ViewMode) -> None:
        """Set Edit/Split/Preview layout on the active tab."""
        pane = self.current_pane()
        if pane is None:
            return
        pane.set_view_mode(mode)
        self._sync_markdown_toolbar()

    def cycle_active_view_mode(self) -> ViewMode | None:
        """Cycle Edit -> Split -> Preview on the active tab."""
        pane = self.current_pane()
        if pane is None:
            return None
        mode = pane.cycle_view_mode()
        self._sync_markdown_toolbar()
        return mode

    def new_tab(self) -> NotepadDocument:
        """Create and focus a new untitled Markdown tab."""
        doc = self._doc_svc.create_untitled(
            title_prefix=self._translator.t("notepad.untitled"),
            is_markdown=True,
        )
        pane = self._attach_editor_tab(doc)
        self.tabs.setCurrentWidget(pane)
        pane.editor.setFocus()
        self._schedule_session_save()
        self._sync_markdown_toolbar()
        self._refresh_outline()
        self._refresh_status_bar()
        self._emit_dirty_count()
        return doc

    def open_file_dialog(self) -> None:
        """Prompt user for a `.txt` or `.md` file and open it in a tab."""
        t = self._translator.t
        start_dir = ""
        if self._settings.notepad.recent_files:
            start_dir = str(Path(self._settings.notepad.recent_files[0]).parent)
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            t("notepad.open_dialog_title"),
            start_dir,
            t("notepad.open_filter"),
        )
        if paths:
            self.open_files([Path(p) for p in paths])

    def open_files(self, paths: Sequence[Path]) -> list[NotepadDocument]:
        """Open one or more local files cleanly, deduplicating already-open tabs."""
        opened: list[NotepadDocument] = []
        for path in paths:
            pristine_doc_id = (
                self._doc_svc.list_documents()[0].doc_id
                if self._can_replace_sole_pristine_untitled()
                else None
            )
            try:
                doc, is_new = self._doc_svc.open_file(path)
            except BinaryFileError:
                QMessageBox.warning(
                    self,
                    self._translator.t("errors.title"),
                    self._translator.t("notepad.binary_file_error"),
                )
                continue
            except DocumentStorageError:
                QMessageBox.critical(
                    self,
                    self._translator.t("errors.title"),
                    self._translator.t("notepad.storage_error"),
                )
                continue

            if is_new:
                if pristine_doc_id is not None:
                    self._remove_tab_by_id(pristine_doc_id, record_for_reopen=False)
                pane = self._attach_editor_tab(doc)
                self.tabs.setCurrentWidget(pane)
            else:
                self._focus_doc(doc.doc_id)

            if doc.file_path is not None:
                self._settings.notepad.add_recent_file(doc.file_path)
                self._settings_svc.save(self._settings)
                self._rebuild_recent_menu()
            opened.append(doc)

        if opened:
            self._schedule_session_save()
            self._sync_markdown_toolbar()
            self._refresh_outline()
            self._refresh_status_bar()
            self._emit_dirty_count()
        return opened

    def save_current_tab(self) -> bool:
        """Atomically save active tab, prompting Save As if untitled."""
        doc = self.current_document()
        if doc is None:
            return False
        if doc.file_path is None:
            return self.save_current_tab_as()
        self._unwatch_path(doc.file_path)
        try:
            self._doc_svc.save_document(doc.doc_id)
        except DocumentStorageError:
            self._watch_path(doc.file_path)
            QMessageBox.critical(
                self,
                self._translator.t("errors.title"),
                self._translator.t("notepad.storage_error"),
            )
            return False
        self._watch_path(doc.file_path)
        self._externally_changed_ids.discard(doc.doc_id)
        self._refresh_external_banner()
        self._update_tab_title(doc)
        self._refresh_status_bar()
        self._schedule_session_save()
        self._emit_dirty_count()
        return True

    def save_current_tab_as(self) -> bool:
        """Prompt target path and atomically write active tab to disk."""
        doc = self.current_document()
        if doc is None:
            return False
        t = self._translator.t
        default_name = str(doc.file_path) if doc.file_path is not None else doc.title
        selected, _ = QFileDialog.getSaveFileName(
            self,
            t("notepad.save_dialog_title"),
            default_name,
            t("notepad.save_filter"),
        )
        if not selected:
            return False
        old_path = doc.file_path
        target = Path(selected)
        if old_path is not None:
            self._unwatch_path(old_path)
        try:
            self._doc_svc.save_document(doc.doc_id, target_path=target)
        except DocumentStorageError:
            if old_path is not None:
                self._watch_path(old_path)
            QMessageBox.critical(
                self,
                t("errors.title"),
                t("notepad.storage_error"),
            )
            return False

        self._watch_path(target)
        self._externally_changed_ids.discard(doc.doc_id)
        self._refresh_external_banner()
        pane = self._panes.get(doc.doc_id)
        if pane is not None:
            pane.editor.set_markdown_mode(doc.is_markdown)
            pane.set_base_dir(target.parent)
            if not doc.is_markdown:
                pane.set_view_mode(ViewMode.EDIT)

        self._settings.notepad.add_recent_file(target)
        self._settings_svc.save(self._settings)
        self._rebuild_recent_menu()
        self._update_tab_title(doc)
        self._sync_markdown_toolbar()
        self._refresh_outline()
        self._refresh_status_bar()
        self._schedule_session_save()
        self._emit_dirty_count()
        return True

    def export_current_html_dialog(self) -> Path | None:
        """Export active document to self-contained themed HTML file."""
        doc = self.current_document()
        if doc is None:
            return None
        default_stem = doc.file_path.stem if doc.file_path else Path(doc.title).stem
        default_dir = str(doc.file_path.parent) if doc.file_path else ""
        selected, _ = QFileDialog.getSaveFileName(
            self,
            self._translator.t("notepad.export_html"),
            str(Path(default_dir) / f"{default_stem}.html")
            if default_dir
            else f"{default_stem}.html",
            "HTML (*.html)",
        )
        if not selected:
            return None
        return self.export_current_to_html(Path(selected))

    def export_current_to_html(self, dest: Path) -> Path | None:
        """Programmatically export active document as HTML."""
        doc = self.current_document()
        if doc is None:
            return None
        out = export_markdown_html(
            dest,
            doc.content,
            theme_name=self._settings.theme,
            renderer=self._md_renderer,
        )
        return out

    def export_current_pdf_dialog(self) -> Path | None:
        """Export active document to PDF via QPdfWriter."""
        doc = self.current_document()
        if doc is None:
            return None
        default_stem = doc.file_path.stem if doc.file_path else Path(doc.title).stem
        default_dir = str(doc.file_path.parent) if doc.file_path else ""
        selected, _ = QFileDialog.getSaveFileName(
            self,
            self._translator.t("notepad.export_pdf"),
            str(Path(default_dir) / f"{default_stem}.pdf")
            if default_dir
            else f"{default_stem}.pdf",
            "PDF (*.pdf)",
        )
        if not selected:
            return None
        return self.export_current_to_pdf(Path(selected))

    def export_current_to_pdf(self, dest: Path) -> Path | None:
        """Programmatically export active document as PDF using QPdfWriter."""
        doc = self.current_document()
        if doc is None:
            return None
        # Print PDF using light palette for crisp paper readability
        return export_markdown_pdf(
            dest,
            doc.content,
            theme_name="light",
            renderer=self._md_renderer,
        )

    def check_external_changes(self) -> list[str]:
        """Scan all open disk-backed tabs for external modifications and update banner."""
        changed: list[str] = []
        for doc in self._doc_svc.list_documents():
            if self._doc_svc.has_external_change(doc.doc_id):
                self._externally_changed_ids.add(doc.doc_id)
                changed.append(doc.doc_id)
        self._refresh_external_banner()
        return changed

    def reload_active_from_disk(self) -> None:
        """Reload externally modified file from disk into the active editor."""
        doc = self.current_document()
        pane = self.current_pane()
        if doc is None or pane is None or doc.file_path is None:
            return
        self._doc_svc.reload_from_disk(doc.doc_id)
        pane.editor.blockSignals(True)
        pane.editor.setPlainText(doc.content)
        pane.editor.blockSignals(False)
        pane.refresh_preview_now()
        self._externally_changed_ids.discard(doc.doc_id)
        self._refresh_external_banner()
        self._update_tab_title(doc)
        self._refresh_outline()
        self._refresh_status_bar()
        self._emit_dirty_count()

    def keep_active_buffer(self) -> None:
        """Dismiss external modification banner while keeping the user's buffer."""
        doc = self.current_document()
        if doc is None:
            return
        self._doc_svc.acknowledge_external_change(doc.doc_id)
        self._externally_changed_ids.discard(doc.doc_id)
        self._refresh_external_banner()

    def close_current_tab(self) -> bool:
        """Close currently focused tab."""
        idx = self.tabs.currentIndex()
        if idx < 0:
            return True
        return self.close_tab(idx)

    def close_tab(self, index: int, *, force: bool = False) -> bool:
        """Close tab at ``index``, prompting on unsaved modifications unless forced."""
        widget = self.tabs.widget(index)
        if not isinstance(widget, MarkdownTabPane):
            return True
        doc_id = str(widget.property("doc_id") or "")
        doc = self._doc_svc.get_document(doc_id)
        if doc is None:
            self.tabs.removeTab(index)
            return True

        if doc.dirty and not force:
            t = self._translator.t
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowTitle(t("notepad.unsaved_title"))
            box.setText(t("notepad.unsaved_prompt", name=doc.title))
            save_btn = box.addButton(t("app.save"), QMessageBox.ButtonRole.AcceptRole)
            discard_btn = box.addButton(
                t("notepad.discard_btn"),
                QMessageBox.ButtonRole.DestructiveRole,
            )
            box.addButton(t("app.cancel"), QMessageBox.ButtonRole.RejectRole)
            box.exec()
            clicked = box.clickedButton()
            if clicked is save_btn:
                self.tabs.setCurrentIndex(index)
                if not self.save_current_tab():
                    return False
            elif clicked is not discard_btn:
                return False

        self._remove_tab_by_id(doc_id, record_for_reopen=True)
        if self.tabs.count() == 0:
            self.new_tab()
        else:
            self._schedule_session_save()
            self._sync_markdown_toolbar()
            self._refresh_outline()
            self._refresh_status_bar()
            self._emit_dirty_count()
        return True

    def reopen_closed_tab(self) -> NotepadDocument | None:
        """Restore the last closed file or draft tab."""
        pristine_doc_id = (
            self._doc_svc.list_documents()[0].doc_id
            if self._can_replace_sole_pristine_untitled()
            else None
        )
        doc = self._doc_svc.reopen_last_closed()
        if doc is None:
            return None
        if pristine_doc_id is not None:
            self._remove_tab_by_id(pristine_doc_id, record_for_reopen=False)
        pane = self._attach_editor_tab(doc)
        self.tabs.setCurrentWidget(pane)
        self._schedule_session_save()
        self._sync_markdown_toolbar()
        self._refresh_outline()
        self._refresh_status_bar()
        self._emit_dirty_count()
        return doc

    def open_find(self, *, show_replace: bool = False) -> None:
        """Open inline Find / Replace bar prefilled with active selection."""
        editor = self.current_editor()
        selected = editor.textCursor().selectedText().replace("\u2029", "\n") if editor else ""
        self.find_bar.open_find(selected, show_replace=show_replace)

    def find_next(self) -> None:
        """Jump to next match in active document."""
        if not self._matches:
            return
        self._match_idx = (self._match_idx + 1) % len(self._matches)
        self._focus_active_match()

    def find_prev(self) -> None:
        """Jump to previous match in active document."""
        if not self._matches:
            return
        self._match_idx = (self._match_idx - 1) % len(self._matches)
        self._focus_active_match()

    def replace_one(self, replacement: str) -> None:
        """Replace currently focused match and advance to next match."""
        editor = self.current_editor()
        if editor is None or not self._matches:
            return
        if self._match_idx < 0 or self._match_idx >= len(self._matches):
            self._match_idx = 0
        match = self._matches[self._match_idx]
        cursor = editor.textCursor()
        cursor.setPosition(match.start)
        cursor.setPosition(match.end, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(replacement)
        editor.setTextCursor(cursor)
        self._run_find(self.find_bar.current_query(), preserve_index=self._match_idx)

    def replace_all(self, replacement: str) -> None:
        """Replace all matches in active document as a single undoable edit."""
        editor = self.current_editor()
        if editor is None:
            return
        query = self.find_bar.current_query()
        if not query.pattern:
            return
        try:
            updated, count = self._search_svc.replace_all(
                editor.toPlainText(),
                query,
                replacement,
            )
        except InvalidSearchRegexError:
            self.find_bar.set_match_status(-1, 0, error=True)
            return
        if count > 0:
            cursor = editor.textCursor()
            cursor.beginEditBlock()
            cursor.select(QTextCursor.SelectionType.Document)
            cursor.insertText(updated)
            cursor.endEditBlock()
        self._run_find(query)

    def set_theme(self, theme_name: str) -> None:
        """Update toolbar icons, sidebar, Find bar, editors, and Markdown previews."""
        self._settings.theme = theme_name
        self._apply_icons()
        self.sidebar.set_theme(theme_name)
        self.find_bar.set_theme(theme_name)
        for pane in self._panes.values():
            pane.set_theme(theme_name)

    def apply_settings(self, settings: AppSettings) -> None:
        """Propagate updated NotepadSettings across all open editors and preview panes."""
        self._settings = settings
        np_cfg: NotepadSettings = settings.notepad
        for pane in self._panes.values():
            pane.editor.apply_editor_preferences(
                font_family=np_cfg.font_family,
                font_size=np_cfg.font_size,
                tab_size=np_cfg.tab_size,
                word_wrap=np_cfg.word_wrap,
                show_line_numbers=np_cfg.show_line_numbers,
                auto_pair=np_cfg.auto_pair,
            )
            pane.set_large_file_limit(np_cfg.large_file_preview_limit_bytes)
        self.set_theme(settings.theme)

    def retranslate_ui(self) -> None:
        """Update toolbar, Markdown tooltips, status bar, and menus for active locale."""
        t = self._translator.t
        self.sidebar_toggle_btn.setText(t("notepad.sidebar_btn"))
        self.sidebar_toggle_btn.setToolTip(t("notepad.sidebar_tooltip"))
        self.new_btn.setText(t("notepad.new_btn"))
        self.new_btn.setToolTip(t("notepad.new_tooltip"))
        self.open_btn.setText(t("notepad.open_btn"))
        self.open_btn.setToolTip(t("notepad.open_tooltip"))
        self.save_btn.setText(t("notepad.save_btn"))
        self.save_btn.setToolTip(t("notepad.save_tooltip"))
        self.save_as_btn.setText(t("notepad.save_as_btn"))
        self.save_as_btn.setToolTip(t("notepad.save_as_tooltip"))
        self.recent_btn.setText(t("notepad.recent_btn"))
        self.export_btn.setText(t("notepad.export_btn"))
        self.export_html_act.setText(t("notepad.export_html"))
        self.export_pdf_act.setText(t("notepad.export_pdf"))
        self.find_btn.setText(t("notepad.find_btn"))
        self.find_btn.setToolTip(t("notepad.find_tooltip"))

        self.md_bold_btn.setToolTip(t("notepad.md_bold"))
        self.md_italic_btn.setToolTip(t("notepad.md_italic"))
        self.md_strike_btn.setToolTip(t("notepad.md_strike"))
        self.md_code_btn.setToolTip(t("notepad.md_code"))
        self.md_code_block_btn.setToolTip(t("notepad.md_code_block"))
        self.md_quote_btn.setToolTip(t("notepad.md_quote"))
        self.md_bullet_btn.setToolTip(t("notepad.md_bullet"))
        self.md_num_btn.setToolTip(t("notepad.md_numbered"))
        self.md_task_btn.setToolTip(t("notepad.md_task"))
        self.md_link_btn.setToolTip(t("notepad.md_link"))
        self.md_table_btn.setToolTip(t("notepad.md_table"))
        self.view_edit_btn.setText(t("notepad.view_edit"))
        self.view_split_btn.setText(t("notepad.view_split"))
        self.view_preview_btn.setText(t("notepad.view_preview"))
        self.reload_disk_btn.setText(t("notepad.reload_disk_btn"))
        self.keep_mine_btn.setText(t("notepad.keep_mine_btn"))

        self._rebuild_recent_menu()
        self._refresh_external_banner()
        self._refresh_status_bar()

    def flush_session(self) -> None:
        """Immediately persist open tabs and drafts to local Notepad session store."""
        self._session_timer.stop()
        if not self._settings.notepad.restore_session:
            self._session_svc.clear()
            return
        current = self.current_document()
        snapshot = self._doc_svc.export_snapshot(current.doc_id if current else None)
        self._session_svc.save(snapshot)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        """Accept local file drops for opening `.txt`/`.md` files directly."""
        if event.mimeData().hasUrls():
            urls = [u for u in event.mimeData().urls() if u.isLocalFile()]
            if urls:
                event.acceptProposedAction()
                return
        super().dragEnterEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        """Open dropped local files as tabs."""
        if event.mimeData().hasUrls():
            paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
            if paths:
                self.open_files(paths)
                event.acceptProposedAction()
                return
        super().dropEvent(event)

    def _with_editor(self, fn: Callable[[PlainCodeEditor], object]) -> None:
        editor = self.current_editor()
        if editor is not None:
            fn(editor)

    def _bind_shortcut(self, seq: str, cb: Callable[[], object]) -> QShortcut:
        sc = QShortcut(QKeySequence(seq), self, cb)
        sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        return sc

    def _apply_icons(self) -> None:
        theme = self._settings.theme
        self.sidebar_toggle_btn.setIcon(themed_icon("folder", theme, size=16))
        self.new_btn.setIcon(themed_icon("file_plus", theme, on_accent=True, size=16))
        self.open_btn.setIcon(themed_icon("folder_open", theme, size=16))
        self.save_btn.setIcon(themed_icon("save", theme, size=16))
        self.save_as_btn.setIcon(themed_icon("save", theme, size=16))
        self.recent_btn.setIcon(themed_icon("history", theme, size=16))
        self.export_btn.setIcon(themed_icon("download", theme, size=16))
        self.find_btn.setIcon(themed_icon("search", theme, size=16))

    def _watch_path(self, path: Path | None) -> None:
        if path is not None and path.is_file():
            raw = str(path.resolve())
            if raw not in self._watcher.files():
                self._watcher.addPath(raw)

    def _unwatch_path(self, path: Path | None) -> None:
        if path is not None:
            raw = str(path.resolve())
            if raw in self._watcher.files():
                self._watcher.removePath(raw)

    def _on_watched_file_changed(self, raw_path: str) -> None:
        target = Path(raw_path).resolve()
        doc = self._doc_svc.find_by_path(target)
        if doc is None:
            return
        self._watch_path(target)
        if self._doc_svc.has_external_change(doc.doc_id):
            self._externally_changed_ids.add(doc.doc_id)
            self._refresh_external_banner()

    def _refresh_external_banner(self) -> None:
        doc = self.current_document()
        if doc is not None and doc.doc_id in self._externally_changed_ids:
            self.external_lbl.setText(
                self._translator.t("notepad.external_changed_msg", name=doc.title)
            )
            self.external_banner.show()
        else:
            self.external_banner.hide()

    def _on_folder_opened(self, folder: object) -> None:
        if isinstance(folder, Path):
            self._settings.notepad.add_recent_folder(folder)
            self._settings_svc.save(self._settings)

    def _on_sidebar_open_file(self, path: object) -> None:
        if isinstance(path, Path):
            self.open_files([path])

    def _on_outline_jump(self, line_no: int) -> None:
        editor = self.current_editor()
        if editor is not None:
            editor.jump_to_location(line_no, 1)

    def _on_workspace_match_selected(self, path_obj: object, line: int, col: int) -> None:
        if not isinstance(path_obj, Path):
            return
        opened = self.open_files([path_obj])
        if opened:
            editor = self.current_editor()
            if editor is not None:
                editor.jump_to_location(line, col)

    def _attach_editor_tab(self, doc: NotepadDocument) -> MarkdownTabPane:
        cfg = self._settings.notepad
        editor = PlainCodeEditor(
            theme_name=self._settings.theme,
            font_family=cfg.font_family,
            font_size=cfg.font_size,
            tab_size=cfg.tab_size,
            word_wrap=cfg.word_wrap,
            show_line_numbers=cfg.show_line_numbers,
            markdown_mode=doc.is_markdown,
            auto_pair=cfg.auto_pair,
        )
        editor.blockSignals(True)
        editor.setPlainText(doc.content)
        cursor = editor.textCursor()
        block = editor.document().findBlockByNumber(max(0, doc.cursor_line - 1))
        if block.isValid():
            pos = block.position() + min(max(0, doc.cursor_col - 1), block.length() - 1)
            cursor.setPosition(max(0, pos))
            editor.setTextCursor(cursor)
        editor.blockSignals(False)

        try:
            default_mode = ViewMode(cfg.default_view_mode)
        except ValueError:
            default_mode = ViewMode.SPLIT
        initial_mode = default_mode if doc.is_markdown else ViewMode.EDIT
        base_dir = doc.file_path.parent if doc.file_path is not None else None

        pane = MarkdownTabPane(
            editor,
            self._md_renderer,
            theme_name=self._settings.theme,
            view_mode=initial_mode,
            large_file_limit_bytes=cfg.large_file_preview_limit_bytes,
            base_dir=base_dir,
            parent=self.tabs,
        )
        pane.setProperty("doc_id", doc.doc_id)

        self._panes[doc.doc_id] = pane
        self._editors[doc.doc_id] = editor
        idx = self.tabs.addTab(pane, self._format_tab_label(doc))
        if doc.file_path is not None:
            self.tabs.setTabToolTip(idx, str(doc.file_path))
            self._watch_path(doc.file_path)

        editor.textChanged.connect(partial(self._on_editor_text_changed, doc.doc_id))
        editor.cursor_coords_changed.connect(partial(self._on_editor_cursor_changed, doc.doc_id))
        pane.local_file_link_clicked.connect(self._on_preview_local_link)
        return pane

    def _on_preview_local_link(self, target: object) -> None:
        if isinstance(target, Path):
            self.open_files([target])

    def _remove_tab_by_id(self, doc_id: str, *, record_for_reopen: bool) -> None:
        doc = self._doc_svc.get_document(doc_id)
        if doc is not None and doc.file_path is not None:
            self._unwatch_path(doc.file_path)
        self._externally_changed_ids.discard(doc_id)
        self._editors.pop(doc_id, None)
        pane = self._panes.pop(doc_id, None)
        if pane is not None:
            idx = self.tabs.indexOf(pane)
            if idx >= 0:
                self.tabs.removeTab(idx)
            pane.deleteLater()
        self._doc_svc.close_document(doc_id, record_for_reopen=record_for_reopen)

    def _focus_doc(self, doc_id: str) -> None:
        pane = self._panes.get(doc_id)
        if pane is not None:
            self.tabs.setCurrentWidget(pane)
            pane.editor.setFocus()

    def _can_replace_sole_pristine_untitled(self) -> bool:
        docs = self._doc_svc.list_documents()
        return (
            len(docs) == 1
            and docs[0].file_path is None
            and not docs[0].dirty
            and docs[0].content == ""
        )

    def _format_tab_label(self, doc: NotepadDocument) -> str:
        return f"• {doc.title}" if doc.dirty else doc.title

    def _update_tab_title(self, doc: NotepadDocument) -> None:
        pane = self._panes.get(doc.doc_id)
        if pane is None:
            return
        idx = self.tabs.indexOf(pane)
        if idx >= 0:
            self.tabs.setTabText(idx, self._format_tab_label(doc))
            if doc.file_path is not None:
                self.tabs.setTabToolTip(idx, str(doc.file_path))

    def _sync_markdown_toolbar(self) -> None:
        doc = self.current_document()
        pane = self.current_pane()
        is_md = doc.is_markdown if doc is not None else False
        self.md_toolbar_host.setVisible(is_md)
        if pane is not None:
            mode = pane.view_mode
            self.view_edit_btn.setChecked(mode is ViewMode.EDIT)
            self.view_split_btn.setChecked(mode is ViewMode.SPLIT)
            self.view_preview_btn.setChecked(mode is ViewMode.PREVIEW)

    def _refresh_outline(self) -> None:
        doc = self.current_document()
        if doc is None or not doc.is_markdown:
            self.sidebar.update_outline([])
            return
        headings = extract_markdown_headings(doc.content)
        self.sidebar.update_outline(headings)

    def _rebuild_recent_menu(self) -> None:
        self.recent_menu.clear()
        recent = self._settings.notepad.recent_files
        if not recent:
            empty_act = self.recent_menu.addAction(self._translator.t("notepad.recent_empty"))
            empty_act.setEnabled(False)
            return
        for raw_path in recent:
            path = Path(raw_path)
            act = self.recent_menu.addAction(f"{path.name}  —  {path.parent}")
            act.triggered.connect(partial(self.open_files, [path]))

    def _on_editor_text_changed(self, doc_id: str) -> None:
        editor = self._editors.get(doc_id)
        if editor is None:
            return
        cursor = editor.textCursor()
        doc = self._doc_svc.update_content(
            doc_id,
            editor.toPlainText(),
            cursor_line=cursor.blockNumber() + 1,
            cursor_col=cursor.positionInBlock() + 1,
        )
        self._update_tab_title(doc)
        if editor is self.current_editor():
            self._refresh_status_bar()
            self._outline_timer.start()
            if self.find_bar.isVisible():
                self._run_find(self.find_bar.current_query(), preserve_index=self._match_idx)
        self._schedule_session_save()
        self._emit_dirty_count()

    def _on_editor_cursor_changed(self, doc_id: str, line: int, col: int) -> None:
        doc = self._doc_svc.get_document(doc_id)
        if doc is not None:
            doc.cursor_line = line
            doc.cursor_col = col
        if self._editors.get(doc_id) is self.current_editor():
            self._refresh_status_bar()

    def _on_active_tab_changed(self, _index: int) -> None:
        self._sync_markdown_toolbar()
        self._refresh_outline()
        self._refresh_external_banner()
        self._refresh_status_bar()
        if self.find_bar.isVisible():
            self._run_find(self.find_bar.current_query())
        self._schedule_session_save()

    def _on_tab_moved(self, _from_idx: int, _to_idx: int) -> None:
        order: list[str] = []
        for idx in range(self.tabs.count()):
            widget = self.tabs.widget(idx)
            if isinstance(widget, MarkdownTabPane):
                order.append(str(widget.property("doc_id") or ""))
        self._doc_svc.set_tab_order(order)
        self._schedule_session_save()

    def _on_tab_bar_double_clicked(self, index: int) -> None:
        if index == -1:
            self.new_tab()

    def _on_encoding_selected(self, encoding: object) -> None:
        doc = self.current_document()
        if doc is None or not isinstance(encoding, EncodingKind):
            return
        self._doc_svc.set_encoding(doc.doc_id, encoding)
        self._update_tab_title(doc)
        self._refresh_status_bar()
        self._schedule_session_save()
        self._emit_dirty_count()

    def _on_eol_toggled(self) -> None:
        doc = self.current_document()
        if doc is None:
            return
        next_eol = LineEnding.LF if doc.line_ending is LineEnding.CRLF else LineEnding.CRLF
        self._doc_svc.set_line_ending(doc.doc_id, next_eol)
        self._update_tab_title(doc)
        self._refresh_status_bar()
        self._schedule_session_save()
        self._emit_dirty_count()

    def _on_find_query_changed(self, query: object) -> None:
        if isinstance(query, FindQuery):
            self._run_find(query)

    def _on_find_bar_closed(self) -> None:
        self._matches = []
        self._match_idx = -1
        for ed in self._editors.values():
            ed.clear_search_highlights()
        current = self.current_editor()
        if current is not None:
            current.setFocus()

    def _run_find(self, query: FindQuery, *, preserve_index: int | None = None) -> None:
        editor = self.current_editor()
        if editor is None:
            return
        if not query.pattern:
            self._matches = []
            self._match_idx = -1
            editor.clear_search_highlights()
            self.find_bar.set_match_status(-1, 0)
            return
        try:
            self._matches = self._search_svc.find_matches(editor.toPlainText(), query)
        except InvalidSearchRegexError:
            self._matches = []
            self._match_idx = -1
            editor.clear_search_highlights()
            self.find_bar.set_match_status(-1, 0, error=True)
            return

        if not self._matches:
            self._match_idx = -1
            editor.clear_search_highlights()
            self.find_bar.set_match_status(-1, 0)
            return

        if preserve_index is not None and 0 <= preserve_index < len(self._matches):
            self._match_idx = preserve_index
        else:
            self._match_idx = 0
        self._focus_active_match(move_cursor=preserve_index is None)

    def _focus_active_match(self, *, move_cursor: bool = True) -> None:
        editor = self.current_editor()
        if editor is None or not self._matches or self._match_idx < 0:
            return
        match = self._matches[self._match_idx]
        editor.set_search_highlights(self._matches, self._match_idx)
        if move_cursor:
            cursor = editor.textCursor()
            cursor.setPosition(match.start)
            cursor.setPosition(match.end, QTextCursor.MoveMode.KeepAnchor)
            editor.setTextCursor(cursor)
            editor.centerCursor()
        self.find_bar.set_match_status(self._match_idx, len(self._matches))

    def _adjust_zoom(self, delta: int) -> None:
        editor = self.current_editor()
        if editor is not None:
            editor.adjust_zoom(delta)

    def _reset_zoom(self) -> None:
        editor = self.current_editor()
        if editor is not None:
            editor.set_font_size(self._settings.notepad.font_size)

    def _refresh_status_bar(self) -> None:
        doc = self.current_document()
        if doc is None:
            return
        stats = compute_document_stats(doc.content)
        self.status_bar.update_state(
            line=doc.cursor_line,
            col=doc.cursor_col,
            stats=stats,
            encoding=doc.encoding,
            line_ending=doc.line_ending,
            dirty=doc.dirty,
        )

    def _schedule_session_save(self) -> None:
        if self._settings.notepad.restore_session:
            self._session_timer.start()

    def _emit_dirty_count(self) -> None:
        count = self.dirty_count()
        if count != self._last_dirty_count:
            self._last_dirty_count = count
            self.dirty_count_changed.emit(count)
