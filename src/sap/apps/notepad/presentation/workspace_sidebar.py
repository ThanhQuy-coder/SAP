"""Collapsible Notion/Apple-Notes-inspired Sidebar: Notes, Files, Outline, Search."""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from PySide6.QtCore import (
    QModelIndex,
    QPersistentModelIndex,
    QRect,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sap.apps.notepad.application import WorkspaceService
from sap.apps.notepad.core import (
    DocumentStorageError,
    FindQuery,
    InvalidSearchRegexError,
    NotepadDocument,
    WorkspaceFileNode,
    WorkspaceSearchMatch,
    is_supported_text_extension,
    validate_workspace_query,
)
from sap.presentation.components import open_with_default_app
from sap.presentation.i18n import Translator
from sap.presentation.themes import get_palette, themed_icon
from sap.presentation.workers import WorkerRunnable, run_in_background

_ROLE_DOC_ID = Qt.ItemDataRole.UserRole
_ROLE_SNIPPET = Qt.ItemDataRole.UserRole + 1
_ROLE_BADGE = Qt.ItemDataRole.UserRole + 2
_ROLE_DIRTY = Qt.ItemDataRole.UserRole + 3


class _NoteCardDelegate(QStyledItemDelegate):
    """Paints calm two-line Apple Notes / Notion cards inside NpNotesList."""

    def __init__(self, theme_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme_name = theme_name

    def set_theme(self, theme_name: str) -> None:
        self._theme_name = theme_name

    def sizeHint(
        self,
        _option: QStyleOptionViewItem,
        _index: QModelIndex | QPersistentModelIndex,
    ) -> QSize:
        return QSize(180, 62)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p = get_palette(self._theme_name)
        is_dark = p.name == "dark"

        rect = option.rect.adjusted(4, 3, -4, -3)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)

        if selected:
            bg = QColor(p.accent)
            bg.setAlpha(38 if is_dark else 26)
            painter.setBrush(bg)
            border_c = QColor(p.accent)
            border_c.setAlpha(140)
            painter.setPen(border_c)
            painter.drawRoundedRect(rect, 8, 8)
            bar_rect = QRect(rect.left() + 1, rect.top() + 10, 3, rect.height() - 20)
            painter.fillRect(bar_rect, QColor(p.accent))
        elif hovered:
            bg = QColor(p.bg_elevated)
            painter.setBrush(bg)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect, 8, 8)

        title = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        snippet = str(index.data(_ROLE_SNIPPET) or "")
        ext_badge = str(index.data(_ROLE_BADGE) or "MD")
        is_dirty = bool(index.data(_ROLE_DIRTY))

        inner = rect.adjusted(12, 8, -10, -8)

        # Right-side type tag pill + dirty indicator dot
        badge_font = QFont(option.font)
        badge_font.setPointSize(max(8, option.font.pointSize() - 2))
        badge_font.setWeight(QFont.Weight.DemiBold)
        badge_fm = QFontMetrics(badge_font)
        badge_w = max(26, badge_fm.horizontalAdvance(ext_badge) + 10)
        badge_rect = QRect(inner.right() - badge_w, inner.top() + 1, badge_w, 18)

        pill_bg = QColor(p.bg_elevated if not selected else p.bg_primary)
        painter.setBrush(pill_bg)
        painter.setPen(QColor(p.border))
        painter.drawRoundedRect(badge_rect, 5, 5)
        painter.setFont(badge_font)
        painter.setPen(QColor(p.text_muted))
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, ext_badge)

        title_right_limit = badge_rect.left() - 8
        if is_dirty:
            dot_x = badge_rect.left() - 12
            dot_y = inner.top() + 7
            painter.setBrush(QColor(p.warning))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(dot_x, dot_y, 6, 6)
            title_right_limit = dot_x - 6

        # Title line
        title_font = QFont(option.font)
        title_font.setWeight(QFont.Weight.DemiBold)
        title_fm = QFontMetrics(title_font)
        title_rect = QRect(inner.left(), inner.top(), max(20, title_right_limit - inner.left()), 20)
        elided_title = title_fm.elidedText(title, Qt.TextElideMode.ElideRight, title_rect.width())
        painter.setFont(title_font)
        painter.setPen(QColor(p.text_primary))
        painter.drawText(
            title_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            elided_title,
        )

        # Subtitle / snippet line
        snip_font = QFont(option.font)
        snip_font.setPointSize(max(8, option.font.pointSize() - 1))
        snip_fm = QFontMetrics(snip_font)
        snip_rect = QRect(inner.left(), inner.top() + 23, inner.width(), 18)
        elided_snip = snip_fm.elidedText(snippet, Qt.TextElideMode.ElideRight, snip_rect.width())
        painter.setFont(snip_font)
        painter.setPen(QColor(p.text_muted))
        painter.drawText(
            snip_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            elided_snip,
        )
        painter.restore()


class WorkspaceSidebar(QWidget):
    """Left workspace panel hosting Note Cards, Folder Tree, Outline, and Find in Files."""

    note_selected = Signal(str)  # doc_id
    file_open_requested = Signal(object)  # Path
    heading_jump_requested = Signal(int)  # 1-based line
    search_match_selected = Signal(object, int, int)  # Path, line, col
    folder_opened = Signal(object)  # Path
    locate_current_requested = Signal()
    open_folder_explorer_requested = Signal(object)  # Path | None
    external_file_open_requested = Signal(object)  # Path
    item_renamed = Signal(object, object)  # old Path, new Path
    item_deleted = Signal(object)  # Path

    def __init__(
        self,
        translator: Translator,
        workspace_service: WorkspaceService,
        *,
        theme_name: str = "dark",
        open_external_cb: Callable[[Path], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("WorkspaceSidebar")
        self._translator = translator
        self._ws_svc = workspace_service
        self._theme_name = theme_name
        self._open_external_cb: Callable[[Path], bool] = open_external_cb or open_with_default_app
        self._tree_renaming = False
        self._tree_dirty = False
        self._root_folder: Path | None = None
        self._search_cancel: threading.Event | None = None
        self._search_gen = 0
        self._search_worker: WorkerRunnable | None = None
        self._cached_docs: list[NotepadDocument] = []
        self._active_doc_id: str | None = None

        self.setMinimumWidth(140)
        self.setMaximumWidth(390)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.tabs = QTabWidget(self)
        self.tabs.setObjectName("SidebarTabs")
        root.addWidget(self.tabs)

        # Tab 0: Quick Notes Card List (Apple Notes / Notion style)
        self.notes_tab = QWidget(self.tabs)
        n_layout = QVBoxLayout(self.notes_tab)
        n_layout.setContentsMargins(8, 10, 8, 8)
        n_layout.setSpacing(8)

        self.notes_search_edit = QLineEdit(self.notes_tab)
        self.notes_search_edit.setObjectName("NpSearchInput")
        self.notes_search_edit.setClearButtonEnabled(True)
        n_layout.addWidget(self.notes_search_edit)

        chip_row = QHBoxLayout()
        chip_row.setSpacing(6)
        self._filter_group = QButtonGroup(self.notes_tab)
        self._filter_group.setExclusive(True)
        self.filter_all_btn = QPushButton(self.notes_tab)
        self.filter_md_btn = QPushButton(self.notes_tab)
        self.filter_dirty_btn = QPushButton(self.notes_tab)
        for btn in (self.filter_all_btn, self.filter_md_btn, self.filter_dirty_btn):
            btn.setObjectName("FilterChipBtn")
            btn.setCheckable(True)
            self._filter_group.addButton(btn)
            chip_row.addWidget(btn)
        self.filter_all_btn.setChecked(True)
        chip_row.addStretch()
        n_layout.addLayout(chip_row)

        self.notes_empty_lbl = QLabel(self.notes_tab)
        self.notes_empty_lbl.setObjectName("MutedLabel")
        self.notes_empty_lbl.setWordWrap(True)
        self.notes_empty_lbl.hide()
        n_layout.addWidget(self.notes_empty_lbl)

        self.notes_list = QListWidget(self.notes_tab)
        self.notes_list.setObjectName("NpNotesList")
        self.notes_list.setMouseTracking(True)
        self._note_delegate = _NoteCardDelegate(theme_name, self.notes_list)
        self.notes_list.setItemDelegate(self._note_delegate)
        n_layout.addWidget(self.notes_list, stretch=1)
        self.tabs.addTab(self.notes_tab, "")

        # Tab 1: Files Explorer
        self.files_tab = QWidget(self.tabs)
        f_layout = QVBoxLayout(self.files_tab)
        f_layout.setContentsMargins(8, 10, 8, 8)
        f_layout.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setSpacing(4)
        self.up_folder_btn = QPushButton(self.files_tab)
        self.up_folder_btn.setObjectName("NpGhostBtn")
        self.up_folder_btn.setIconSize(QSize(14, 14))
        self.open_folder_btn = QPushButton(self.files_tab)
        self.open_folder_btn.setObjectName("NpGhostBtn")
        self.open_folder_btn.setIconSize(QSize(14, 14))
        self.locate_current_btn = QPushButton(self.files_tab)
        self.locate_current_btn.setObjectName("NpGhostBtn")
        self.locate_current_btn.setIconSize(QSize(14, 14))
        self.open_explorer_dir_btn = QPushButton(self.files_tab)
        self.open_explorer_dir_btn.setObjectName("NpGhostBtn")
        self.open_explorer_dir_btn.setIconSize(QSize(14, 14))
        self.refresh_tree_btn = QPushButton(self.files_tab)
        self.refresh_tree_btn.setObjectName("NpGhostBtn")
        self.refresh_tree_btn.setIconSize(QSize(14, 14))
        top_row.addWidget(self.up_folder_btn)
        top_row.addWidget(self.open_folder_btn, stretch=1)
        top_row.addWidget(self.locate_current_btn)
        top_row.addWidget(self.open_explorer_dir_btn)
        top_row.addWidget(self.refresh_tree_btn)
        f_layout.addLayout(top_row)

        path_row = QHBoxLayout()
        path_row.setSpacing(4)
        self.folder_path_edit = QLineEdit(self.files_tab)
        self.folder_path_edit.setObjectName("NpSearchInput")
        self.folder_path_edit.setClearButtonEnabled(True)
        self.go_folder_btn = QPushButton(self.files_tab)
        self.go_folder_btn.setObjectName("FilterChipBtn")
        path_row.addWidget(self.folder_path_edit, stretch=1)
        path_row.addWidget(self.go_folder_btn)
        f_layout.addLayout(path_row)

        ops_row = QHBoxLayout()
        ops_row.setSpacing(4)
        self.new_file_btn = QPushButton(self.files_tab)
        self.new_folder_btn = QPushButton(self.files_tab)
        self.rename_btn = QPushButton(self.files_tab)
        self.delete_btn = QPushButton(self.files_tab)
        for btn in (self.new_file_btn, self.new_folder_btn, self.rename_btn, self.delete_btn):
            btn.setObjectName("FilterChipBtn")
            ops_row.addWidget(btn)
        f_layout.addLayout(ops_row)

        self.tree_filter_edit = QLineEdit(self.files_tab)
        self.tree_filter_edit.setObjectName("NpSearchInput")
        self.tree_filter_edit.setClearButtonEnabled(True)
        f_layout.addWidget(self.tree_filter_edit)

        self.folder_lbl = QLabel(self.files_tab)
        self.folder_lbl.setObjectName("MutedLabel")
        self.folder_lbl.setWordWrap(True)
        f_layout.addWidget(self.folder_lbl)

        self.file_tree = QTreeWidget(self.files_tab)
        self.file_tree.setObjectName("NpFileTree")
        self.file_tree.setHeaderHidden(True)
        self.file_tree.setIconSize(QSize(15, 15))
        self.file_tree.setExpandsOnDoubleClick(False)
        self.file_tree.setEditTriggers(QTreeWidget.EditTrigger.NoEditTriggers)
        f_layout.addWidget(self.file_tree, stretch=1)
        self.tabs.addTab(self.files_tab, "")

        # Tab 2: Heading Outline
        self.outline_tab = QWidget(self.tabs)
        o_layout = QVBoxLayout(self.outline_tab)
        o_layout.setContentsMargins(8, 10, 8, 8)
        o_layout.setSpacing(6)
        self.outline_empty_lbl = QLabel(self.outline_tab)
        self.outline_empty_lbl.setObjectName("MutedLabel")
        self.outline_empty_lbl.setWordWrap(True)
        self.outline_list = QListWidget(self.outline_tab)
        self.outline_list.setObjectName("NpOutlineList")
        o_layout.addWidget(self.outline_empty_lbl)
        o_layout.addWidget(self.outline_list, stretch=1)
        self.tabs.addTab(self.outline_tab, "")

        # Tab 3: Find in Files
        self.search_tab = QWidget(self.tabs)
        s_layout = QVBoxLayout(self.search_tab)
        s_layout.setContentsMargins(8, 10, 8, 8)
        s_layout.setSpacing(6)

        search_row = QHBoxLayout()
        search_row.setSpacing(4)
        self.find_files_edit = QLineEdit(self.search_tab)
        self.find_files_edit.setObjectName("NpSearchInput")
        self.ff_case_btn = QPushButton("Aa", self.search_tab)
        self.ff_regex_btn = QPushButton(".*", self.search_tab)
        for btn in (self.ff_case_btn, self.ff_regex_btn):
            btn.setObjectName("FilterChipBtn")
            btn.setCheckable(True)
            btn.setFixedWidth(30)
        search_row.addWidget(self.find_files_edit, stretch=1)
        search_row.addWidget(self.ff_case_btn)
        search_row.addWidget(self.ff_regex_btn)
        s_layout.addLayout(search_row)

        self.run_find_files_btn = QPushButton(self.search_tab)
        self.run_find_files_btn.setObjectName("NpPrimaryPill")
        s_layout.addWidget(self.run_find_files_btn)

        self.find_files_status_lbl = QLabel(self.search_tab)
        self.find_files_status_lbl.setObjectName("MutedLabel")
        s_layout.addWidget(self.find_files_status_lbl)

        self.search_results_list = QListWidget(self.search_tab)
        self.search_results_list.setObjectName("NpSearchList")
        s_layout.addWidget(self.search_results_list, stretch=1)
        self.tabs.addTab(self.search_tab, "")

        # Wiring
        self.notes_search_edit.textChanged.connect(lambda _txt: self._rebuild_notes_list())
        self.filter_all_btn.toggled.connect(lambda _c: self._rebuild_notes_list())
        self.filter_md_btn.toggled.connect(lambda _c: self._rebuild_notes_list())
        self.filter_dirty_btn.toggled.connect(lambda _c: self._rebuild_notes_list())
        self.notes_list.itemClicked.connect(self._on_note_item_activated)
        self.notes_list.itemActivated.connect(self._on_note_item_activated)

        self.tree_filter_edit.textChanged.connect(self._apply_tree_filter)
        self.up_folder_btn.clicked.connect(self.navigate_up_folder)
        self.open_folder_btn.clicked.connect(self.prompt_open_folder)
        self.locate_current_btn.clicked.connect(self.locate_current_requested.emit)
        self.open_explorer_dir_btn.clicked.connect(
            lambda: self.open_folder_explorer_requested.emit(self._root_folder)
        )
        self.folder_path_edit.returnPressed.connect(self._on_jump_to_folder_path)
        self.go_folder_btn.clicked.connect(self._on_jump_to_folder_path)
        self.refresh_tree_btn.clicked.connect(self.refresh_tree)
        self.new_file_btn.clicked.connect(self._on_new_file)
        self.new_folder_btn.clicked.connect(self._on_new_folder)
        self.rename_btn.clicked.connect(self.rename_selected_inline)
        self.delete_btn.clicked.connect(self.delete_selected)
        self.file_tree.itemActivated.connect(self._on_tree_item_activated)
        self.file_tree.itemClicked.connect(self._on_tree_item_clicked)
        self.file_tree.itemChanged.connect(self._on_tree_item_changed)

        self._sc_f2 = QShortcut(QKeySequence(Qt.Key.Key_F2), self.file_tree)
        self._sc_f2.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_f2.activated.connect(self.rename_selected_inline)
        self._sc_delete = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.file_tree)
        self._sc_delete.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_delete.activated.connect(self.delete_selected)
        self._sc_up_folder = QShortcut(QKeySequence("Alt+Up"), self.files_tab)
        self._sc_up_folder.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_up_folder.activated.connect(self.navigate_up_folder)

        self.outline_list.itemActivated.connect(self._on_outline_clicked)
        self.outline_list.itemClicked.connect(self._on_outline_clicked)

        self.find_files_edit.returnPressed.connect(self.run_find_in_files)
        self.run_find_files_btn.clicked.connect(self.run_find_in_files)
        self.search_results_list.itemActivated.connect(self._on_search_result_activated)
        self.search_results_list.itemClicked.connect(self._on_search_result_activated)

        self.tabs.currentChanged.connect(self._on_sidebar_tab_changed)
        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        self._apply_icons()
        self._sync_up_folder_state()

    @property
    def root_folder(self) -> Path | None:
        """Return currently opened workspace folder path, if any."""
        return self._root_folder

    def _sync_up_folder_state(self) -> None:
        can_up = (
            self._root_folder is not None
            and self._root_folder.parent != self._root_folder
            and self._root_folder.parent.is_dir()
        )
        self.up_folder_btn.setEnabled(can_up)

    def navigate_up_folder(self) -> bool:
        """Navigate the Sidebar File Explorer one directory level upward cleanly."""
        if self._root_folder is None:
            return False
        parent_dir = self._root_folder.parent
        if parent_dir == self._root_folder or not parent_dir.is_dir():
            self._sync_up_folder_state()
            return False
        previous_dir = self._root_folder
        self.set_root_folder(parent_dir)
        self.tabs.setCurrentWidget(self.files_tab)
        self.select_path_in_tree(previous_dir)
        return True

    def set_theme(self, theme_name: str) -> None:
        """Refresh sidebar icons and note cards on Dark/Light toggle without disk rescan."""
        self._theme_name = theme_name
        self._note_delegate.set_theme(theme_name)
        self.notes_list.viewport().update()
        self._apply_icons()
        self._refresh_tree_icons(self.file_tree.invisibleRootItem())

    def _refresh_tree_icons(self, parent_item: QTreeWidgetItem) -> None:
        theme = self._theme_name
        for idx in range(parent_item.childCount()):
            child = parent_item.child(idx)
            if child is None:
                continue
            raw_path = child.data(0, Qt.ItemDataRole.UserRole)
            is_dir = bool(child.data(0, Qt.ItemDataRole.UserRole + 1))
            if is_dir:
                icon_key = "folder"
            elif raw_path and is_supported_text_extension(Path(str(raw_path))):
                icon_key = "file_text"
            else:
                icon_key = "external_link"
            child.setIcon(0, themed_icon(icon_key, theme, size=14))
            if child.childCount() > 0:
                self._refresh_tree_icons(child)

    def _on_sidebar_tab_changed(self, _index: int) -> None:
        if self.tabs.currentWidget() is self.files_tab:
            self.ensure_tree_loaded()

    def ensure_tree_loaded(self) -> None:
        """Execute a deferred folder scan when the user accesses the Files tree."""
        if self._tree_dirty:
            self.refresh_tree()

    def update_single_note(self, doc: NotepadDocument, active_doc_id: str | None) -> bool:
        """Update one existing note card in O(1) without rebuilding the entire list."""
        for idx, cached in enumerate(self._cached_docs):
            if cached.doc_id == doc.doc_id:
                self._cached_docs[idx] = doc
                break
        else:
            return False

        self._active_doc_id = active_doc_id
        query = self.notes_search_edit.text().strip()
        if query or self.filter_md_btn.isChecked() or self.filter_dirty_btn.isChecked():
            return False

        target_item: QListWidgetItem | None = None
        target_row = -1
        for row in range(self.notes_list.count()):
            item = self.notes_list.item(row)
            if item is not None and item.data(_ROLE_DOC_ID) == doc.doc_id:
                target_item = item
                target_row = row
                break
        if target_item is None:
            return False

        empty_fallback = self._translator.t("notepad.notes_untitled_preview")
        snippet = self._extract_snippet(doc.content) or empty_fallback
        ext_badge = (
            doc.file_path.suffix.lstrip(".").upper()
            if doc.file_path and doc.file_path.suffix
            else ("MD" if doc.is_markdown else "TXT")
        )
        target_item.setText(doc.title)
        target_item.setData(_ROLE_SNIPPET, snippet)
        target_item.setData(_ROLE_BADGE, ext_badge[:4])
        target_item.setData(_ROLE_DIRTY, doc.dirty)
        if doc.file_path is not None:
            target_item.setToolTip(str(doc.file_path))
        if doc.doc_id == active_doc_id and target_row >= 0:
            self.notes_list.blockSignals(True)
            self.notes_list.setCurrentRow(target_row)
            self.notes_list.blockSignals(False)
        self.notes_list.viewport().update()
        return True

    def update_notes(
        self,
        docs: Sequence[NotepadDocument],
        active_doc_id: str | None,
    ) -> None:
        """Synchronize the open notes card list cleanly without stealing focus."""
        self._cached_docs = list(docs)
        self._active_doc_id = active_doc_id
        self._rebuild_notes_list()

    def prompt_open_folder(self) -> None:
        """Ask user for a local directory to mount in the Folder Tree."""
        start = str(self._root_folder) if self._root_folder else ""
        selected = QFileDialog.getExistingDirectory(
            self,
            self._translator.t("notepad.open_folder_btn"),
            start,
        )
        if selected:
            self.set_root_folder(Path(selected))
            self.tabs.setCurrentWidget(self.files_tab)

    def set_root_folder(self, folder: Path, *, defer_scan: bool = False) -> None:
        """Load ``folder`` into the workspace file explorer."""
        if not folder.is_dir():
            return
        self._root_folder = folder.resolve()
        full_path = str(self._root_folder)
        self.folder_lbl.setText(full_path)
        self.folder_lbl.setToolTip(full_path)
        self.folder_path_edit.setText(full_path)
        self._sync_up_folder_state()
        if defer_scan and self.tabs.currentWidget() is not self.files_tab:
            self._tree_dirty = True
        else:
            self.refresh_tree()
        self.folder_opened.emit(self._root_folder)

    def select_path_in_tree(self, target_path: Path) -> bool:
        """Select and scroll to ``target_path`` inside the workspace file tree if present."""
        self.ensure_tree_loaded()
        resolved = target_path.resolve()
        root_item = self.file_tree.invisibleRootItem()
        found = self._find_tree_item(root_item, resolved)
        if found is None:
            return False
        parent = found.parent()
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        self.file_tree.setCurrentItem(found)
        self.file_tree.scrollToItem(found)
        return True

    def _find_tree_item(self, parent: QTreeWidgetItem, target: Path) -> QTreeWidgetItem | None:
        for idx in range(parent.childCount()):
            child = parent.child(idx)
            if child is None:
                continue
            raw = child.data(0, Qt.ItemDataRole.UserRole)
            if raw and Path(str(raw)).resolve() == target:
                return child
            nested = self._find_tree_item(child, target)
            if nested is not None:
                return nested
        return None

    def _on_jump_to_folder_path(self) -> None:
        raw = self.folder_path_edit.text().strip().strip('"')
        if not raw:
            return
        candidate = Path(raw).expanduser()
        if candidate.is_file():
            target_file = candidate.resolve()
            self.set_root_folder(target_file.parent)
            self.tabs.setCurrentWidget(self.files_tab)
            self.select_path_in_tree(target_file)
            self.file_open_requested.emit(target_file)
            return
        if candidate.is_dir():
            self.set_root_folder(candidate)
            self.tabs.setCurrentWidget(self.files_tab)
            return
        QMessageBox.warning(
            self,
            self._translator.t("errors.title"),
            self._translator.t("notepad.folder_not_found", path=raw),
        )

    def refresh_tree(self) -> None:
        """Rescan the active workspace folder and rebuild QTreeWidget items."""
        self._tree_dirty = False
        self.file_tree.blockSignals(True)
        try:
            self.file_tree.clear()
            self._sync_up_folder_state()
            if self._root_folder is None or not self._root_folder.is_dir():
                return
            nodes = self._ws_svc.load_tree(self._root_folder)
            self._populate_tree(self.file_tree.invisibleRootItem(), nodes)
            self._apply_tree_filter(self.tree_filter_edit.text())
        finally:
            self.file_tree.blockSignals(False)

    def update_outline(self, headings: list[tuple[int, int, str]]) -> None:
        """Populate Outline list from ``(line_1based, level, title)`` tuples."""
        p = get_palette(self._theme_name)
        self.outline_list.clear()
        self.outline_empty_lbl.setVisible(len(headings) == 0)
        for line_no, level, title in headings:
            indent = "  " * max(0, level - 1)
            item = QListWidgetItem(f"{indent}H{level} · {title}", self.outline_list)
            item.setData(Qt.ItemDataRole.UserRole, line_no)
            item.setToolTip(f"Ln {line_no}")
            if level == 1:
                f = item.font()
                f.setWeight(QFont.Weight.Bold)
                item.setFont(f)
            elif level >= 3:
                item.setForeground(QColor(p.text_muted))

    def focus_find_in_files(self) -> None:
        """Switch sidebar to Find in Files tab and focus the query input."""
        self.tabs.setCurrentWidget(self.search_tab)
        self.find_files_edit.setFocus()
        self.find_files_edit.selectAll()

    def run_find_in_files(self) -> None:
        """Execute non-blocking Find in Files on QThreadPool with cancellation."""
        if self._root_folder is None or not self._root_folder.is_dir():
            return
        pattern = self.find_files_edit.text()
        if not pattern:
            self.search_results_list.clear()
            self.find_files_status_lbl.setText("")
            return
        query = FindQuery(
            pattern=pattern,
            case_sensitive=self.ff_case_btn.isChecked(),
            use_regex=self.ff_regex_btn.isChecked(),
        )
        try:
            validate_workspace_query(query)
        except InvalidSearchRegexError:
            self.find_files_status_lbl.setText(self._translator.t("notepad.regex_error"))
            return

        if self._search_cancel is not None:
            self._search_cancel.set()
        cancel_ev = threading.Event()
        self._search_cancel = cancel_ev
        self._search_gen += 1
        gen = self._search_gen

        self.search_results_list.clear()
        self.find_files_status_lbl.setText(self._translator.t("notepad.find_files_searching"))
        self._search_worker = run_in_background(
            self._ws_svc.search_in_files,
            self._root_folder,
            query,
            cancel_event=cancel_ev,
            on_success=partial(self._on_search_finished, gen),
        )

    def retranslate_ui(self) -> None:
        """Update localized tab titles, buttons, and placeholders."""
        t = self._translator.t
        self.tabs.setTabText(0, t("notepad.tab_notes"))
        self.tabs.setTabText(1, t("notepad.tab_files"))
        self.tabs.setTabText(2, t("notepad.tab_outline"))
        self.tabs.setTabText(3, t("notepad.tab_find_files"))
        self.notes_search_edit.setPlaceholderText(t("notepad.notes_filter_placeholder"))
        self.filter_all_btn.setText(t("notepad.filter_all"))
        self.filter_md_btn.setText(t("notepad.filter_markdown"))
        self.filter_dirty_btn.setText(t("notepad.filter_dirty"))
        self.notes_empty_lbl.setText(t("notepad.notes_empty"))
        self.tree_filter_edit.setPlaceholderText(t("notepad.tree_filter_placeholder"))
        self.folder_path_edit.setPlaceholderText(t("notepad.folder_path_placeholder"))
        self.go_folder_btn.setText(t("notepad.folder_go_btn"))
        self.up_folder_btn.setToolTip(t("notepad.up_folder_tooltip"))
        self.open_folder_btn.setText(t("notepad.open_folder_btn"))
        self.locate_current_btn.setToolTip(t("notepad.locate_current_tooltip"))
        self.open_explorer_dir_btn.setToolTip(t("notepad.open_explorer_tooltip"))
        self.refresh_tree_btn.setToolTip(t("notepad.refresh_tree_tooltip"))
        self.new_file_btn.setText(t("notepad.new_file_btn"))
        self.new_folder_btn.setText(t("notepad.new_folder_btn"))
        self.rename_btn.setText(t("notepad.rename_btn"))
        self.rename_btn.setToolTip(t("notepad.rename_f2_tooltip"))
        self.delete_btn.setText(t("notepad.delete_btn"))
        self.delete_btn.setToolTip(t("notepad.delete_tooltip"))
        if self._root_folder is None:
            self.folder_lbl.setText(t("notepad.no_folder"))
        else:
            self.folder_lbl.setText(str(self._root_folder))
        self.outline_empty_lbl.setText(t("notepad.outline_empty"))
        self.find_files_edit.setPlaceholderText(t("notepad.find_files_placeholder"))
        self.run_find_files_btn.setText(t("notepad.find_files_btn"))
        self._rebuild_notes_list()

    def _apply_icons(self) -> None:
        theme = self._theme_name
        self.up_folder_btn.setIcon(themed_icon("chevron_up", theme, size=14))
        self.open_folder_btn.setIcon(themed_icon("folder_open", theme, size=14))
        self.locate_current_btn.setIcon(themed_icon("locate", theme, size=14))
        self.open_explorer_dir_btn.setIcon(themed_icon("external_link", theme, size=14))
        self.refresh_tree_btn.setIcon(themed_icon("refresh", theme, size=14))
        self.rename_btn.setIcon(themed_icon("edit", theme, size=12))
        self.delete_btn.setIcon(themed_icon("trash", theme, size=12))

    def _rebuild_notes_list(self) -> None:
        t = self._translator.t
        query = self.notes_search_edit.text().strip().lower()
        md_only = self.filter_md_btn.isChecked()
        dirty_only = self.filter_dirty_btn.isChecked()

        self.notes_list.blockSignals(True)
        self.notes_list.clear()
        empty_fallback = t("notepad.notes_untitled_preview")

        selected_row = -1
        for doc in self._cached_docs:
            if md_only and not doc.is_markdown:
                continue
            if dirty_only and not doc.dirty:
                continue
            if query and query not in doc.title.lower() and query not in doc.content.lower():
                continue

            snippet = self._extract_snippet(doc.content) or empty_fallback
            ext_badge = (
                doc.file_path.suffix.lstrip(".").upper()
                if doc.file_path and doc.file_path.suffix
                else ("MD" if doc.is_markdown else "TXT")
            )
            item = QListWidgetItem(doc.title, self.notes_list)
            item.setData(_ROLE_DOC_ID, doc.doc_id)
            item.setData(_ROLE_SNIPPET, snippet)
            item.setData(_ROLE_BADGE, ext_badge[:4])
            item.setData(_ROLE_DIRTY, doc.dirty)
            if doc.file_path is not None:
                item.setToolTip(str(doc.file_path))
            if doc.doc_id == self._active_doc_id:
                selected_row = self.notes_list.count() - 1

        if selected_row >= 0:
            self.notes_list.setCurrentRow(selected_row)
        self.notes_empty_lbl.setVisible(self.notes_list.count() == 0)
        self.notes_list.blockSignals(False)

    @staticmethod
    def _extract_snippet(content: str) -> str:
        for line in content.splitlines():
            cleaned = line.strip().lstrip("#>-*` ")
            if cleaned:
                return cleaned[:96]
        return ""

    def _apply_tree_filter(self, pattern: str) -> None:
        needle = pattern.strip().lower()
        root_item = self.file_tree.invisibleRootItem()
        for idx in range(root_item.childCount()):
            child = root_item.child(idx)
            if child is not None:
                self._filter_tree_node(child, needle)

    def _filter_tree_node(
        self,
        item: QTreeWidgetItem,
        needle: str,
        *,
        ancestor_matched: bool = False,
    ) -> bool:
        if not needle:
            item.setHidden(False)
            for idx in range(item.childCount()):
                child = item.child(idx)
                if child is not None:
                    self._filter_tree_node(child, "", ancestor_matched=False)
            return True

        self_matches = ancestor_matched or (needle in item.text(0).lower())
        any_child_visible = False
        for idx in range(item.childCount()):
            child = item.child(idx)
            if child is not None and self._filter_tree_node(
                child,
                needle,
                ancestor_matched=self_matches and bool(item.data(0, Qt.ItemDataRole.UserRole + 1)),
            ):
                any_child_visible = True
        visible = self_matches or any_child_visible
        item.setHidden(not visible)
        if any_child_visible or (self_matches and item.childCount() > 0):
            item.setExpanded(True)
        return visible

    def _populate_tree(self, parent_item: QTreeWidgetItem, nodes: list[WorkspaceFileNode]) -> None:
        theme = self._theme_name
        for node in nodes:
            item = QTreeWidgetItem(parent_item, [node.name])
            item.setData(0, Qt.ItemDataRole.UserRole, str(node.path))
            item.setData(0, Qt.ItemDataRole.UserRole + 1, node.is_dir)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            if node.is_dir:
                icon_key = "folder"
                item.setToolTip(0, str(node.path))
            elif is_supported_text_extension(node.path):
                icon_key = "file_text"
                item.setToolTip(0, str(node.path))
            else:
                icon_key = "external_link"
                item.setToolTip(
                    0,
                    f"{node.path}\n{self._translator.t('notepad.open_external_tooltip')}",
                )
            item.setIcon(0, themed_icon(icon_key, theme, size=14))
            if node.children:
                self._populate_tree(item, list(node.children))

    def _selected_target_dir(self) -> Path | None:
        if self._root_folder is None:
            return None
        item = self.file_tree.currentItem()
        if item is None:
            return self._root_folder
        path = Path(str(item.data(0, Qt.ItemDataRole.UserRole)))
        is_dir = bool(item.data(0, Qt.ItemDataRole.UserRole + 1))
        return path if is_dir else path.parent

    def _on_note_item_activated(self, item: QListWidgetItem) -> None:
        doc_id = str(item.data(_ROLE_DOC_ID) or "")
        if doc_id:
            self.note_selected.emit(doc_id)

    def _on_new_file(self) -> None:
        target_dir = self._selected_target_dir()
        if target_dir is None:
            return
        name, ok = QInputDialog.getText(
            self,
            self._translator.t("notepad.new_file_btn"),
            self._translator.t("notepad.new_file_prompt"),
        )
        if not ok or not name.strip():
            return
        try:
            created = self._ws_svc.create_file(target_dir, name)
        except DocumentStorageError as exc:
            QMessageBox.warning(self, self._translator.t("errors.title"), str(exc))
            return
        self.refresh_tree()
        self.file_open_requested.emit(created)

    def _on_new_folder(self) -> None:
        target_dir = self._selected_target_dir()
        if target_dir is None:
            return
        name, ok = QInputDialog.getText(
            self,
            self._translator.t("notepad.new_folder_btn"),
            self._translator.t("notepad.new_folder_prompt"),
        )
        if not ok or not name.strip():
            return
        try:
            self._ws_svc.create_folder(target_dir, name)
        except DocumentStorageError as exc:
            QMessageBox.warning(self, self._translator.t("errors.title"), str(exc))
            return
        self.refresh_tree()

    def _restore_tree_item_name(self, item: QTreeWidgetItem, original_name: str) -> None:
        self._tree_renaming = True
        try:
            item.setText(0, original_name)
        finally:
            self._tree_renaming = False

    def rename_selected_inline(self) -> None:
        """Start inline F2 rename on the active tree item cleanly (Windows Explorer style)."""
        item = self.file_tree.currentItem()
        if item is None:
            return
        self.file_tree.setFocus()
        self.file_tree.editItem(item, 0)

    def _on_tree_item_changed(self, item: QTreeWidgetItem, col: int) -> None:
        if col != 0 or self._tree_renaming:
            return
        raw = item.data(0, Qt.ItemDataRole.UserRole)
        if not raw:
            return
        old_path = Path(str(raw))
        new_name = item.text(0).strip()
        if not new_name or new_name == old_path.name:
            self._restore_tree_item_name(item, old_path.name)
            return
        try:
            new_path = self._ws_svc.rename_item(old_path, new_name)
        except DocumentStorageError as exc:
            self._restore_tree_item_name(item, old_path.name)
            QMessageBox.warning(self, self._translator.t("errors.title"), str(exc))
            return
        self.item_renamed.emit(old_path, new_path)
        self.refresh_tree()
        self.select_path_in_tree(new_path)

    def _on_rename(self) -> None:
        item = self.file_tree.currentItem()
        if item is None:
            return
        target = Path(str(item.data(0, Qt.ItemDataRole.UserRole)))
        new_name, ok = QInputDialog.getText(
            self,
            self._translator.t("notepad.rename_btn"),
            self._translator.t("notepad.rename_prompt"),
            text=target.name,
        )
        if not ok or not new_name.strip() or new_name.strip() == target.name:
            return
        try:
            new_path = self._ws_svc.rename_item(target, new_name)
        except DocumentStorageError as exc:
            QMessageBox.warning(self, self._translator.t("errors.title"), str(exc))
            return
        self.item_renamed.emit(target, new_path)
        self.refresh_tree()
        self.select_path_in_tree(new_path)

    def delete_selected(self) -> bool:
        """Confirm and send the selected file or subfolder to the Windows Recycle Bin."""
        item = self.file_tree.currentItem()
        if item is None:
            return False
        raw = item.data(0, Qt.ItemDataRole.UserRole)
        if not raw:
            return False
        target = Path(str(raw))
        t = self._translator.t
        answer = QMessageBox.question(
            self,
            t("notepad.delete_btn"),
            t("notepad.delete_confirm", name=target.name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
        try:
            self._ws_svc.delete_item(target, root_folder=self._root_folder)
        except DocumentStorageError as exc:
            QMessageBox.warning(self, t("errors.title"), str(exc))
            return False
        self.item_deleted.emit(target)
        self.refresh_tree()
        return True

    def _open_external_with_feedback(self, path: Path) -> bool:
        if self._open_external_cb(path):
            self.external_file_open_requested.emit(path)
            return True
        QMessageBox.warning(
            self,
            self._translator.t("errors.title"),
            self._translator.t("notepad.open_external_error", name=path.name),
        )
        return False

    def _on_tree_item_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        is_dir = bool(item.data(0, Qt.ItemDataRole.UserRole + 1))
        if is_dir:
            return
        path = Path(str(item.data(0, Qt.ItemDataRole.UserRole)))
        if is_supported_text_extension(path):
            self.file_open_requested.emit(path)

    def _on_tree_item_activated(self, item: QTreeWidgetItem, _col: int) -> None:
        path = Path(str(item.data(0, Qt.ItemDataRole.UserRole)))
        is_dir = bool(item.data(0, Qt.ItemDataRole.UserRole + 1))
        if is_dir:
            self.set_root_folder(path)
            return
        if is_supported_text_extension(path):
            self.file_open_requested.emit(path)
            return
        self._open_external_with_feedback(path)

    def _on_outline_clicked(self, item: QListWidgetItem) -> None:
        line_no = int(item.data(Qt.ItemDataRole.UserRole) or 1)
        self.heading_jump_requested.emit(line_no)

    def _on_search_finished(self, gen: int, matches_obj: object) -> None:
        if gen != self._search_gen or not isinstance(matches_obj, list):
            return
        matches: list[WorkspaceSearchMatch] = matches_obj
        self.search_results_list.clear()
        for match in matches:
            label = f"{match.relative_path}:{match.line} — {match.snippet}"
            item = QListWidgetItem(label, self.search_results_list)
            item.setData(Qt.ItemDataRole.UserRole, match)
        self.find_files_status_lbl.setText(
            self._translator.t("notepad.find_files_count", count=len(matches))
        )

    def _on_search_result_activated(self, item: QListWidgetItem) -> None:
        match = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(match, WorkspaceSearchMatch):
            self.search_match_selected.emit(match.file_path, match.line, match.column)
