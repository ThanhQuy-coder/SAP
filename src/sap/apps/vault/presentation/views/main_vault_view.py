"""Unlocked main vault dashboard with responsive FlowLayout, SVG icons, and shortcuts."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from sap.apps.vault.application import EntryService, UnlockedSession
from sap.apps.vault.core.models import (
    EntryCategory,
    EntrySummary,
    normalize_category,
)
from sap.apps.vault.presentation.views.category_helpers import (
    category_item_data,
    format_category_label,
    prompt_custom_category,
)
from sap.apps.vault.presentation.views.vault.commands import VaultCommands
from sap.apps.vault.presentation.views.vault.entry_details import EntryDetails
from sap.apps.vault.presentation.views.vault.entry_table import EntryTable
from sap.presentation.components import (
    CopyToast,
    FlowLayout,
)
from sap.presentation.components.workspace_splitter import WorkspaceSplitter
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


class MainVaultView(QWidget):
    """Main workspace displayed while a SAP vault is unlocked."""

    lock_requested = Signal()
    copy_secret_requested = Signal(str)
    open_generator_requested = Signal()
    open_settings_requested = Signal()
    open_entry_editor_requested = Signal(object)  # VaultEntry | None
    audit_requested = Signal()

    def __init__(
        self,
        translator: Translator,
        entry_service: EntryService,
        theme_name: str = "dark",
        verify_action_cb: Callable[[str], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._entries = entry_service
        self._theme_name = theme_name
        self._verify_action_cb = verify_action_cb
        self._session: UnlockedSession | None = None
        self._summaries: list[EntrySummary] = []
        self._selected_entry_id: str | None = None
        self._sidebar_cat_keys: tuple[str, ...] = ()
        self._last_trashed_entry_id: str | None = None
        self._last_trashed_title: str = ""
        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.setInterval(10_000)
        self._undo_timer.timeout.connect(self._dismiss_undo_banner)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 14)
        root.setSpacing(10)

        # Responsive 2-row header: FlowLayout toolbar buttons on top + expanding search bar below
        actions_host = QWidget(self)
        actions_host.setObjectName("TransparentRow")
        actions_flow = FlowLayout(actions_host, margin=0, h_spacing=8, v_spacing=6)
        self.new_btn = QPushButton(actions_host)
        self.new_btn.setObjectName("PrimaryButton")
        self.generator_btn = QPushButton(actions_host)
        self.audit_btn = QPushButton(actions_host)
        self.settings_btn = QPushButton(actions_host)
        self.lock_btn = QPushButton(actions_host)
        self.lock_btn.setObjectName("DangerButton")

        for btn in (
            self.new_btn,
            self.generator_btn,
            self.audit_btn,
            self.settings_btn,
            self.lock_btn,
        ):
            btn.setIconSize(QSize(16, 16))
            btn.setMinimumHeight(34)
            actions_flow.addWidget(btn)

        self.search_edit = QLineEdit(self)
        self.search_edit.setMinimumWidth(0)
        self.search_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._search_action: QAction = self.search_edit.addAction(
            themed_icon("search", theme_name, size=16),
            QLineEdit.ActionPosition.LeadingPosition,
        )

        root.addWidget(actions_host)
        root.addWidget(self.search_edit)

        self.copy_toast = CopyToast(translator, theme_name=theme_name, parent=self)
        root.addWidget(self.copy_toast)

        self.undo_banner = QFrame(self)
        self.undo_banner.setObjectName("UndoBanner")
        undo_row = QHBoxLayout(self.undo_banner)
        undo_row.setContentsMargins(12, 6, 10, 6)
        undo_row.setSpacing(10)
        self.undo_lbl = QLabel(self.undo_banner)
        self.undo_lbl.setWordWrap(True)
        self.undo_btn = QPushButton(self.undo_banner)
        self.undo_btn.setObjectName("PrimaryButton")
        self.undo_btn.setIconSize(QSize(15, 15))
        self.undo_btn.setMinimumHeight(30)
        self.undo_dismiss_btn = QPushButton(self.undo_banner)
        self.undo_dismiss_btn.setObjectName("IconButton")
        self.undo_dismiss_btn.setIconSize(QSize(14, 14))
        self.undo_dismiss_btn.setFixedSize(30, 30)
        undo_row.addWidget(self.undo_lbl, stretch=1)
        undo_row.addWidget(self.undo_btn)
        undo_row.addWidget(self.undo_dismiss_btn)
        self.undo_banner.hide()
        root.addWidget(self.undo_banner)

        # Main 3-pane splitter: Sidebar | Table | Details
        splitter = WorkspaceSplitter(self, translator, categories=True)
        splitter.setChildrenCollapsible(True)

        # Left sidebar
        left_panel = QWidget(splitter)
        left_panel.setMinimumWidth(0)
        left_panel.setMaximumWidth(250)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)

        sidebar_header = QWidget(left_panel)
        sidebar_header.setObjectName("TransparentRow")
        sh_row = QHBoxLayout(sidebar_header)
        sh_row.setContentsMargins(6, 2, 2, 2)
        sh_row.setSpacing(6)
        self.categories_hdr_lbl = QLabel(sidebar_header)
        self.categories_hdr_lbl.setObjectName("MutedLabel")
        self.categories_hdr_lbl.setStyleSheet("font-weight: 600; font-size: 12px;")
        self.add_category_btn = QPushButton(sidebar_header)
        self.add_category_btn.setObjectName("IconButton")
        self.add_category_btn.setFixedSize(28, 28)
        self.add_category_btn.setIconSize(QSize(15, 15))
        sh_row.addWidget(self.categories_hdr_lbl, stretch=1)
        sh_row.addWidget(self.add_category_btn)
        left_layout.addWidget(sidebar_header)

        self.sidebar_list = QListWidget(left_panel)
        self.sidebar_list.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Expanding,
        )
        self.sidebar_list.setIconSize(QSize(16, 16))
        self._populate_sidebar_items()
        self.empty_trash_btn = QPushButton(left_panel)
        self.empty_trash_btn.setObjectName("DangerButton")
        self.empty_trash_btn.setIconSize(QSize(16, 16))
        self.empty_trash_btn.hide()
        left_layout.addWidget(self.sidebar_list, stretch=1)
        left_layout.addWidget(self.empty_trash_btn)

        self.table = EntryTable(translator, splitter)
        self.detail_card = EntryDetails(translator, theme_name, splitter)
        # Keep the original view API while the card owns rendering and cleanup.
        self._detail_tag_chips = self.detail_card._detail_tag_chips
        self.detail_header_lbl = self.detail_card.detail_header_lbl
        self.detail_empty_lbl = self.detail_card.detail_empty_lbl
        self.detail_title_val = self.detail_card.detail_title_val
        self.detail_badges_host = self.detail_card.detail_badges_host
        self.detail_cat_val = self.detail_card.detail_cat_val
        self.detail_favorite_badge = self.detail_card.detail_favorite_badge
        self.detail_tags_lbl = self.detail_card.detail_tags_lbl
        self.detail_tags_host = self.detail_card.detail_tags_host
        self._detail_tags_flow = self.detail_card._detail_tags_flow
        self.detail_sep_top = self.detail_card.detail_sep_top
        self.detail_user_lbl = self.detail_card.detail_user_lbl
        self.detail_user_val = self.detail_card.detail_user_val
        self.detail_user_group = self.detail_card.detail_user_group
        self.detail_pw_lbl = self.detail_card.detail_pw_lbl
        self.detail_pw_field = self.detail_card.detail_pw_field
        self.detail_pw_group = self.detail_card.detail_pw_group
        self.detail_url_lbl = self.detail_card.detail_url_lbl
        self.detail_url_val = self.detail_card.detail_url_val
        self.detail_url_group = self.detail_card.detail_url_group
        self.detail_notes_lbl = self.detail_card.detail_notes_lbl
        self.detail_notes_val = self.detail_card.detail_notes_val
        self.detail_notes_group = self.detail_card.detail_notes_group
        self.detail_sep_actions = self.detail_card.detail_sep_actions
        self.detail_actions_lbl = self.detail_card.detail_actions_lbl
        self.copy_actions_host = self.detail_card.copy_actions_host
        self.copy_pw_btn = self.detail_card.copy_pw_btn
        self.copy_user_btn = self.detail_card.copy_user_btn
        self.copy_notes_btn = self.detail_card.copy_notes_btn
        self.crud_actions_host = self.detail_card.crud_actions_host
        self.edit_btn = self.detail_card.edit_btn
        self.trash_btn = self.detail_card.trash_btn
        self.restore_btn = self.detail_card.restore_btn
        self.delete_perm_btn = self.detail_card.delete_perm_btn
        self.detail_sep_meta = self.detail_card.detail_sep_meta
        self.detail_meta_card = self.detail_card.detail_meta_card
        self.detail_meta_created_lbl = self.detail_card.detail_meta_created_lbl
        self.detail_meta_created_val = self.detail_card.detail_meta_created_val
        self.detail_meta_updated_lbl = self.detail_card.detail_meta_updated_lbl
        self.detail_meta_updated_val = self.detail_card.detail_meta_updated_val
        self.detail_meta_pw_updated_lbl = self.detail_card.detail_meta_pw_updated_lbl
        self.detail_meta_pw_updated_val = self.detail_card.detail_meta_pw_updated_val
        self.detail_meta_cipher_lbl = self.detail_card.detail_meta_cipher_lbl
        self.detail_meta_cipher_val = self.detail_card.detail_meta_cipher_val

        splitter.addWidget(left_panel)
        splitter.addWidget(self.table)
        splitter.addWidget(self.detail_card)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 5)
        splitter.setStretchFactor(2, 4)
        splitter.setSizes([165, 360, 320])
        self.workspace_splitter = splitter
        root.addWidget(splitter.controls)
        root.addWidget(splitter, stretch=1)

        self._commands = VaultCommands(self)
        # Scoped module shortcuts: Ctrl+F, Ctrl+N, Ctrl+L (manual Ctrl+C disabled)
        self._sc_search = QShortcut(QKeySequence("Ctrl+F"), self, self.focus_search)
        self._sc_new = QShortcut(QKeySequence("Ctrl+N"), self, self._commands.new)
        self._sc_lock = QShortcut(QKeySequence("Ctrl+L"), self, self.lock_requested.emit)
        for sc in (
            self._sc_search,
            self._sc_new,
            self._sc_lock,
        ):
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)

        # Signals
        self.search_edit.textChanged.connect(lambda _: self.refresh_entries())
        self.sidebar_list.currentRowChanged.connect(self._on_filter_changed)
        self.add_category_btn.clicked.connect(self._on_add_custom_category)
        self.table.itemSelectionChanged.connect(self._on_table_selection_changed)
        self.table.itemDoubleClicked.connect(lambda _: self._commands.edit())
        self.new_btn.clicked.connect(self._commands.new)
        self.generator_btn.clicked.connect(self.open_generator_requested.emit)
        self.audit_btn.clicked.connect(self.audit_requested.emit)
        self.settings_btn.clicked.connect(self.open_settings_requested.emit)
        self.lock_btn.clicked.connect(self.lock_requested.emit)
        self.copy_pw_btn.clicked.connect(self._commands.copy_password)
        self.copy_user_btn.clicked.connect(self._commands.copy_username)
        self.copy_notes_btn.clicked.connect(self._commands.copy_notes)
        self.edit_btn.clicked.connect(self._commands.edit)
        self.trash_btn.clicked.connect(self._commands.soft_delete)
        self.restore_btn.clicked.connect(self._commands.restore)
        self.delete_perm_btn.clicked.connect(self._commands.delete_perm)
        self.empty_trash_btn.clicked.connect(self._commands.empty_trash)
        self.undo_btn.clicked.connect(self._commands.undo_trash)
        self.undo_dismiss_btn.clicked.connect(self._dismiss_undo_banner)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        self._apply_icons()
        self.detail_card.set_detail_visible(False)

    def set_theme(self, theme_name: str) -> None:
        """Refresh all icons and child component themes on Dark/Light toggle."""
        self._theme_name = theme_name
        self.detail_pw_field.set_theme(theme_name)
        self.copy_toast.set_theme(theme_name)
        self._apply_icons()

    def _apply_icons(self) -> None:
        theme = self._theme_name
        self._search_action.setIcon(themed_icon("search", theme, size=16))
        self.new_btn.setIcon(themed_icon("plus", theme, on_accent=True, size=16))
        self.generator_btn.setIcon(themed_icon("key", theme, size=16))
        self.audit_btn.setIcon(themed_icon("shield_check", theme, size=16))
        self.settings_btn.setIcon(themed_icon("settings", theme, size=16))
        self.lock_btn.setIcon(themed_icon("lock", theme, on_accent=True, size=16))
        self.empty_trash_btn.setIcon(themed_icon("trash", theme, on_accent=True, size=16))
        self.detail_card.apply_icons(theme)
        self.add_category_btn.setIcon(themed_icon("plus", theme, size=15))
        self.undo_btn.setIcon(themed_icon("restore", theme, on_accent=True, size=15))
        self.undo_dismiss_btn.setIcon(themed_icon("x", theme, size=14))

        icon_map = {
            "all": "folder",
            "favorites": "star",
            "trash": "trash",
        }
        for row in range(self.sidebar_list.count()):
            item = self.sidebar_list.item(row)
            code = str(item.data(Qt.ItemDataRole.UserRole))
            icon_key = icon_map.get(code, "key")
            item.setIcon(themed_icon(icon_key, theme, size=15))

    def _populate_sidebar_items(self, *, select_code: str | None = None) -> None:
        previous_code = select_code
        if previous_code is None and self.sidebar_list.currentItem() is not None:
            previous_code = str(self.sidebar_list.currentItem().data(Qt.ItemDataRole.UserRole))

        categories: list[EntryCategory | str] = (
            self._entries.list_categories(self._session)
            if self._session is not None and not self._session.is_locked
            else list(EntryCategory)
        )
        cat_keys = tuple(f"cat:{category_item_data(cat)}" for cat in categories)
        self._sidebar_cat_keys = cat_keys

        self.sidebar_list.blockSignals(True)
        try:
            self.sidebar_list.clear()
            selected_row = 0
            for idx, key in enumerate(("all", "favorites", *cat_keys, "trash")):
                item = QListWidgetItem(self.sidebar_list)
                item.setData(Qt.ItemDataRole.UserRole, key)
                if previous_code is not None and key.casefold() == previous_code.casefold():
                    selected_row = idx
            self.sidebar_list.setCurrentRow(selected_row)
        finally:
            self.sidebar_list.blockSignals(False)

    def _sync_sidebar_categories(self) -> None:
        if self._session is None or self._session.is_locked:
            return
        if (
            getattr(self, "_last_categories_version", -1) == self._session.categories_version
            and self._sidebar_cat_keys
        ):
            return
        expected = tuple(
            f"cat:{category_item_data(cat)}" for cat in self._entries.list_categories(self._session)
        )
        self._last_categories_version = self._session.categories_version
        if expected != self._sidebar_cat_keys:
            self._populate_sidebar_items()
            self._apply_sidebar_labels()
            self._apply_icons()

    def set_session(self, session: UnlockedSession | None) -> None:
        """Bind an unlocked session or clear sensitive UI when locked."""
        self._session = session
        self._last_categories_version = -1
        if session is None:
            self.clear_sensitive_ui()
            self._populate_sidebar_items(select_code="all")
            self._apply_sidebar_labels()
            self._apply_icons()
            return
        self._populate_sidebar_items(select_code="all")
        self._last_categories_version = session.categories_version
        self._apply_sidebar_labels()
        self._apply_icons()
        self.refresh_entries()

    def current_category_filter(self) -> EntryCategory | str | None:
        """Return currently selected sidebar category, or None if viewing All/Favorites/Trash."""
        category, _fav, _trash = self._current_filter()
        return category

    def refresh_selected_detail(self) -> None:
        """Refresh the detail pane for the currently selected entry if available."""
        entry = self._commands.selected_entry()
        if entry is not None:
            self.detail_card.populate(entry)

    def _show_undo_banner(self, entry_id: str, title: str) -> None:
        self._last_trashed_entry_id = entry_id
        self._last_trashed_title = title
        self.undo_lbl.setText(self._translator.t("vault.undo_trashed_msg", title=title))
        self.undo_banner.show()
        self._undo_timer.start()

    def _dismiss_undo_banner(self) -> None:
        self._undo_timer.stop()
        self._last_trashed_entry_id = None
        self._last_trashed_title = ""
        self.undo_lbl.clear()
        self.undo_banner.hide()

    def _on_add_custom_category(self) -> None:
        if self._session is None or self._session.is_locked:
            return
        resolved = prompt_custom_category(self, self._translator)
        if resolved is None:
            return
        registered = self._session.register_custom_category(resolved)
        code = f"cat:{category_item_data(registered)}"
        self._populate_sidebar_items(select_code=code)
        self._apply_sidebar_labels()
        self._apply_icons()
        self._on_filter_changed(self.sidebar_list.currentRow())

    def focus_search(self) -> None:
        """Focus and select search input via Ctrl+F."""
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def retranslate_ui(self) -> None:
        """Update all UI labels, tooltips, headers, and sidebar items."""
        t = self._translator.t
        self.search_edit.setPlaceholderText(t("vault.search_placeholder"))
        self.new_btn.setText(t("vault.new_btn"))
        self.new_btn.setToolTip(t("vault.new_tooltip"))
        self.generator_btn.setText(t("vault.generator_btn"))
        self.audit_btn.setText(t("vault.audit_btn"))
        self.settings_btn.setText(t("vault.settings_btn"))
        self.lock_btn.setText(t("vault.lock_btn"))
        self.lock_btn.setToolTip(t("vault.lock_tooltip"))
        self.empty_trash_btn.setText(t("vault.empty_trash_btn"))
        self.table.retranslate_ui()
        self.detail_card.retranslate_ui()
        self.undo_btn.setText(t("vault.undo_btn"))
        self.undo_dismiss_btn.setToolTip(t("app.close"))
        if self._last_trashed_entry_id is not None:
            self.undo_lbl.setText(t("vault.undo_trashed_msg", title=self._last_trashed_title))
        self.categories_hdr_lbl.setText(t("vault.categories_header"))
        self.add_category_btn.setToolTip(t("vault.add_category_tooltip"))
        self.add_category_btn.setAccessibleName(t("vault.add_category_title"))
        self._apply_sidebar_labels()

        if self._session is not None:
            self.refresh_entries()

    def _apply_sidebar_labels(self) -> None:
        t = self._translator.t
        for row in range(self.sidebar_list.count()):
            item = self.sidebar_list.item(row)
            code = str(item.data(Qt.ItemDataRole.UserRole))
            if code == "all":
                item.setText(t("vault.all_items"))
            elif code == "favorites":
                item.setText(t("vault.favorites"))
            elif code == "trash":
                item.setText(t("vault.trash"))
            elif code.startswith("cat:"):
                cat_slug = code.split(":", 1)[1]
                item.setText(format_category_label(cat_slug, t))

    def _current_filter(self) -> tuple[EntryCategory | str | None, bool, bool]:
        item = self.sidebar_list.currentItem()
        if item is None:
            return None, False, False
        code = str(item.data(Qt.ItemDataRole.UserRole))
        if code == "favorites":
            return None, True, False
        if code == "trash":
            return None, False, True
        if code.startswith("cat:"):
            return normalize_category(code.split(":", 1)[1]), False, False
        return None, False, False

    def _on_filter_changed(self, _row: int) -> None:
        _cat, _fav, only_trash = self._current_filter()
        self.empty_trash_btn.setVisible(only_trash)
        self.refresh_entries()

    def refresh_entries(self, *, select_entry_id: str | None = None) -> None:
        """Query EntryService in-memory and repopulate the table safely."""
        if self._session is None or self._session.is_locked:
            return
        self._sync_sidebar_categories()
        category, fav_only, only_trash = self._current_filter()
        if only_trash:
            self.empty_trash_btn.setEnabled(
                any(entry.deleted_at is not None for entry in self._session.list_entries())
            )
        self._summaries = self._entries.search_entries(
            self._session,
            self.search_edit.text(),
            category=category,
            favorites_only=fav_only,
            only_trash=only_trash,
        )
        target_row = self.table.populate(self._summaries, select_entry_id)
        if not self._summaries:
            self._selected_entry_id = None
            self.detail_card.set_detail_visible(False)
        else:
            self.table.selectRow(target_row)
            self._on_table_selection_changed()

    def _on_table_selection_changed(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or self._session is None:
            self._selected_entry_id = None
            self.detail_card.set_detail_visible(False)
            return
        row_idx = rows[0].row()
        first_item = self.table.item(row_idx, 0)
        if first_item is None:
            return
        entry_id = str(first_item.data(Qt.ItemDataRole.UserRole))
        self._selected_entry_id = entry_id
        entry = self._session.get_entry(entry_id)
        if entry is None:
            self.detail_card.set_detail_visible(False)
            return
        self.detail_card.populate(entry)

    def clear_sensitive_ui(self) -> None:
        """Clear table rows, search bar, and secret detail widgets immediately on lock."""
        self._summaries = []
        self._selected_entry_id = None
        self._dismiss_undo_banner()
        self.search_edit.clear()
        self.table.setRowCount(0)
        self.detail_card.clear_sensitive_ui()
        self.copy_toast.reset()

    def show_dialog_safely(self, dialog: QDialog) -> int:
        """Helper to execute modal dialogs cleanly."""
        return dialog.exec()
