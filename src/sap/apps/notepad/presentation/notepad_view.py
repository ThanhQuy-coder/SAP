"""Multi-tab workspace view for SAP Notepad with Smart Markdown, Sidebar, and Export."""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from PySide6.QtCore import (
    QBuffer,
    QByteArray,
    QFileSystemWatcher,
    QIODevice,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QDragEnterEvent,
    QDropEvent,
    QImage,
    QImageWriter,
    QKeySequence,
    QResizeEvent,
    QShortcut,
    QShowEvent,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTabBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from sap.application import (
    VALID_NOTEPAD_LINE_SPACINGS,
    AppSettings,
    NotepadSettings,
    SettingsService,
    default_notepad_dir,
)
from sap.apps.notepad.application import (
    DocumentService,
    SearchService,
    SessionService,
    WorkspaceService,
)
from sap.apps.notepad.core import (
    BinaryFileError,
    DocumentStats,
    DocumentStorageError,
    EncodingKind,
    FindMatch,
    FindQuery,
    InvalidSearchRegexError,
    LineEnding,
    NotepadDocument,
    ViewMode,
    build_pasted_image_relpath,
    compute_document_stats,
    extract_markdown_headings,
    is_markdown_path,
    is_supported_text_extension,
)
from sap.apps.notepad.infrastructure import (
    MarkdownItRenderer,
    export_markdown_html,
    export_markdown_pdf,
    write_rendered_html_to_pdf,
)
from sap.apps.notepad.presentation.editor_widget import PlainCodeEditor
from sap.apps.notepad.presentation.find_replace_bar import FindReplaceBar
from sap.apps.notepad.presentation.markdown_tab_pane import MarkdownTabPane
from sap.apps.notepad.presentation.notepad_theme import (
    build_notepad_qss,
    fade_in_widget,
    repolish_widget,
)
from sap.apps.notepad.presentation.status_bar import NotepadStatusBar
from sap.apps.notepad.presentation.workspace_sidebar import WorkspaceSidebar
from sap.presentation.components import (
    FloatingToast,
    FlowLayout,
    move_to_recycle_bin,
    open_with_default_app,
    reveal_in_explorer,
)
from sap.presentation.i18n import Translator
from sap.presentation.themes import get_palette, svg_icon, themed_icon
from sap.presentation.workers import WorkerRunnable, run_in_background


class NotepadWorkspaceView(QWidget):
    """Minimal Notion/Obsidian-style multi-tab Markdown workspace isolated from Vault."""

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
        open_explorer_cb: Callable[[Path, bool], bool] | None = None,
        open_external_cb: Callable[[Path], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("NotepadWorkspace")
        self._translator = translator
        self._settings_svc = settings_service
        self._settings = settings
        self._doc_svc = document_service
        self._session_svc = session_service
        self._search_svc = search_service
        self._ws_svc = workspace_service or WorkspaceService(trash_fn=move_to_recycle_bin)
        self._open_explorer_cb: Callable[[Path, bool], bool] = open_explorer_cb or (
            lambda p, sel: reveal_in_explorer(p, select_file=sel)
        )
        self._open_external_cb: Callable[[Path], bool] = open_external_cb or open_with_default_app
        self._md_renderer = MarkdownItRenderer()
        self._panes: dict[str, MarkdownTabPane] = {}
        self._editors: dict[str, PlainCodeEditor] = {}
        self._matches: list[FindMatch] = []
        self._match_idx: int = -1
        self._last_dirty_count: int = -1
        self._externally_changed_ids: set[str] = set()
        self._watcher = QFileSystemWatcher(self)
        self._saving_active = False
        self._cached_stats: dict[str, DocumentStats] = {}
        self._export_worker: WorkerRunnable | None = None
        self._zoom_percent = max(50, min(250, int(settings.notepad.zoom_percent)))
        self._line_spacing = round(max(1.0, min(2.0, float(settings.notepad.line_spacing))), 2)
        self._responsive_tier = "normal"
        self._auto_collapsed_split_ids: set[str] = set()

        self.setMinimumSize(0, 0)
        self.setAcceptDrops(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Row 1: Unified Minimalist Workspace Header Bar
        self.header_bar = QFrame(self)
        self.header_bar.setObjectName("NotepadHeaderBar")
        self.header_bar.setMinimumWidth(0)
        self._header_row = QHBoxLayout(self.header_bar)
        header_row = self._header_row
        header_row.setContentsMargins(12, 6, 12, 6)
        header_row.setSpacing(6)

        self.sidebar_toggle_btn = QPushButton(self.header_bar)
        self.sidebar_toggle_btn.setObjectName("NpGhostBtn")
        self.sidebar_toggle_btn.setCheckable(True)

        self.new_btn = QPushButton(self.header_bar)
        self.new_btn.setObjectName("NpPrimaryPill")

        self.open_btn = QPushButton(self.header_bar)
        self.open_btn.setObjectName("NpGhostBtn")

        self.save_btn = QPushButton(self.header_bar)
        self.save_btn.setObjectName("NpGhostBtn")

        self._header_vsep = self._make_vsep(self.header_bar)
        header_row.addWidget(self.sidebar_toggle_btn)
        header_row.addWidget(self._header_vsep)
        header_row.addWidget(self.new_btn)
        header_row.addWidget(self.open_btn)
        header_row.addWidget(self.save_btn)

        # Center Document Breadcrumb + Live Saving/Saved Indicator
        header_row.addStretch(1)
        self.doc_title_lbl = QLabel(self.header_bar)
        self.doc_title_lbl.setObjectName("NpDocTitle")
        self.doc_title_lbl.setMinimumWidth(0)
        self.save_badge = QLabel(self.header_bar)
        self.save_badge.setObjectName("NpSaveBadge")
        header_row.addWidget(self.doc_title_lbl)
        header_row.addWidget(self.save_badge)
        header_row.addStretch(1)

        # Right Segmented View Switcher + Find + Format Toggle + Overflow Actions
        self.find_btn = QPushButton(self.header_bar)
        self.find_btn.setObjectName("NpGhostBtn")

        self.view_segment = QFrame(self.header_bar)
        self.view_segment.setObjectName("ViewSegmentedControl")
        seg_row = QHBoxLayout(self.view_segment)
        seg_row.setContentsMargins(2, 2, 2, 2)
        seg_row.setSpacing(2)
        self.view_mode_group = QButtonGroup(self.view_segment)
        self.view_mode_group.setExclusive(True)
        self.view_edit_btn = QPushButton(self.view_segment)
        self.view_split_btn = QPushButton(self.view_segment)
        self.view_preview_btn = QPushButton(self.view_segment)
        for btn in (self.view_edit_btn, self.view_split_btn, self.view_preview_btn):
            btn.setObjectName("SegmentBtn")
            btn.setCheckable(True)
            self.view_mode_group.addButton(btn)
            seg_row.addWidget(btn)

        self.format_toggle_btn = QPushButton("Aa", self.header_bar)
        self.format_toggle_btn.setObjectName("NpGhostBtn")
        self.format_toggle_btn.setCheckable(True)
        self.format_toggle_btn.setChecked(settings.notepad.show_format_toolbar)
        self.format_toggle_btn.setIconSize(QSize(13, 13))

        self.more_btn = QPushButton(self.header_bar)
        self.more_btn.setObjectName("NpGhostBtn")
        self.more_menu = QMenu(self.more_btn)
        self.paper_action = self.more_menu.addAction("")
        self.paper_action.setCheckable(True)
        self.paper_action.triggered.connect(self._toggle_paper)
        self.compact_open_act = self.more_menu.addAction("")
        self.compact_find_act = self.more_menu.addAction("")
        self.compact_view_menu = QMenu(self.more_menu)
        self.compact_view_edit_act = self.compact_view_menu.addAction("")
        self.compact_view_split_act = self.compact_view_menu.addAction("")
        self.compact_view_preview_act = self.compact_view_menu.addAction("")
        self.compact_view_sub_act = self.more_menu.addMenu(self.compact_view_menu)
        self._compact_menu_sep = self.more_menu.addSeparator()
        for act in (
            self.compact_open_act,
            self.compact_find_act,
            self.compact_view_sub_act,
            self._compact_menu_sep,
        ):
            act.setVisible(False)
        self.save_as_act = self.more_menu.addAction("")
        self.format_md_act = self.more_menu.addAction("")
        self.auto_save_act = self.more_menu.addAction("")
        self.auto_save_act.setCheckable(True)
        self.auto_save_act.setChecked(settings.notepad.auto_save)
        self.recent_menu = QMenu(self.more_menu)
        self.recent_sub_act = self.more_menu.addMenu(self.recent_menu)
        self.more_menu.addSeparator()
        self.locate_folder_act = self.more_menu.addAction("")
        self.reveal_explorer_act = self.more_menu.addAction("")
        self.more_menu.addSeparator()
        self.export_html_act = self.more_menu.addAction("")
        self.export_pdf_act = self.more_menu.addAction("")
        self.more_btn.setMenu(self.more_menu)

        for btn in (
            self.sidebar_toggle_btn,
            self.new_btn,
            self.open_btn,
            self.save_btn,
            self.find_btn,
            self.more_btn,
        ):
            btn.setIconSize(QSize(16, 16))

        header_row.addWidget(self.find_btn)
        header_row.addWidget(self.view_segment)
        header_row.addWidget(self.format_toggle_btn)
        header_row.addWidget(self.more_btn)
        root.addWidget(self.header_bar)

        # Row 2: Contextual Smart Markdown Ribbon (collapsible for Zen focus)
        self.md_toolbar_host = QFrame(self)
        self.md_toolbar_host.setObjectName("MarkdownRibbon")
        md_outer = QVBoxLayout(self.md_toolbar_host)
        md_outer.setContentsMargins(14, 6, 14, 6)
        md_outer.setSpacing(0)
        md_flow_host = QWidget(self.md_toolbar_host)
        md_flow_host.setObjectName("TransparentRow")
        md_flow = FlowLayout(md_flow_host, margin=0, h_spacing=6, v_spacing=4)

        self.md_h1_btn = QPushButton("H1", md_flow_host)
        self.md_h2_btn = QPushButton("H2", md_flow_host)
        self.md_h3_btn = QPushButton("H3", md_flow_host)
        self.md_bold_btn = QPushButton("B", md_flow_host)
        self.md_bold_btn.setProperty("mdKind", "bold")
        self.md_italic_btn = QPushButton("I", md_flow_host)
        self.md_italic_btn.setProperty("mdKind", "italic")
        self.md_strike_btn = QPushButton("S", md_flow_host)
        self.md_strike_btn.setProperty("mdKind", "strike")
        self.md_code_btn = QPushButton("</>", md_flow_host)
        self.md_code_btn.setProperty("mdKind", "code")
        self.md_code_block_btn = QPushButton("{ } Code", md_flow_host)
        self.md_code_block_btn.setProperty("mdKind", "code")
        self.md_quote_btn = QPushButton("❞ Quote", md_flow_host)
        self.md_bullet_btn = QPushButton("• List", md_flow_host)
        self.md_num_btn = QPushButton("1. List", md_flow_host)
        self.md_task_btn = QPushButton("Task", md_flow_host)
        self.md_task_btn.setIconSize(QSize(14, 14))
        self.md_link_btn = QPushButton("Link", md_flow_host)
        self.md_link_btn.setIconSize(QSize(14, 14))
        self.md_table_btn = QPushButton("Table", md_flow_host)
        self.md_table_btn.setIconSize(QSize(14, 14))
        self.md_indent_btn = QPushButton("Tab", md_flow_host)
        self.md_indent_btn.setIconSize(QSize(14, 14))
        self.md_outdent_btn = QPushButton("Shift+Tab", md_flow_host)
        self.md_outdent_btn.setIconSize(QSize(14, 14))

        for group in (
            (self.md_h1_btn, self.md_h2_btn, self.md_h3_btn),
            (self.md_bold_btn, self.md_italic_btn, self.md_strike_btn, self.md_code_btn),
            (
                self.md_code_block_btn,
                self.md_quote_btn,
                self.md_bullet_btn,
                self.md_num_btn,
                self.md_task_btn,
            ),
            (self.md_indent_btn, self.md_outdent_btn),
            (self.md_link_btn, self.md_table_btn),
        ):
            for btn in group:
                btn.setObjectName("MdChipBtn")
                md_flow.addWidget(btn)
            if group[-1] is not self.md_table_btn:
                md_flow.addWidget(self._make_vsep(md_flow_host))

        md_flow.addWidget(self._make_vsep(md_flow_host))
        self.md_format_btn = QPushButton(md_flow_host)
        self.md_format_btn.setObjectName("MdChipBtn")
        self.md_format_btn.setIconSize(QSize(14, 14))
        md_flow.addWidget(self.md_format_btn)

        self.md_line_spacing_combo = QComboBox(md_flow_host)
        self.md_line_spacing_combo.setObjectName("MdLineSpacingCombo")
        for val in VALID_NOTEPAD_LINE_SPACINGS:
            self.md_line_spacing_combo.addItem(f"{val:.1f}\u00d7", val)
        self._sync_line_spacing_combo(self._line_spacing)
        md_flow.addWidget(self.md_line_spacing_combo)

        self.md_collapse_btn = QPushButton(md_flow_host)
        self.md_collapse_btn.setObjectName("MdChipBtn")
        self.md_collapse_btn.setIconSize(QSize(14, 14))
        md_flow.addWidget(self.md_collapse_btn)

        md_outer.addWidget(md_flow_host)
        root.addWidget(self.md_toolbar_host)

        # Workspace Splitter: Collapsible Sidebar | Main Editor / Empty State Stack
        self.workspace_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.workspace_splitter.setObjectName("NpWorkspaceSplitter")
        self.workspace_splitter.setHandleWidth(4)
        self.workspace_splitter.setChildrenCollapsible(False)

        self.sidebar = WorkspaceSidebar(
            translator,
            self._ws_svc,
            theme_name=settings.theme,
            open_external_cb=self._open_external_cb,
            parent=self.workspace_splitter,
        )
        self.sidebar.hide()

        editor_container = QWidget(self.workspace_splitter)
        editor_col = QVBoxLayout(editor_container)
        editor_col.setContentsMargins(0, 0, 0, 0)
        editor_col.setSpacing(0)

        # Current note folder location strip + quick Explorer actions
        self.location_bar = QFrame(editor_container)
        self.location_bar.setObjectName("NpLocationBar")
        loc_row = QHBoxLayout(self.location_bar)
        loc_row.setContentsMargins(12, 4, 12, 4)
        loc_row.setSpacing(6)
        self.location_icon_lbl = QLabel(self.location_bar)
        self.location_path_lbl = QLabel(self.location_bar)
        self.location_path_lbl.setObjectName("NpPathLabel")
        self.location_path_lbl.setMinimumWidth(0)
        self.location_path_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.copy_path_btn = QPushButton(self.location_bar)
        self.copy_path_btn.setObjectName("StatusChipButton")
        self.copy_path_btn.setIconSize(QSize(13, 13))
        self.locate_btn = QPushButton(self.location_bar)
        self.locate_btn.setObjectName("StatusChipButton")
        self.locate_btn.setIconSize(QSize(13, 13))
        self.open_explorer_btn = QPushButton(self.location_bar)
        self.open_explorer_btn.setObjectName("StatusChipButton")
        self.open_explorer_btn.setIconSize(QSize(13, 13))
        loc_row.addWidget(self.location_icon_lbl)
        loc_row.addWidget(self.location_path_lbl, stretch=1)
        loc_row.addWidget(self.copy_path_btn)
        loc_row.addWidget(self.locate_btn)
        loc_row.addWidget(self.open_explorer_btn)
        editor_col.addWidget(self.location_bar)

        # External file change non-blocking banner
        self.external_banner = QFrame(editor_container)
        self.external_banner.setObjectName("InfoBanner")
        ext_row = QHBoxLayout(self.external_banner)
        ext_row.setContentsMargins(10, 5, 10, 5)
        ext_row.setSpacing(8)
        self.external_lbl = QLabel(self.external_banner)
        self.external_lbl.setWordWrap(True)
        self.reload_disk_btn = QPushButton(self.external_banner)
        self.reload_disk_btn.setObjectName("NpPrimaryPill")
        self.keep_mine_btn = QPushButton(self.external_banner)
        self.keep_mine_btn.setObjectName("NpGhostBtn")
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

        self.workspace_stack = QStackedWidget(editor_container)
        self.workspace_stack.setMinimumSize(0, 0)
        self.tabs = QTabWidget(self.workspace_stack)
        self.tabs.setObjectName("NotepadTabs")
        self.tabs.setMinimumSize(0, 0)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.tabBar().setUsesScrollButtons(True)

        self.empty_state = self._build_empty_state(self.workspace_stack)
        self.workspace_stack.addWidget(self.tabs)
        self.workspace_stack.addWidget(self.empty_state)
        editor_col.addWidget(self.workspace_stack, stretch=1)

        self.workspace_splitter.addWidget(self.sidebar)
        self.workspace_splitter.addWidget(editor_container)
        self.workspace_splitter.setStretchFactor(0, 0)
        self.workspace_splitter.setStretchFactor(1, 1)
        root.addWidget(self.workspace_splitter, stretch=1)

        self.status_bar = NotepadStatusBar(translator, parent=self)
        self.status_bar.set_auto_save_state(
            settings.notepad.auto_save,
            settings.notepad.auto_save_interval_seconds,
        )
        self.status_bar.set_zoom_percent(self._zoom_percent)
        root.addWidget(self.status_bar)

        self.export_toast = FloatingToast(
            translator,
            theme_name=settings.theme,
            open_folder_cb=lambda p: self._open_explorer_cb(p, True),
            parent=self,
        )

        # Timers
        self._session_timer = QTimer(self)
        self._session_timer.setSingleShot(True)
        self._session_timer.setInterval(1500)
        self._session_timer.timeout.connect(self.flush_session)

        self._auto_save_timer = QTimer(self)
        self._auto_save_timer.setSingleShot(True)
        self._auto_save_timer.setInterval(settings.notepad.auto_save_interval_seconds * 1000)
        self._auto_save_timer.timeout.connect(self.run_auto_save)

        self._outline_timer = QTimer(self)
        self._outline_timer.setSingleShot(True)
        self._outline_timer.setInterval(200)
        self._outline_timer.timeout.connect(self._refresh_outline)

        self._stats_timer = QTimer(self)
        self._stats_timer.setSingleShot(True)
        self._stats_timer.setInterval(180)
        self._stats_timer.timeout.connect(self._recompute_active_stats)

        self._saving_pulse_timer = QTimer(self)
        self._saving_pulse_timer.setSingleShot(True)
        self._saving_pulse_timer.setInterval(320)
        self._saving_pulse_timer.timeout.connect(self._finish_saving_pulse)

        self._zoom_save_timer = QTimer(self)
        self._zoom_save_timer.setSingleShot(True)
        self._zoom_save_timer.setInterval(400)
        self._zoom_save_timer.timeout.connect(self._persist_zoom_setting)

        # Wire UI events
        self.sidebar_toggle_btn.toggled.connect(self.set_sidebar_visible)
        self.new_btn.clicked.connect(self.new_tab)
        self.open_btn.clicked.connect(self.open_file_dialog)
        self.save_btn.clicked.connect(self.save_current_tab)
        self.save_as_act.triggered.connect(self.save_current_tab_as)
        self.format_md_act.triggered.connect(self.format_current_document)
        self.auto_save_act.triggered.connect(self.set_auto_save_enabled)
        self.locate_folder_act.triggered.connect(self.locate_current_note_folder)
        self.reveal_explorer_act.triggered.connect(self.reveal_current_in_explorer)
        self.export_html_act.triggered.connect(self.export_current_html_dialog)
        self.export_pdf_act.triggered.connect(self.export_current_pdf_dialog)
        self.copy_path_btn.clicked.connect(self.copy_current_location)
        self.locate_btn.clicked.connect(self.locate_current_note_folder)
        self.open_explorer_btn.clicked.connect(self.reveal_current_in_explorer)
        self.find_btn.clicked.connect(lambda: self.open_find(show_replace=False))
        self.compact_open_act.triggered.connect(self.open_file_dialog)
        self.compact_find_act.triggered.connect(lambda: self.open_find(show_replace=False))
        self.compact_view_edit_act.triggered.connect(
            lambda: self.set_active_view_mode(ViewMode.EDIT)
        )
        self.compact_view_split_act.triggered.connect(
            lambda: self.set_active_view_mode(ViewMode.SPLIT)
        )
        self.compact_view_preview_act.triggered.connect(
            lambda: self.set_active_view_mode(ViewMode.PREVIEW)
        )
        self.format_toggle_btn.toggled.connect(self.set_format_toolbar_visible)
        self.md_format_btn.clicked.connect(self.format_current_document)
        self.md_collapse_btn.clicked.connect(lambda: self.format_toggle_btn.setChecked(False))
        self.md_line_spacing_combo.currentIndexChanged.connect(self._on_line_spacing_combo_changed)
        self.tabs.currentChanged.connect(self._on_active_tab_changed)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.tabBar().tabMoved.connect(self._on_tab_moved)
        self.tabs.tabBarDoubleClicked.connect(self._on_tab_bar_double_clicked)

        self.sidebar.note_selected.connect(self._focus_doc)
        self.sidebar.file_open_requested.connect(self._on_sidebar_open_file)
        self.sidebar.heading_jump_requested.connect(self._on_outline_jump)
        self.sidebar.search_match_selected.connect(self._on_workspace_match_selected)
        self.sidebar.folder_opened.connect(self._on_folder_opened)
        self.sidebar.locate_current_requested.connect(self.locate_current_note_folder)
        self.sidebar.open_folder_explorer_requested.connect(self.open_folder_in_explorer)
        self.sidebar.item_renamed.connect(self._on_sidebar_item_renamed)
        self.sidebar.item_deleted.connect(self._on_sidebar_item_deleted)

        self.reload_disk_btn.clicked.connect(self.reload_active_from_disk)
        self.keep_mine_btn.clicked.connect(self.keep_active_buffer)
        self._watcher.fileChanged.connect(self._on_watched_file_changed)

        # Markdown formatting ribbon wiring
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
        self.md_quote_btn.clicked.connect(lambda: self._with_editor(lambda e: e.toggle_quote()))
        self.md_bullet_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.toggle_bullet_list())
        )
        self.md_num_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.toggle_numbered_list())
        )
        self.md_task_btn.clicked.connect(
            lambda: self._with_editor(lambda e: e.toggle_task_at_cursor())
        )
        self.md_indent_btn.clicked.connect(lambda: self._with_editor(lambda e: e.indent_lines()))
        self.md_outdent_btn.clicked.connect(lambda: self._with_editor(lambda e: e.outdent_lines()))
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
        self.status_bar.auto_save_toggled.connect(self.toggle_auto_save)
        self.status_bar.zoom_out_requested.connect(lambda: self._adjust_zoom(-10))
        self.status_bar.zoom_reset_requested.connect(self._reset_zoom)
        self.status_bar.zoom_in_requested.connect(lambda: self._adjust_zoom(10))

        # Scoped module shortcuts (never steal Vault shortcuts!)
        self._shortcuts = [
            self._bind_shortcut("Ctrl+N", self.new_tab),
            self._bind_shortcut("Ctrl+T", self.new_tab),
            self._bind_shortcut("Ctrl+Tab", lambda: self.cycle_tab(1)),
            self._bind_shortcut("Ctrl+Shift+Tab", lambda: self.cycle_tab(-1)),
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
                lambda: self._with_editor(lambda e: e.exit_code_block_or_toggle_task()),
            ),
            self._bind_shortcut("Alt+Up", lambda: self._with_editor(lambda e: e.move_lines(-1))),
            self._bind_shortcut("Alt+Down", lambda: self._with_editor(lambda e: e.move_lines(1))),
            self._bind_shortcut(
                "Ctrl+Shift+D", lambda: self._with_editor(lambda e: e.duplicate_line())
            ),
            self._bind_shortcut("Shift+Alt+F", self.format_current_document),
            self._bind_shortcut("Ctrl+=", lambda: self._adjust_zoom(10)),
            self._bind_shortcut("Ctrl++", lambda: self._adjust_zoom(10)),
            self._bind_shortcut("Ctrl+Shift+=", lambda: self._adjust_zoom(10)),
            self._bind_shortcut("Ctrl+-", lambda: self._adjust_zoom(-10)),
            self._bind_shortcut("Ctrl+0", self._reset_zoom),
        ]

        self._translator.language_changed.connect(self.retranslate_ui)
        self._apply_workspace_theme()
        self.retranslate_ui()
        self._apply_icons()
        self._rebuild_recent_menu()
        self.restore_or_initialize()

    @staticmethod
    def _make_vsep(parent: QWidget) -> QFrame:
        sep = QFrame(parent)
        sep.setObjectName("NpVertSep")
        sep.setFrameShape(QFrame.Shape.VLine)
        return sep

    def _build_empty_state(self, parent: QWidget) -> QWidget:
        host = QWidget(parent)
        outer = QVBoxLayout(host)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addStretch(1)

        row = QHBoxLayout()
        row.addStretch(1)
        self.empty_card = QFrame(host)
        self.empty_card.setObjectName("NotepadEmptyCard")
        self.empty_card.setMaximumWidth(520)
        card = QVBoxLayout(self.empty_card)
        card.setSpacing(12)
        card.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.empty_icon_lbl = QLabel(self.empty_card)
        self.empty_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.empty_title_lbl = QLabel(self.empty_card)
        self.empty_title_lbl.setObjectName("EmptyTitle")
        self.empty_title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_title_lbl.setWordWrap(True)

        self.empty_subtitle_lbl = QLabel(self.empty_card)
        self.empty_subtitle_lbl.setObjectName("EmptySubtitle")
        self.empty_subtitle_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_subtitle_lbl.setWordWrap(True)

        actions_wrap = QWidget(self.empty_card)
        actions_wrap.setObjectName("TransparentRow")
        actions_row = FlowLayout(actions_wrap, margin=4, h_spacing=8, v_spacing=8)
        self.empty_new_btn = QPushButton(actions_wrap)
        self.empty_new_btn.setObjectName("NpPrimaryPill")
        self.empty_open_btn = QPushButton(actions_wrap)
        self.empty_open_btn.setObjectName("NpGhostBtn")
        self.empty_folder_btn = QPushButton(actions_wrap)
        self.empty_folder_btn.setObjectName("NpGhostBtn")
        for btn in (self.empty_new_btn, self.empty_open_btn, self.empty_folder_btn):
            btn.setIconSize(QSize(15, 15))
            actions_row.addWidget(btn)

        self.empty_recent_heading_lbl = QLabel(self.empty_card)
        self.empty_recent_heading_lbl.setObjectName("MutedLabel")
        self.empty_recent_host = QWidget(self.empty_card)
        self.empty_recent_host.setObjectName("TransparentRow")
        self._empty_recent_layout = QVBoxLayout(self.empty_recent_host)
        self._empty_recent_layout.setContentsMargins(0, 0, 0, 0)
        self._empty_recent_layout.setSpacing(4)

        self.empty_shortcuts_lbl = QLabel(self.empty_card)
        self.empty_shortcuts_lbl.setObjectName("EmptyShortcutHint")
        self.empty_shortcuts_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_shortcuts_lbl.setWordWrap(True)

        card.addWidget(self.empty_icon_lbl)
        card.addWidget(self.empty_title_lbl)
        card.addWidget(self.empty_subtitle_lbl)
        card.addWidget(actions_wrap)
        card.addWidget(self.empty_recent_heading_lbl)
        card.addWidget(self.empty_recent_host)
        card.addWidget(self.empty_shortcuts_lbl)

        self.empty_new_btn.clicked.connect(self.new_tab)
        self.empty_open_btn.clicked.connect(self.open_file_dialog)
        self.empty_folder_btn.clicked.connect(self.open_workspace_folder_dialog)

        row.addWidget(self.empty_card)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)
        return host

    def restore_or_initialize(self) -> None:
        """Restore persisted tabs/drafts or open a clean untitled document."""
        if self._settings.notepad.recent_folders:
            first_dir = Path(self._settings.notepad.recent_folders[0])
            if first_dir.is_dir():
                self.sidebar.set_root_folder(first_dir, defer_scan=True)
        if self._settings.notepad.restore_session:
            snapshot = self._session_svc.load()
            if snapshot is not None and snapshot.tabs:
                docs, active_id = self._doc_svc.restore_snapshot(snapshot)
                for doc in docs:
                    self._attach_editor_tab(doc)
                if active_id is not None:
                    self._focus_doc(active_id)
                if self.tabs.count() > 0:
                    self._sync_workspace_state()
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
        was_hidden = not self.sidebar.isVisible()
        self.sidebar.setVisible(visible)
        if visible and was_hidden:
            fade_in_widget(self.sidebar, duration_ms=140)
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

    def _toggle_paper(self, checked: bool) -> None:
        pane = self.current_pane()
        if pane is not None:
            pane.set_paper_mode(checked)
            self._sync_markdown_toolbar()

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
        self._sync_workspace_state()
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
            self._sync_workspace_state()
        return opened

    def save_current_tab(self) -> bool:
        """Atomically save active tab, prompting Save As if untitled."""
        doc = self.current_document()
        if doc is None:
            return False
        if doc.file_path is None:
            return self.save_current_tab_as()
        if self._save_conflicts(doc.doc_id):
            self._refresh_external_banner()
            return False
        if self._settings.notepad.format_on_save and doc.is_markdown:
            self.format_current_document()
        self._trigger_saving_pulse()
        self._unwatch_path(doc.file_path)
        try:
            self._doc_svc.save_document(doc.doc_id)
        except DocumentStorageError:
            self._saving_active = False
            self._refresh_header_meta()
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
        self._sync_workspace_state()
        self._schedule_session_save()
        return True

    def save_current_tab_as(self) -> bool:
        """Prompt target path and atomically write active tab to disk."""
        return self.save_tab_as()

    def save_tab_as(self, doc_id: str | None = None, *, default_ext: str | None = None) -> bool:
        """Prompt target path and atomically write the specified (or active) tab to disk."""
        doc = self._doc_svc.get_document(doc_id) if doc_id is not None else self.current_document()
        if doc is None:
            return False
        t = self._translator.t
        if doc.file_path is not None:
            default_name = str(doc.file_path)
        elif default_ext and not Path(doc.title).suffix:
            default_name = f"{doc.title}{default_ext}"
        else:
            default_name = doc.title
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
        if old_path == target.resolve() and self._save_conflicts(doc.doc_id):
            self._refresh_external_banner()
            return False
        if (
            self._settings.notepad.format_on_save
            and doc.is_markdown
            and doc is self.current_document()
        ):
            self.format_current_document()
        self._trigger_saving_pulse()
        if old_path is not None:
            self._unwatch_path(old_path)
        try:
            self._doc_svc.save_document(doc.doc_id, target_path=target)
        except DocumentStorageError:
            self._saving_active = False
            self._refresh_header_meta()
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
        self._sync_workspace_state()
        self._schedule_session_save()
        return True

    def export_current_html_dialog(self) -> Path | None:
        """Export active document to self-contained themed HTML file asynchronously."""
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
        dest = Path(selected)
        theme_name = self._settings.theme
        self._export_worker = run_in_background(
            export_markdown_html,
            dest,
            doc.content,
            theme_name=theme_name,
            renderer=self._md_renderer,
            on_success=lambda written: self._on_async_export_success(
                "notepad.export_html_done", written
            ),
            on_error=self._on_async_export_error,
        )
        return dest.resolve()

    def export_current_to_html(self, dest: Path) -> Path | None:
        """Programmatically export active document as HTML."""
        doc = self.current_document()
        if doc is None:
            return None
        written = export_markdown_html(
            dest,
            doc.content,
            theme_name=self._settings.theme,
            renderer=self._md_renderer,
        )
        self.export_toast.show_export_success("notepad.export_html_done", written)
        return written

    def export_current_pdf_dialog(self) -> Path | None:
        """Export active document to PDF via background HTML render + QPdfWriter."""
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
        dest = Path(selected)
        base_dir = doc.file_path.parent if doc.file_path is not None else None
        self._export_worker = run_in_background(
            self._md_renderer.render_html,
            doc.content,
            theme_name="light",
            for_pdf=True,
            on_success=partial(self._on_async_pdf_html_ready, dest, base_dir),
            on_error=self._on_async_export_error,
        )
        return dest.resolve()

    def _on_async_pdf_html_ready(
        self,
        dest: Path,
        base_dir: Path | None,
        html_doc: object,
    ) -> None:
        if not isinstance(html_doc, str):
            return
        try:
            written = write_rendered_html_to_pdf(dest, html_doc, base_dir=base_dir)
        except DocumentStorageError as exc:
            self._on_async_export_error(exc)
            return
        self._on_async_export_success("notepad.export_pdf_done", written)

    def _on_async_export_success(self, msg_key: str, written: object) -> None:
        self._export_worker = None
        if isinstance(written, Path):
            self.export_toast.show_export_success(msg_key, written)

    def _on_async_export_error(self, _exc: Exception) -> None:
        self._export_worker = None
        QMessageBox.warning(
            self,
            self._translator.t("errors.title"),
            self._translator.t("errors.storage"),
        )

    def export_current_to_pdf(self, dest: Path) -> Path | None:
        """Programmatically export active document as PDF using QPdfWriter."""
        doc = self.current_document()
        if doc is None:
            return None
        written = export_markdown_pdf(
            dest,
            doc.content,
            theme_name="light",
            renderer=self._md_renderer,
            base_dir=doc.file_path.parent if doc.file_path is not None else None,
        )
        self.export_toast.show_export_success("notepad.export_pdf_done", written)
        return written

    def cycle_tab(self, delta: int) -> None:
        """Switch to next (delta=1) or previous (delta=-1) open document tab."""
        count = self.tabs.count()
        if count <= 1:
            return
        next_idx = (self.tabs.currentIndex() + delta) % count
        self.tabs.setCurrentIndex(next_idx)
        editor = self.current_editor()
        if editor is not None:
            editor.setFocus()

    def toggle_auto_save(self) -> None:
        """Toggle automatic saving (3-5s) on or off and persist preference."""
        self.set_auto_save_enabled(not self._settings.notepad.auto_save)

    def set_auto_save_enabled(self, enabled: bool) -> None:
        """Enable or disable automatic background file saving."""
        self._settings.notepad.auto_save = bool(enabled)
        self._settings_svc.save(self._settings)
        self.auto_save_act.blockSignals(True)
        self.auto_save_act.setChecked(self._settings.notepad.auto_save)
        self.auto_save_act.blockSignals(False)
        self.status_bar.set_auto_save_state(
            self._settings.notepad.auto_save,
            self._settings.notepad.auto_save_interval_seconds,
        )
        if self._settings.notepad.auto_save:
            self._schedule_auto_save()
        else:
            self._auto_save_timer.stop()

    def run_auto_save(self) -> int:
        """Save all dirty disk-backed documents automatically and persist session drafts."""
        if not self._settings.notepad.auto_save:
            return 0
        saved_count = self._save_dirty_disk_documents()
        self.flush_session()
        return saved_count

    def save_all_before_close(self, *, autosave_dir: Path | None = None) -> int:
        """Save all unsaved changes before app exit without prompting the user."""
        self._auto_save_timer.stop()
        self._session_timer.stop()
        saved_count = self._save_dirty_disk_documents()

        if self._settings.notepad.restore_session:
            self.flush_session()
        else:
            draft_dir = autosave_dir or (default_notepad_dir() / "autosave")
            for doc in self._doc_svc.list_documents():
                if doc.file_path is None and doc.dirty:
                    target = self._unique_autosave_path(draft_dir, doc.title)
                    try:
                        self._doc_svc.save_document(doc.doc_id, target_path=target)
                        saved_count += 1
                    except (DocumentStorageError, OSError):
                        continue
        # Untitled tabs are safe after a successful session snapshot.
        pending = [
            doc.title
            for doc in self._doc_svc.list_documents()
            if doc.dirty and (doc.file_path or not self._settings.notepad.restore_session)
        ]
        if pending:
            raise DocumentStorageError(", ".join(pending))
        if not self._settings.notepad.restore_session:
            self._session_svc.clear()
        return saved_count

    def shutdown_timers(self) -> None:
        """Stop background timers and floating toast cleanly on close."""
        self._auto_save_timer.stop()
        self._session_timer.stop()
        self._outline_timer.stop()
        self._stats_timer.stop()
        self._saving_pulse_timer.stop()
        if self._zoom_save_timer.isActive():
            self._zoom_save_timer.stop()
            self._persist_zoom_setting()
        self.export_toast.dismiss()

    def open_md_paths(self) -> list[Path]:
        """Return disk paths of currently open Markdown tabs."""
        return [
            doc.file_path
            for doc in self._doc_svc.list_documents()
            if doc.file_path is not None and doc.is_markdown
        ]

    def copy_current_location(self) -> None:
        """Copy active note path (or active folder) to the standard clipboard."""
        doc = self.current_document()
        target_text = ""
        if doc is not None and doc.file_path is not None:
            target_text = str(doc.file_path)
        elif self.sidebar.root_folder is not None:
            target_text = str(self.sidebar.root_folder)
        if not target_text:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(target_text)

    def locate_current_note_folder(self) -> bool:
        """Reveal current note's parent folder inside the Sidebar Files explorer."""
        doc = self.current_document()
        if doc is not None and doc.file_path is not None and doc.file_path.parent.is_dir():
            target_file = doc.file_path.resolve()
            self.set_sidebar_visible(True)
            self.sidebar.tabs.setCurrentWidget(self.sidebar.files_tab)
            current_root = self.sidebar.root_folder
            if current_root is None or not target_file.is_relative_to(current_root.resolve()):
                self.sidebar.set_root_folder(target_file.parent)
            else:
                self.sidebar.refresh_tree()
            self.sidebar.select_path_in_tree(target_file)
            return True
        if self.sidebar.root_folder is not None:
            self.set_sidebar_visible(True)
            self.sidebar.tabs.setCurrentWidget(self.sidebar.files_tab)
            return True
        return False

    def reveal_current_in_explorer(self) -> bool:
        """Open Windows Explorer at the active note's file or workspace/draft folder."""
        doc = self.current_document()
        if doc is not None and doc.file_path is not None:
            return self._open_explorer_cb(doc.file_path, True)
        if self.sidebar.root_folder is not None:
            return self._open_explorer_cb(self.sidebar.root_folder, False)
        drafts_dir = default_notepad_dir() / "sessions"
        drafts_dir.mkdir(parents=True, exist_ok=True)
        return self._open_explorer_cb(drafts_dir, False)

    def open_folder_in_explorer(self, folder: object) -> bool:
        """Open ``folder`` directly in Windows Explorer."""
        if isinstance(folder, Path):
            return self._open_explorer_cb(folder, False)
        return self.reveal_current_in_explorer()

    def _save_conflicts(self, doc_id: str) -> bool:
        # File watcher events may still be queued when the save timer fires.
        if self._doc_svc.has_external_change(doc_id):
            self._externally_changed_ids.add(doc_id)
        return doc_id in self._externally_changed_ids

    def _save_dirty_disk_documents(self) -> int:
        saved = 0
        dirty_disk_docs = [
            doc for doc in self._doc_svc.list_documents() if doc.file_path is not None and doc.dirty
        ]
        if not dirty_disk_docs:
            return 0
        self._trigger_saving_pulse()
        for doc in dirty_disk_docs:
            path = doc.file_path
            if path is None or self._save_conflicts(doc.doc_id):
                continue
            self._unwatch_path(path)
            try:
                self._doc_svc.save_document(doc.doc_id)
                saved += 1
            except (DocumentStorageError, OSError):
                self._watch_path(path)
                continue
            self._watch_path(path)
            self._externally_changed_ids.discard(doc.doc_id)
            self._update_tab_title(doc)
        self._refresh_external_banner()
        self._refresh_header_meta()
        self._refresh_status_bar()
        self._sync_sidebar_notes()
        self._emit_dirty_count()
        return saved

    @staticmethod
    def _unique_autosave_path(folder: Path, title: str) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        candidate = folder / title
        if not candidate.exists():
            return candidate
        stem = Path(title).stem
        suffix = Path(title).suffix or ".md"
        idx = 1
        while True:
            alt = folder / f"{stem}_{idx}{suffix}"
            if not alt.exists():
                return alt
            idx += 1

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
        self._sync_workspace_state()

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
        """Close tab at ``index``, transitioning cleanly to Empty State when empty."""
        widget = self.tabs.widget(index)
        if not isinstance(widget, MarkdownTabPane):
            return True
        doc_id = str(widget.property("doc_id") or "")
        doc = self._doc_svc.get_document(doc_id)
        if doc is None:
            self.tabs.removeTab(index)
            self._sync_workspace_state()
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
        self._schedule_session_save()
        self._sync_workspace_state()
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
        self._sync_workspace_state()
        return doc

    def open_find(self, *, show_replace: bool = False) -> None:
        """Open inline Find / Replace bar prefilled with active selection."""
        editor = self.current_editor()
        if editor is None:
            return
        selected = editor.textCursor().selectedText().replace("\u2029", "\n")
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
        """Update workspace QSS, icons, sidebar, Find bar, editors, and previews."""
        self._settings.theme = theme_name
        self._apply_workspace_theme()
        self._apply_icons()
        self.sidebar.set_theme(theme_name)
        self.find_bar.set_theme(theme_name)
        self.export_toast.set_theme(theme_name)
        for pane in self._panes.values():
            pane.set_theme(theme_name)

    def apply_settings(self, settings: AppSettings) -> None:
        """Propagate updated NotepadSettings across all open editors and preview panes."""
        self._settings = settings
        np_cfg: NotepadSettings = settings.notepad
        self.auto_save_act.blockSignals(True)
        self.auto_save_act.setChecked(np_cfg.auto_save)
        self.auto_save_act.blockSignals(False)
        self._auto_save_timer.setInterval(np_cfg.auto_save_interval_seconds * 1000)
        if not np_cfg.auto_save:
            self._auto_save_timer.stop()
        self.status_bar.set_auto_save_state(
            np_cfg.auto_save,
            np_cfg.auto_save_interval_seconds,
        )
        self._zoom_percent = max(50, min(250, int(np_cfg.zoom_percent)))
        self.status_bar.set_zoom_percent(self._zoom_percent)
        self._line_spacing = round(max(1.0, min(2.0, float(np_cfg.line_spacing))), 2)
        self._sync_line_spacing_combo(self._line_spacing)
        self.format_toggle_btn.blockSignals(True)
        self.format_toggle_btn.setChecked(np_cfg.show_format_toolbar)
        self.format_toggle_btn.blockSignals(False)
        for pane in self._panes.values():
            pane.editor.apply_editor_preferences(
                font_family=np_cfg.font_family,
                font_size=np_cfg.font_size,
                tab_size=np_cfg.tab_size,
                word_wrap=np_cfg.word_wrap,
                show_line_numbers=np_cfg.show_line_numbers,
                auto_pair=np_cfg.auto_pair,
                line_spacing=self._line_spacing,
            )
            pane.set_large_file_limit(np_cfg.large_file_preview_limit_bytes)
            pane.set_zoom_percent(self._zoom_percent)
            pane.set_line_spacing(self._line_spacing)
        self._sync_markdown_toolbar()
        self.set_theme(settings.theme)

    def retranslate_ui(self) -> None:
        """Update header labels, Markdown tooltips, Empty State, status bar, and menus."""
        t = self._translator.t
        self.sidebar_toggle_btn.setToolTip(t("notepad.sidebar_tooltip"))
        self.new_btn.setText(t("notepad.new_btn"))
        self.new_btn.setToolTip(t("notepad.new_tooltip"))
        self.open_btn.setText(t("notepad.open_btn"))
        self.open_btn.setToolTip(t("notepad.open_tooltip"))
        self.save_btn.setText(t("notepad.save_btn"))
        self.save_btn.setToolTip(t("notepad.save_tooltip"))
        self.find_btn.setToolTip(t("notepad.find_tooltip"))
        self.compact_open_act.setText(t("notepad.open_btn"))
        self.compact_find_act.setText(t("notepad.find_btn"))
        self.compact_view_menu.setTitle(t("notepad.view_mode_menu"))
        self.compact_view_edit_act.setText(t("notepad.view_edit"))
        self.compact_view_split_act.setText(t("notepad.view_split"))
        self.paper_action.setText(t("platform.paper"))
        self.compact_view_preview_act.setText(t("notepad.view_preview"))
        self.md_line_spacing_combo.setToolTip(t("notepad.line_spacing_tooltip"))
        self.md_collapse_btn.setToolTip(t("notepad.format_collapse_tooltip"))
        self.format_toggle_btn.setToolTip(
            t(
                "notepad.format_collapse_tooltip"
                if self.format_toggle_btn.isChecked()
                else "notepad.format_expand_tooltip"
            )
        )
        self.more_btn.setText(t("notepad.more_btn"))
        self.more_btn.setToolTip(t("notepad.more_btn"))
        self.more_btn.setAccessibleName(t("notepad.more_btn"))

        self.save_as_act.setText(t("notepad.save_as_btn"))
        self.format_md_act.setText(t("notepad.format_md_menu"))
        self.auto_save_act.setText(t("notepad.auto_save_menu"))
        self.recent_sub_act.setText(t("notepad.recent_btn"))
        self.locate_folder_act.setText(t("notepad.locate_current_btn"))
        self.reveal_explorer_act.setText(t("notepad.open_explorer_btn"))
        self.export_html_act.setText(t("notepad.export_html"))
        self.export_pdf_act.setText(t("notepad.export_pdf"))

        self.copy_path_btn.setText(t("app.copy"))
        self.copy_path_btn.setToolTip(t("notepad.copy_path_tooltip"))
        self.locate_btn.setText(t("notepad.locate_short_btn"))
        self.locate_btn.setToolTip(t("notepad.locate_current_tooltip"))
        self.open_explorer_btn.setText(t("notepad.open_explorer_short_btn"))
        self.open_explorer_btn.setToolTip(t("notepad.open_explorer_tooltip"))

        self.md_bold_btn.setToolTip(t("notepad.md_bold"))
        self.md_italic_btn.setToolTip(t("notepad.md_italic"))
        self.md_strike_btn.setToolTip(t("notepad.md_strike"))
        self.md_code_btn.setToolTip(t("notepad.md_code"))
        self.md_code_block_btn.setToolTip(t("notepad.md_code_block"))
        self.md_quote_btn.setToolTip(t("notepad.md_quote"))
        self.md_bullet_btn.setToolTip(t("notepad.md_bullet"))
        self.md_num_btn.setToolTip(t("notepad.md_numbered"))
        self.md_task_btn.setToolTip(t("notepad.md_task"))
        self.md_indent_btn.setToolTip(t("notepad.md_indent"))
        self.md_outdent_btn.setToolTip(t("notepad.md_outdent"))
        self.md_link_btn.setToolTip(t("notepad.md_link"))
        self.md_table_btn.setToolTip(t("notepad.md_table"))
        self.md_format_btn.setText(t("notepad.md_format_btn"))
        self.md_format_btn.setToolTip(t("notepad.md_format_tooltip"))
        self.view_edit_btn.setText(t("notepad.view_edit"))
        self.view_split_btn.setText(t("notepad.view_split"))
        self.view_preview_btn.setText(t("notepad.view_preview"))
        self.reload_disk_btn.setText(t("notepad.reload_disk_btn"))
        self.keep_mine_btn.setText(t("notepad.keep_mine_btn"))

        self.empty_title_lbl.setText(t("notepad.empty_title"))
        self.empty_subtitle_lbl.setText(t("notepad.empty_subtitle"))
        self.empty_new_btn.setText(t("notepad.empty_new_btn"))
        self.empty_open_btn.setText(t("notepad.empty_open_btn"))
        self.empty_folder_btn.setText(t("notepad.empty_folder_btn"))
        self.empty_recent_heading_lbl.setText(t("notepad.empty_recent_heading"))
        self.empty_shortcuts_lbl.setText(t("notepad.empty_shortcuts_hint"))

        self._rebuild_recent_menu()
        self._refresh_external_banner()
        self._refresh_header_meta()
        self._refresh_status_bar()
        self._sync_sidebar_notes()
        self._apply_responsive_layout(force=True)

    def flush_session(self) -> None:
        """Immediately persist open tabs and drafts to local Notepad session store."""
        self._session_timer.stop()
        if not self._settings.notepad.restore_session:
            self._session_svc.clear()
            return
        self._trigger_saving_pulse()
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

    def format_current_document(self) -> bool:
        """Auto-format the active Markdown tab like VS Code (single Undo step)."""
        doc = self.current_document()
        editor = self.current_editor()
        if doc is None or editor is None or not doc.is_markdown:
            return False
        return editor.format_markdown_text()

    def _with_editor(self, fn: Callable[[PlainCodeEditor], object]) -> None:
        editor = self.current_editor()
        if editor is not None:
            fn(editor)

    def _bind_shortcut(self, seq: str, cb: Callable[[], object]) -> QShortcut:
        sc = QShortcut(QKeySequence(seq), self, cb)
        sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        return sc

    def _apply_workspace_theme(self) -> None:
        self.setStyleSheet(build_notepad_qss(self._settings.theme))
        repolish_widget(self.save_badge)
        repolish_widget(self.save_btn)

    def _apply_icons(self) -> None:
        theme = self._settings.theme
        palette = get_palette(theme)
        self.sidebar_toggle_btn.setIcon(themed_icon("folder", theme, size=16))
        self.new_btn.setIcon(themed_icon("file_plus", theme, on_accent=True, size=16))
        self.open_btn.setIcon(themed_icon("folder_open", theme, size=16))
        self.save_btn.setIcon(themed_icon("save", theme, size=16))
        self.find_btn.setIcon(themed_icon("search", theme, size=16))
        self.more_btn.setIcon(themed_icon("download", theme, size=16))
        self.md_task_btn.setIcon(themed_icon("task_check", theme, size=14))
        self.md_link_btn.setIcon(themed_icon("link", theme, size=14))
        self.md_table_btn.setIcon(themed_icon("table", theme, size=14))
        self.md_indent_btn.setIcon(themed_icon("indent", theme, size=14))
        self.md_outdent_btn.setIcon(themed_icon("outdent", theme, size=14))
        self.md_format_btn.setIcon(themed_icon("check", theme, size=14))
        self.md_collapse_btn.setIcon(themed_icon("chevron_up", theme, size=14))
        self.format_toggle_btn.setIcon(
            themed_icon(
                "chevron_up" if self.format_toggle_btn.isChecked() else "chevron_down",
                theme,
                size=13,
            )
        )
        self.location_icon_lbl.setPixmap(themed_icon("folder", theme, size=14).pixmap(14, 14))
        self.copy_path_btn.setIcon(themed_icon("copy", theme, size=13))
        self.locate_btn.setIcon(themed_icon("locate", theme, size=13))
        self.open_explorer_btn.setIcon(themed_icon("external_link", theme, size=13))

        for idx in range(self.tabs.count()):
            btn = self.tabs.tabBar().tabButton(idx, QTabBar.ButtonPosition.RightSide)
            if isinstance(btn, QPushButton):
                btn.setIcon(svg_icon("x", color=palette.text_primary, size=12))

        self.empty_icon_lbl.setPixmap(
            svg_icon("file_text", color=palette.accent, size=40).pixmap(40, 40)
        )
        self.empty_new_btn.setIcon(themed_icon("file_plus", theme, on_accent=True, size=15))
        self.empty_open_btn.setIcon(themed_icon("folder_open", theme, size=15))
        self.empty_folder_btn.setIcon(themed_icon("folder", theme, size=15))

    def _trigger_saving_pulse(self) -> None:
        self._saving_active = True
        self._saving_pulse_timer.start()
        self._refresh_header_meta()
        self._refresh_status_bar()

    def _finish_saving_pulse(self) -> None:
        self._saving_active = False
        self._refresh_header_meta()
        self._refresh_status_bar()

    def _sync_workspace_state(self) -> None:
        has_tabs = self.tabs.count() > 0
        was_empty = self.workspace_stack.currentWidget() is self.empty_state
        self.workspace_stack.setCurrentWidget(self.tabs if has_tabs else self.empty_state)
        if not has_tabs and not was_empty:
            fade_in_widget(self.empty_card, duration_ms=170)
        if not has_tabs:
            self.find_bar.close_bar()
            self.external_banner.hide()

        self._sync_markdown_toolbar()
        self._refresh_outline()
        self._refresh_header_meta()
        self._refresh_status_bar(force_stats=True)
        self._sync_sidebar_notes()
        self._emit_dirty_count()

    def _refresh_header_meta(self) -> None:
        t = self._translator.t
        doc = self.current_document()
        has_doc = doc is not None
        is_md = doc is not None and doc.is_markdown
        self.save_btn.setEnabled(has_doc)
        self.find_btn.setEnabled(has_doc)
        self.view_segment.setEnabled(is_md)
        self.format_toggle_btn.setVisible(is_md)
        self.save_as_act.setEnabled(has_doc)
        self.format_md_act.setEnabled(is_md)
        self.locate_folder_act.setEnabled(has_doc or self.sidebar.root_folder is not None)
        self.export_html_act.setEnabled(has_doc)
        self.export_pdf_act.setEnabled(has_doc)
        self.location_bar.setVisible(has_doc and self._responsive_tier != "compact")

        if doc is None:
            self.doc_title_lbl.setText(t("notepad.status_empty"))
            self.location_path_lbl.setText("")
            self.save_badge.setText("")
            self.save_badge.setProperty("saveState", "idle")
            self.save_btn.setProperty("dirty", "false")
            repolish_widget(self.save_badge)
            repolish_widget(self.save_btn)
            return

        if doc.file_path is not None:
            folder_str = str(doc.file_path.parent)
            self.location_path_lbl.setText(folder_str)
            self.location_path_lbl.setToolTip(str(doc.file_path))
            self.copy_path_btn.setEnabled(True)
        else:
            self.location_path_lbl.setText(t("notepad.draft_location_hint"))
            self.location_path_lbl.setToolTip(str(default_notepad_dir() / "sessions"))
            self.copy_path_btn.setEnabled(self.sidebar.root_folder is not None)

        self.doc_title_lbl.setText(doc.title)
        self.doc_title_lbl.setToolTip(str(doc.file_path) if doc.file_path else doc.title)
        if self._saving_active:
            self.save_badge.setText(t("notepad.status_saving"))
            self.save_badge.setProperty("saveState", "saving")
        elif doc.dirty:
            self.save_badge.setText(t("notepad.status_modified"))
            self.save_badge.setProperty("saveState", "dirty")
        else:
            self.save_badge.setText(t("notepad.status_saved"))
            self.save_badge.setProperty("saveState", "saved")
        self.save_btn.setProperty("dirty", "true" if doc.dirty else "false")
        repolish_widget(self.save_badge)
        repolish_widget(self.save_btn)

    def _sync_sidebar_notes(self) -> None:
        doc = self.current_document()
        self.sidebar.update_notes(
            self._doc_svc.list_documents(),
            doc.doc_id if doc is not None else None,
        )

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
            was_hidden = not self.external_banner.isVisible()
            self.external_lbl.setText(
                self._translator.t("notepad.external_changed_msg", name=doc.title)
            )
            self.external_banner.show()
            if was_hidden:
                fade_in_widget(self.external_banner, duration_ms=140)
        else:
            self.external_banner.hide()

    def _on_folder_opened(self, folder: object) -> None:
        if isinstance(folder, Path):
            self._settings.notepad.add_recent_folder(folder)
            self._settings_svc.save(self._settings)

    def _on_sidebar_open_file(self, path: object) -> None:
        if isinstance(path, Path):
            self.open_files([path])

    def _on_sidebar_item_renamed(self, old_path_obj: object, new_path_obj: object) -> None:
        if not isinstance(old_path_obj, Path) or not isinstance(new_path_obj, Path):
            return
        old_resolved = old_path_obj.resolve()
        new_resolved = new_path_obj.resolve()
        changed = False
        for doc in self._doc_svc.list_documents():
            if doc.file_path is None:
                continue
            cur = doc.file_path.resolve()
            if cur == old_resolved:
                updated = new_resolved
            elif cur.is_relative_to(old_resolved):
                updated = new_resolved / cur.relative_to(old_resolved)
            else:
                continue
            self._unwatch_path(cur)
            doc.file_path = updated
            doc.title = updated.name
            doc.is_markdown = is_markdown_path(updated)
            self._watch_path(updated)
            self._update_tab_title(doc)
            pane = self._panes.get(doc.doc_id)
            if pane is not None:
                pane.set_base_dir(updated.parent)
                pane.editor.set_markdown_mode(doc.is_markdown)
            changed = True
        if changed:
            self._refresh_header_meta()
            self._sync_markdown_toolbar()
            self._sync_sidebar_notes()
            self._schedule_session_save()

    def _on_sidebar_item_deleted(self, deleted_path_obj: object) -> None:
        if not isinstance(deleted_path_obj, Path):
            return
        deleted_resolved = deleted_path_obj.resolve()
        changed = False
        for doc in list(self._doc_svc.list_documents()):
            if doc.file_path is None:
                continue
            cur = doc.file_path.resolve()
            if cur != deleted_resolved and not cur.is_relative_to(deleted_resolved):
                continue
            changed = True
            self._unwatch_path(cur)
            if not doc.dirty:
                self._remove_tab_by_id(doc.doc_id, record_for_reopen=False)
            else:
                doc.file_path = None
                doc.disk_sha256 = ""
                doc.dirty = True
                self._update_tab_title(doc)
        if changed:
            self._sync_workspace_state()
            self._schedule_session_save()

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
            line_spacing=self._line_spacing,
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
            zoom_percent=self._zoom_percent,
            line_spacing=self._line_spacing,
            base_dir=base_dir,
            parent=self.tabs,
        )
        pane.setProperty("doc_id", doc.doc_id)

        self._panes[doc.doc_id] = pane
        self._editors[doc.doc_id] = editor
        idx = self.tabs.addTab(pane, self._format_tab_label(doc))
        close_btn = QPushButton(self.tabs.tabBar())
        close_btn.setObjectName("NpTabCloseBtn")
        close_btn.setIcon(
            svg_icon("x", color=get_palette(self._settings.theme).text_primary, size=12)
        )
        close_btn.setIconSize(QSize(12, 12))
        close_btn.setToolTip(self._translator.t("app.close"))
        close_btn.clicked.connect(partial(self._close_pane_widget, pane))
        self.tabs.tabBar().setTabButton(idx, QTabBar.ButtonPosition.RightSide, close_btn)
        if doc.file_path is not None:
            self.tabs.setTabToolTip(idx, str(doc.file_path))
            self._watch_path(doc.file_path)

        self.workspace_stack.setCurrentWidget(self.tabs)
        editor.textChanged.connect(partial(self._on_editor_text_changed, doc.doc_id))
        editor.cursor_coords_changed.connect(partial(self._on_editor_cursor_changed, doc.doc_id))
        editor.image_paste_requested.connect(partial(self._on_image_pasted, doc.doc_id))
        pane.zoom_delta_requested.connect(self._adjust_zoom)
        pane.local_file_link_clicked.connect(self._on_preview_local_link)
        return pane

    def _on_image_pasted(self, doc_id: str, image_obj: object) -> None:
        if not isinstance(image_obj, QImage) or image_obj.isNull():
            return
        doc = self._doc_svc.get_document(doc_id)
        if doc is None or not doc.is_markdown:
            return
        if doc.file_path is None:
            if not self.save_tab_as(doc_id, default_ext=".md"):
                return
            doc = self._doc_svc.get_document(doc_id)
            if doc is None or doc.file_path is None or not doc.is_markdown:
                return

        target_path, rel_posix = build_pasted_image_relpath(doc.file_path.parent)
        tmp_path = target_path.parent / f".{target_path.name}.{uuid.uuid4().hex}.tmp"
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        writer = QImageWriter(buf, QByteArray(b"PNG"))
        if not writer.write(image_obj):
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("notepad.image_paste_error"),
            )
            return
        png_bytes = buf.data().data()
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            with open(tmp_path, "wb") as fh:
                fh.write(png_bytes)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, target_path)
        except OSError:
            tmp_path.unlink(missing_ok=True)
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("notepad.image_paste_error"),
            )
            return

        editor = self._editors.get(doc_id)
        pane = self._panes.get(doc_id)
        if editor is not None:
            cursor = editor.textCursor()
            cursor.beginEditBlock()
            cursor.insertText(f"![]({rel_posix})")
            cursor.endEditBlock()
            editor.setTextCursor(cursor)
        if pane is not None:
            pane.set_base_dir(doc.file_path.parent)
            pane.refresh_preview_now()
        self.export_toast.show_export_success("notepad.image_pasted_toast", target_path)

    def _close_pane_widget(self, pane: MarkdownTabPane) -> None:
        idx = self.tabs.indexOf(pane)
        if idx >= 0:
            self.close_tab(idx)

    def _on_preview_local_link(self, target: object) -> None:
        if not isinstance(target, Path):
            return
        if is_supported_text_extension(target):
            self.open_files([target])
        elif target.is_dir():
            self.set_sidebar_visible(True)
            self.sidebar.set_root_folder(target)
        elif target.is_file():
            self._open_external_cb(target)

    def _remove_tab_by_id(self, doc_id: str, *, record_for_reopen: bool) -> None:
        doc = self._doc_svc.get_document(doc_id)
        if doc is not None and doc.file_path is not None:
            self._unwatch_path(doc.file_path)
        self._externally_changed_ids.discard(doc_id)
        self._cached_stats.pop(doc_id, None)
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
            self.workspace_stack.setCurrentWidget(self.tabs)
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
        return f"● {doc.title}" if doc.dirty else doc.title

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
        expanded = self.format_toggle_btn.isChecked()
        self.paper_action.setVisible(is_md)
        self.paper_action.setChecked(pane is not None and pane.paper_mode)
        show_ribbon = is_md and expanded
        self.md_toolbar_host.setVisible(show_ribbon)
        theme = self._settings.theme
        self.format_toggle_btn.setIcon(
            themed_icon("chevron_up" if expanded else "chevron_down", theme, size=13)
        )
        self.format_toggle_btn.setToolTip(
            self._translator.t(
                "notepad.format_collapse_tooltip" if expanded else "notepad.format_expand_tooltip"
            )
        )
        if pane is not None:
            mode = pane.view_mode
            self.view_edit_btn.setChecked(mode is ViewMode.EDIT)
            self.view_split_btn.setChecked(mode is ViewMode.SPLIT)
            self.view_preview_btn.setChecked(mode is ViewMode.PREVIEW)

    def set_format_toolbar_visible(self, visible: bool, *, persist: bool = True) -> None:
        """Expand or collapse the Quick Access Markdown ribbon and optionally persist choice."""
        shown = bool(visible)
        if self.format_toggle_btn.isChecked() != shown:
            self.format_toggle_btn.blockSignals(True)
            self.format_toggle_btn.setChecked(shown)
            self.format_toggle_btn.blockSignals(False)
        self._settings.notepad.show_format_toolbar = shown
        if persist:
            self._settings_svc.save(self._settings)
        self._sync_markdown_toolbar()

    @property
    def line_spacing(self) -> float:
        """Return active synchronized line spacing multiplier (1.0..2.0)."""
        return self._line_spacing

    def set_line_spacing(self, spacing: float, *, persist: bool = True) -> None:
        """Apply synchronized line spacing across all open Notepad editors and previews."""
        clamped = round(max(1.0, min(2.0, float(spacing))), 2)
        self._line_spacing = clamped
        self._sync_line_spacing_combo(clamped)
        for pane in self._panes.values():
            pane.set_line_spacing(clamped)
        self._settings.notepad.line_spacing = clamped
        if persist:
            self._settings_svc.save(self._settings)

    def _sync_line_spacing_combo(self, spacing: float) -> None:
        best_idx = 0
        best_diff = float("inf")
        for idx in range(self.md_line_spacing_combo.count()):
            data = self.md_line_spacing_combo.itemData(idx)
            val = float(data) if isinstance(data, (int, float)) else 1.6
            diff = abs(val - spacing)
            if diff < best_diff:
                best_diff = diff
                best_idx = idx
        self.md_line_spacing_combo.blockSignals(True)
        self.md_line_spacing_combo.setCurrentIndex(best_idx)
        self.md_line_spacing_combo.blockSignals(False)

    def _on_line_spacing_combo_changed(self, index: int) -> None:
        data = self.md_line_spacing_combo.itemData(index)
        if isinstance(data, (int, float)):
            self.set_line_spacing(float(data), persist=True)

    def showEvent(self, event: QShowEvent) -> None:
        """Apply responsive density immediately on first display."""
        super().showEvent(event)
        self._apply_responsive_layout(force=True)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Adapt header, status bar, gutter, and Split view smoothly down below 350x300."""
        super().resizeEvent(event)
        if self.isVisible():
            self._apply_responsive_layout()

    def _apply_responsive_layout(self, *, force: bool = False) -> None:
        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0:
            return
        if w >= 620 and h >= 340:
            tier = "normal"
        elif w >= 440 and h >= 320:
            tier = "medium"
        else:
            tier = "compact"

        is_compact = tier == "compact"
        is_medium = tier == "medium"
        t = self._translator.t

        if force or tier != self._responsive_tier:
            self._responsive_tier = tier
            if is_compact:
                self._header_row.setContentsMargins(6, 3, 6, 3)
                self._header_row.setSpacing(3)
                self.new_btn.setText("")
                self.open_btn.setText("")
                self.save_btn.setText("")
                self.more_btn.setText("")
                self.copy_path_btn.setText("")
                self.locate_btn.setText("")
                self.open_explorer_btn.setText("")
            elif is_medium:
                self._header_row.setContentsMargins(8, 5, 8, 5)
                self._header_row.setSpacing(4)
                self.new_btn.setText("")
                self.open_btn.setText("")
                self.save_btn.setText("")
                self.more_btn.setText("")
                self.copy_path_btn.setText("")
                self.locate_btn.setText("")
                self.open_explorer_btn.setText("")
            else:
                self._header_row.setContentsMargins(12, 6, 12, 6)
                self._header_row.setSpacing(6)
                self.new_btn.setText(t("notepad.new_btn"))
                self.open_btn.setText(t("notepad.open_btn"))
                self.save_btn.setText(t("notepad.save_btn"))
                self.more_btn.setText(t("notepad.more_btn"))
                self.copy_path_btn.setText(t("app.copy"))
                self.locate_btn.setText(t("notepad.locate_short_btn"))
                self.open_explorer_btn.setText(t("notepad.open_explorer_short_btn"))

            self._header_vsep.setVisible(not is_compact)
            self.open_btn.setVisible(not is_compact)
            self.find_btn.setVisible(not is_compact)
            self.doc_title_lbl.setVisible(not is_compact)
            self.save_badge.setVisible(tier == "normal")
            self.view_segment.setVisible(not is_compact)
            for act in (
                self.compact_open_act,
                self.compact_find_act,
                self.compact_view_sub_act,
                self._compact_menu_sep,
            ):
                act.setVisible(is_compact)

            has_doc = self.current_document() is not None
            self.location_bar.setVisible(has_doc and not is_compact)
            self.status_bar.set_responsive_tier(tier)

        # Fine-grained micro-thresholds for sub-350x300 windows
        self.status_bar.setVisible(w >= 360 and h >= 300)
        if w < 420 and self.sidebar.isVisible():
            self.set_sidebar_visible(False)

        if is_compact:
            for doc_id, pane in self._panes.items():
                if pane.view_mode is ViewMode.SPLIT:
                    self._auto_collapsed_split_ids.add(doc_id)
                    pane.set_view_mode(ViewMode.EDIT)
        elif self._auto_collapsed_split_ids:
            restore_ids = list(self._auto_collapsed_split_ids)
            self._auto_collapsed_split_ids.clear()
            for doc_id in restore_ids:
                restored_pane = self._panes.get(doc_id)
                if restored_pane is not None and restored_pane.view_mode is ViewMode.EDIT:
                    restored_pane.set_view_mode(ViewMode.SPLIT)
            self._sync_markdown_toolbar()

        hide_gutter = w < 340
        for editor in self._editors.values():
            editor.set_compact_padding(is_compact)
            editor.set_compact_gutter_hidden(hide_gutter)

    def _refresh_outline(self) -> None:
        doc = self.current_document()
        if doc is None or not doc.is_markdown:
            self.sidebar.update_outline([])
            return
        headings = extract_markdown_headings(doc.content)
        self.sidebar.update_outline(headings)

    def _rebuild_recent_menu(self) -> None:
        self.recent_menu.clear()
        while self._empty_recent_layout.count():
            item = self._empty_recent_layout.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.deleteLater()

        recent = self._settings.notepad.recent_files
        self.empty_recent_heading_lbl.setVisible(bool(recent))
        self.empty_recent_host.setVisible(bool(recent))
        if not recent:
            empty_act = self.recent_menu.addAction(self._translator.t("notepad.recent_empty"))
            empty_act.setEnabled(False)
            return

        for idx, raw_path in enumerate(recent):
            path = Path(raw_path)
            act = self.recent_menu.addAction(f"{path.name}  —  {path.parent}")
            act.triggered.connect(partial(self.open_files, [path]))
            if idx < 4:
                btn = QPushButton(f"{path.name}   ·   {path.parent.name}", self.empty_recent_host)
                btn.setObjectName("NpGhostBtn")
                btn.setToolTip(str(path))
                btn.clicked.connect(partial(self.open_files, [path]))
                self._empty_recent_layout.addWidget(btn)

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
            self._refresh_header_meta()
            if doc_id not in self._cached_stats:
                self._refresh_status_bar(force_stats=True)
            else:
                self.status_bar.update_quick(
                    line=doc.cursor_line,
                    col=doc.cursor_col,
                    dirty=doc.dirty,
                    saving=self._saving_active,
                )
                self._stats_timer.start()
            self._outline_timer.start()
            if self.find_bar.isVisible():
                self._run_find(self.find_bar.current_query(), preserve_index=self._match_idx)
        active_doc = self.current_document()
        active_id = active_doc.doc_id if active_doc is not None else None
        if not self.sidebar.update_single_note(doc, active_id):
            self._sync_sidebar_notes()
        self._schedule_session_save()
        self._schedule_auto_save()
        self._emit_dirty_count()

    def _on_editor_cursor_changed(self, doc_id: str, line: int, col: int) -> None:
        doc = self._doc_svc.get_document(doc_id)
        if doc is not None:
            doc.cursor_line = line
            doc.cursor_col = col
        if self._editors.get(doc_id) is self.current_editor():
            self.status_bar.update_cursor(line, col)

    def _on_active_tab_changed(self, _index: int) -> None:
        self._sync_workspace_state()
        self._refresh_external_banner()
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
        self._sync_sidebar_notes()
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
        self._refresh_header_meta()
        self._refresh_status_bar()
        self._sync_sidebar_notes()
        self._schedule_session_save()
        self._schedule_auto_save()
        self._emit_dirty_count()

    def _on_eol_toggled(self) -> None:
        doc = self.current_document()
        if doc is None:
            return
        next_eol = LineEnding.LF if doc.line_ending is LineEnding.CRLF else LineEnding.CRLF
        self._doc_svc.set_line_ending(doc.doc_id, next_eol)
        self._update_tab_title(doc)
        self._refresh_header_meta()
        self._refresh_status_bar()
        self._sync_sidebar_notes()
        self._schedule_session_save()
        self._schedule_auto_save()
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

    @property
    def zoom_percent(self) -> int:
        """Return active synchronized zoom percentage across Notepad editors and previews."""
        return self._zoom_percent

    def set_zoom_percent(self, percent: int, *, persist: bool = True) -> None:
        """Apply synchronized zoom (50%..250%) to all tabs, preview panes, and status bar."""
        clamped = max(50, min(250, int(percent)))
        self._zoom_percent = clamped
        self.status_bar.set_zoom_percent(clamped)
        for pane in self._panes.values():
            pane.set_zoom_percent(clamped)
        self._settings.notepad.zoom_percent = clamped
        if persist:
            self._zoom_save_timer.start()

    def _persist_zoom_setting(self) -> None:
        self._settings_svc.save(self._settings)

    def _adjust_zoom(self, delta: int) -> None:
        step = delta * 10 if abs(delta) <= 3 else delta
        self.set_zoom_percent(self._zoom_percent + step)

    def _reset_zoom(self) -> None:
        self.set_zoom_percent(100)

    def _recompute_active_stats(self) -> None:
        self._refresh_status_bar(force_stats=True)

    def _refresh_status_bar(self, *, force_stats: bool = False) -> None:
        doc = self.current_document()
        if doc is None:
            self.status_bar.set_empty_state()
            return
        stats = self._cached_stats.get(doc.doc_id)
        if force_stats or stats is None:
            stats = compute_document_stats(doc.content)
            self._cached_stats[doc.doc_id] = stats
        self.status_bar.update_state(
            line=doc.cursor_line,
            col=doc.cursor_col,
            stats=stats,
            encoding=doc.encoding,
            line_ending=doc.line_ending,
            dirty=doc.dirty,
            saving=self._saving_active,
        )

    def _schedule_session_save(self) -> None:
        if self._settings.notepad.restore_session:
            self._session_timer.start()

    def _schedule_auto_save(self) -> None:
        if self._settings.notepad.auto_save:
            self._auto_save_timer.start(self._settings.notepad.auto_save_interval_seconds * 1000)

    def _emit_dirty_count(self) -> None:
        count = self.dirty_count()
        if count != self._last_dirty_count:
            self._last_dirty_count = count
            self.dirty_count_changed.emit(count)
