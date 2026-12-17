"""Unlocked main vault dashboard with responsive FlowLayout, SVG icons, and shortcuts."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sap.application import EntryService, UnlockedSession
from sap.core.exceptions import CryptoError, StorageError
from sap.core.models import (
    CipherAlgorithm,
    EntryCategory,
    EntrySummary,
    VaultEntry,
    normalize_category,
)
from sap.core.password import generate_totp
from sap.presentation.components import (
    CopyToast,
    FlowLayout,
    PasswordField,
    block_copy_shortcuts,
    block_manual_copy,
)
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon
from sap.presentation.views.category_helpers import (
    category_item_data,
    format_category_label,
    prompt_custom_category,
)


def _format_display_timestamp(raw: str) -> str:
    if len(raw) >= 16 and "T" in raw:
        return raw[:16].replace("T", " ")
    return raw


def _format_cipher_name(cipher: CipherAlgorithm) -> str:
    if cipher is CipherAlgorithm.CHACHA20_POLY1305:
        return "ChaCha20-Poly1305"
    return "AES-256-GCM"


def _make_field_group(parent: QWidget, label: QLabel, field_widget: QWidget) -> QWidget:
    host = QWidget(parent)
    host.setObjectName("TransparentRow")
    layout = QVBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    layout.addWidget(label)
    layout.addWidget(field_widget)
    return host


def _make_separator(parent: QWidget) -> QFrame:
    sep = QFrame(parent)
    sep.setObjectName("DetailSeparator")
    sep.setFrameShape(QFrame.Shape.HLine)
    sep.setFixedHeight(1)
    return sep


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
        authorize_sensitive_cb: Callable[[], bool] | None = None,
        verify_action_cb: Callable[[str], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._entries = entry_service
        self._theme_name = theme_name
        self._authorize_sensitive_cb = authorize_sensitive_cb
        self._verify_action_cb = verify_action_cb
        self._session: UnlockedSession | None = None
        self._summaries: list[EntrySummary] = []
        self._selected_entry_id: str | None = None
        self._sidebar_cat_keys: tuple[str, ...] = ()
        self._detail_tag_chips: list[QLabel] = []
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
        self.search_edit.setMinimumWidth(240)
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
        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setChildrenCollapsible(False)

        # Left sidebar
        left_panel = QWidget(splitter)
        left_panel.setMinimumWidth(155)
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
        self.sidebar_list.setIconSize(QSize(16, 16))
        self._populate_sidebar_items()
        self.empty_trash_btn = QPushButton(left_panel)
        self.empty_trash_btn.setObjectName("DangerButton")
        self.empty_trash_btn.setIconSize(QSize(16, 16))
        self.empty_trash_btn.hide()
        left_layout.addWidget(self.sidebar_list, stretch=1)
        left_layout.addWidget(self.empty_trash_btn)

        # Center table (renders EntrySummary only — never plaintext passwords!)
        self.table = QTableWidget(0, 5, splitter)
        self.table.setMinimumWidth(320)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        block_copy_shortcuts(self.table)

        header = self.table.horizontalHeader()
        header.setMinimumSectionSize(80)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)

        # Right detail pane wrapped in QScrollArea for responsive small-height screens
        self.detail_card = QFrame(splitter)
        self.detail_card.setObjectName("Card")
        self.detail_card.setMinimumWidth(285)
        detail_outer = QVBoxLayout(self.detail_card)
        detail_outer.setContentsMargins(0, 0, 0, 0)

        detail_scroll = QScrollArea(self.detail_card)
        detail_scroll.setWidgetResizable(True)
        detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        detail_content = QWidget(detail_scroll)
        detail_layout = QVBoxLayout(detail_content)
        detail_layout.setContentsMargins(16, 14, 16, 14)
        detail_layout.setSpacing(8)

        self.detail_header_lbl = QLabel(detail_content)
        self.detail_header_lbl.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.detail_empty_lbl = QLabel(detail_content)
        self.detail_empty_lbl.setObjectName("MutedLabel")
        self.detail_empty_lbl.setWordWrap(True)

        self.detail_title_val = QLabel(detail_content)
        self.detail_title_val.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.detail_title_val.setWordWrap(True)

        self.detail_badges_host = QWidget(detail_content)
        self.detail_badges_host.setObjectName("TransparentRow")
        badges_flow = FlowLayout(self.detail_badges_host, margin=0, h_spacing=6, v_spacing=6)
        self.detail_cat_val = QLabel(self.detail_badges_host)
        self.detail_cat_val.setObjectName("DetailBadge")
        self.detail_favorite_badge = QLabel(self.detail_badges_host)
        self.detail_favorite_badge.setObjectName("DetailFavoriteBadge")
        self.detail_favorite_badge.hide()
        badges_flow.addWidget(self.detail_cat_val)
        badges_flow.addWidget(self.detail_favorite_badge)

        self.detail_tags_lbl = QLabel(detail_content)
        self.detail_tags_lbl.setObjectName("DetailFieldLabel")
        self.detail_tags_host = QWidget(detail_content)
        self.detail_tags_host.setObjectName("TransparentRow")
        self._detail_tags_flow = FlowLayout(
            self.detail_tags_host, margin=0, h_spacing=6, v_spacing=6
        )
        self.detail_tags_lbl.hide()
        self.detail_tags_host.hide()

        self.detail_sep_top = _make_separator(detail_content)

        self.detail_user_lbl = QLabel(detail_content)
        self.detail_user_lbl.setObjectName("DetailFieldLabel")
        self.detail_user_val = QLineEdit(detail_content)
        self.detail_user_val.setReadOnly(True)
        block_manual_copy(self.detail_user_val)
        self.detail_user_group = _make_field_group(
            detail_content, self.detail_user_lbl, self.detail_user_val
        )

        self.detail_pw_lbl = QLabel(detail_content)
        self.detail_pw_lbl.setObjectName("DetailFieldLabel")
        self.detail_pw_field = PasswordField(
            translator,
            read_only=True,
            theme_name=theme_name,
            parent=detail_content,
        )
        self.detail_pw_field.set_reveal_allowed(False)
        self.detail_pw_field.set_manual_copy_blocked(True)
        self.detail_pw_group = _make_field_group(
            detail_content, self.detail_pw_lbl, self.detail_pw_field
        )

        self.detail_reauth_hint_lbl = QLabel(detail_content)
        self.detail_reauth_hint_lbl.setObjectName("MutedLabel")
        self.detail_reauth_hint_lbl.setWordWrap(True)
        self.detail_reauth_hint_lbl.setStyleSheet("font-size: 11px;")
        self.detail_reauth_hint_lbl.hide()

        self.unlock_sensitive_btn = QPushButton(detail_content)
        self.unlock_sensitive_btn.setIconSize(QSize(15, 15))
        self.unlock_sensitive_btn.setMinimumHeight(32)
        self.unlock_sensitive_btn.hide()

        self.detail_totp_widget = QWidget(detail_content)
        self.detail_totp_widget.setObjectName("TransparentRow")
        totp_vbox = QVBoxLayout(self.detail_totp_widget)
        totp_vbox.setContentsMargins(0, 0, 0, 0)
        totp_vbox.setSpacing(4)
        self.detail_totp_lbl = QLabel(self.detail_totp_widget)
        self.detail_totp_lbl.setObjectName("DetailFieldLabel")
        self.detail_totp_row = QHBoxLayout()
        self.detail_totp_row.setContentsMargins(0, 0, 0, 0)
        self.detail_totp_row.setSpacing(8)
        self.detail_totp_val = QLabel(self.detail_totp_widget)
        self.detail_totp_val.setStyleSheet("font-weight: 700; font-size: 15px;")
        block_manual_copy(self.detail_totp_val)
        self.copy_totp_btn = QPushButton(self.detail_totp_widget)
        self.copy_totp_btn.setIconSize(QSize(15, 15))
        self.copy_totp_btn.setMinimumHeight(32)
        self.detail_totp_row.addWidget(self.detail_totp_val, stretch=1)
        self.detail_totp_row.addWidget(self.copy_totp_btn)
        totp_vbox.addWidget(self.detail_totp_lbl)
        totp_vbox.addLayout(self.detail_totp_row)
        self.detail_totp_widget.hide()

        self.detail_url_lbl = QLabel(detail_content)
        self.detail_url_lbl.setObjectName("DetailFieldLabel")
        self.detail_url_val = QLineEdit(detail_content)
        self.detail_url_val.setReadOnly(True)
        block_manual_copy(self.detail_url_val)
        self.detail_url_group = _make_field_group(
            detail_content, self.detail_url_lbl, self.detail_url_val
        )

        self.detail_notes_lbl = QLabel(detail_content)
        self.detail_notes_lbl.setObjectName("DetailFieldLabel")
        self.detail_notes_val = QPlainTextEdit(detail_content)
        self.detail_notes_val.setReadOnly(True)
        self.detail_notes_val.setMinimumHeight(76)
        self.detail_notes_val.setMaximumHeight(120)
        block_manual_copy(self.detail_notes_val)
        self.detail_notes_group = _make_field_group(
            detail_content, self.detail_notes_lbl, self.detail_notes_val
        )

        self.detail_sep_actions = _make_separator(detail_content)
        self.detail_actions_lbl = QLabel(detail_content)
        self.detail_actions_lbl.setObjectName("DetailFieldLabel")

        self.copy_actions_host = QWidget(detail_content)
        self.copy_actions_host.setObjectName("TransparentRow")
        copy_btns = FlowLayout(self.copy_actions_host, margin=0, h_spacing=8, v_spacing=8)
        self.copy_pw_btn = QPushButton(self.copy_actions_host)
        self.copy_pw_btn.setObjectName("PrimaryButton")
        self.copy_user_btn = QPushButton(self.copy_actions_host)
        self.copy_notes_btn = QPushButton(self.copy_actions_host)
        for btn in (self.copy_pw_btn, self.copy_user_btn, self.copy_notes_btn):
            btn.setIconSize(QSize(16, 16))
            btn.setMinimumHeight(34)
            copy_btns.addWidget(btn)

        self.crud_actions_host = QWidget(detail_content)
        self.crud_actions_host.setObjectName("TransparentRow")
        crud_btns = FlowLayout(self.crud_actions_host, margin=0, h_spacing=8, v_spacing=8)
        self.edit_btn = QPushButton(self.crud_actions_host)
        self.trash_btn = QPushButton(self.crud_actions_host)
        self.restore_btn = QPushButton(self.crud_actions_host)
        self.delete_perm_btn = QPushButton(self.crud_actions_host)
        self.delete_perm_btn.setObjectName("DangerButton")
        for btn in (self.edit_btn, self.trash_btn, self.restore_btn, self.delete_perm_btn):
            btn.setIconSize(QSize(16, 16))
            btn.setMinimumHeight(34)
            crud_btns.addWidget(btn)

        self.detail_sep_meta = _make_separator(detail_content)
        self.detail_meta_card = QFrame(detail_content)
        self.detail_meta_card.setObjectName("DetailMetaCard")
        meta_form = QFormLayout(self.detail_meta_card)
        meta_form.setContentsMargins(10, 8, 10, 8)
        meta_form.setHorizontalSpacing(10)
        meta_form.setVerticalSpacing(4)
        self.detail_meta_created_lbl = QLabel(self.detail_meta_card)
        self.detail_meta_created_lbl.setObjectName("MutedLabel")
        self.detail_meta_created_val = QLabel(self.detail_meta_card)
        self.detail_meta_updated_lbl = QLabel(self.detail_meta_card)
        self.detail_meta_updated_lbl.setObjectName("MutedLabel")
        self.detail_meta_updated_val = QLabel(self.detail_meta_card)
        self.detail_meta_pw_updated_lbl = QLabel(self.detail_meta_card)
        self.detail_meta_pw_updated_lbl.setObjectName("MutedLabel")
        self.detail_meta_pw_updated_val = QLabel(self.detail_meta_card)
        self.detail_meta_cipher_lbl = QLabel(self.detail_meta_card)
        self.detail_meta_cipher_lbl.setObjectName("MutedLabel")
        self.detail_meta_cipher_val = QLabel(self.detail_meta_card)
        meta_form.addRow(self.detail_meta_created_lbl, self.detail_meta_created_val)
        meta_form.addRow(self.detail_meta_updated_lbl, self.detail_meta_updated_val)
        meta_form.addRow(self.detail_meta_pw_updated_lbl, self.detail_meta_pw_updated_val)
        meta_form.addRow(self.detail_meta_cipher_lbl, self.detail_meta_cipher_val)

        detail_layout.addWidget(self.detail_header_lbl)
        detail_layout.addWidget(self.detail_empty_lbl)
        detail_layout.addWidget(self.detail_title_val)
        detail_layout.addWidget(self.detail_badges_host)
        detail_layout.addWidget(self.detail_tags_lbl)
        detail_layout.addWidget(self.detail_tags_host)
        detail_layout.addWidget(self.detail_sep_top)
        detail_layout.addWidget(self.detail_user_group)
        detail_layout.addWidget(self.detail_pw_group)
        detail_layout.addWidget(self.detail_reauth_hint_lbl)
        detail_layout.addWidget(self.unlock_sensitive_btn)
        detail_layout.addWidget(self.detail_totp_widget)
        detail_layout.addWidget(self.detail_url_group)
        detail_layout.addWidget(self.detail_notes_group)
        detail_layout.addWidget(self.detail_sep_actions)
        detail_layout.addWidget(self.detail_actions_lbl)
        detail_layout.addWidget(self.copy_actions_host)
        detail_layout.addWidget(self.crud_actions_host)
        detail_layout.addWidget(self.detail_sep_meta)
        detail_layout.addWidget(self.detail_meta_card)
        detail_layout.addStretch()

        detail_scroll.setWidget(detail_content)
        detail_outer.addWidget(detail_scroll)

        splitter.addWidget(left_panel)
        splitter.addWidget(self.table)
        splitter.addWidget(self.detail_card)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 3)
        splitter.setStretchFactor(2, 2)
        splitter.setSizes([175, 550, 360])
        root.addWidget(splitter, stretch=1)

        # Scoped module shortcuts: Ctrl+F, Ctrl+N, Ctrl+L (manual Ctrl+C disabled)
        self._sc_search = QShortcut(QKeySequence("Ctrl+F"), self, self.focus_search)
        self._sc_new = QShortcut(QKeySequence("Ctrl+N"), self, self._on_new_clicked)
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
        self.table.itemDoubleClicked.connect(lambda _: self._on_edit_clicked())
        self.new_btn.clicked.connect(self._on_new_clicked)
        self.generator_btn.clicked.connect(self.open_generator_requested.emit)
        self.audit_btn.clicked.connect(self.audit_requested.emit)
        self.settings_btn.clicked.connect(self.open_settings_requested.emit)
        self.lock_btn.clicked.connect(self.lock_requested.emit)
        self.unlock_sensitive_btn.clicked.connect(self._on_unlock_sensitive_clicked)
        self.copy_pw_btn.clicked.connect(self._on_copy_password)
        self.copy_user_btn.clicked.connect(self._on_copy_username)
        self.copy_notes_btn.clicked.connect(self._on_copy_notes)
        self.copy_totp_btn.clicked.connect(self._on_copy_totp)
        self.edit_btn.clicked.connect(self._on_edit_clicked)
        self.trash_btn.clicked.connect(self._on_soft_delete_clicked)
        self.restore_btn.clicked.connect(self._on_restore_clicked)
        self.delete_perm_btn.clicked.connect(self._on_delete_perm_clicked)
        self.empty_trash_btn.clicked.connect(self._on_empty_trash_clicked)
        self.undo_btn.clicked.connect(self._on_undo_trash_clicked)
        self.undo_dismiss_btn.clicked.connect(self._dismiss_undo_banner)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        self._apply_icons()
        self._set_detail_visible(False)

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
        self.copy_pw_btn.setIcon(themed_icon("copy", theme, on_accent=True, size=16))
        self.copy_user_btn.setIcon(themed_icon("copy", theme, size=16))
        self.copy_notes_btn.setIcon(themed_icon("copy", theme, size=16))
        self.copy_totp_btn.setIcon(themed_icon("copy", theme, size=15))
        self.unlock_sensitive_btn.setIcon(themed_icon("key", theme, size=15))
        self.edit_btn.setIcon(themed_icon("edit", theme, size=16))
        self.trash_btn.setIcon(themed_icon("trash", theme, size=16))
        self.restore_btn.setIcon(themed_icon("restore", theme, size=16))
        self.delete_perm_btn.setIcon(themed_icon("trash", theme, on_accent=True, size=16))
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

    def mask_sensitive_fields(self) -> None:
        """Force password, TOTP, and secure notes back to masked state cleanly."""
        self.detail_pw_field.set_masked(True)
        self.refresh_selected_detail()

    def refresh_selected_detail(self) -> None:
        """Refresh the detail pane for the currently selected entry if available."""
        entry = self._selected_entry()
        if entry is not None:
            self._populate_detail(entry)

    def _is_sensitive_locked(self) -> bool:
        return self._session is not None and self._session.requires_sensitive_reauth()

    def _on_unlock_sensitive_clicked(self) -> None:
        if self._authorize_sensitive_access():
            self.refresh_selected_detail()

    def _authorize_sensitive_access(self) -> bool:
        if self._session is None or self._session.is_locked:
            return False
        if not self._session.requires_sensitive_reauth():
            return True
        if self._authorize_sensitive_cb is None:
            return False
        return bool(self._authorize_sensitive_cb())

    def _verify_protected_action(self, prompt_key: str) -> bool:
        if self._session is None or self._session.is_locked:
            return False
        if self._verify_action_cb is None:
            return False
        return bool(self._verify_action_cb(prompt_key))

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

    def _on_undo_trash_clicked(self) -> None:
        """Restore the most recently trashed entry immediately with zero re-auth."""
        entry_id = self._last_trashed_entry_id
        if self._session is None or self._session.is_locked or not entry_id:
            self._dismiss_undo_banner()
            return
        try:
            self._entries.restore_entry(self._session, entry_id)
        except StorageError:
            self._dismiss_undo_banner()
            self.refresh_entries()
            return
        self._dismiss_undo_banner()
        self.refresh_entries(select_entry_id=entry_id)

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
        self.table.setHorizontalHeaderLabels(
            [
                t("vault.col_title"),
                t("vault.col_category"),
                t("vault.col_username"),
                t("vault.col_url"),
                t("vault.col_updated"),
            ]
        )
        self.detail_header_lbl.setText(t("vault.detail_title"))
        self.detail_empty_lbl.setText(t("vault.detail_empty"))
        self.detail_favorite_badge.setText(f"★ {t('vault.detail_favorite_badge')}")
        self.detail_tags_lbl.setText(t("vault.detail_tags_label"))
        self.detail_user_lbl.setText(t("vault.detail_username_label"))
        self.detail_pw_lbl.setText(t("vault.detail_password_label"))
        self.detail_url_lbl.setText(t("vault.detail_url_label"))
        self.detail_notes_lbl.setText(t("vault.detail_notes_label"))
        self.detail_actions_lbl.setText(t("vault.detail_actions_label"))
        empty_placeholder = t("vault.empty_value_placeholder")
        self.detail_user_val.setPlaceholderText(empty_placeholder)
        self.detail_pw_field.line_edit.setPlaceholderText(empty_placeholder)
        self.detail_url_val.setPlaceholderText(empty_placeholder)
        self.detail_notes_val.setPlaceholderText(empty_placeholder)
        self.detail_meta_created_lbl.setText(t("vault.meta_created"))
        self.detail_meta_updated_lbl.setText(t("vault.meta_updated"))
        self.detail_meta_pw_updated_lbl.setText(t("vault.meta_pw_updated"))
        self.detail_meta_cipher_lbl.setText(t("vault.meta_cipher"))
        self.undo_btn.setText(t("vault.undo_btn"))
        self.undo_dismiss_btn.setToolTip(t("app.close"))
        if self._last_trashed_entry_id is not None:
            self.undo_lbl.setText(t("vault.undo_trashed_msg", title=self._last_trashed_title))
        self.copy_pw_btn.setText(t("vault.copy_pw_btn"))
        self.copy_pw_btn.setToolTip("")
        self.copy_user_btn.setText(t("vault.copy_user_btn"))
        self.copy_user_btn.setToolTip("")
        self.copy_notes_btn.setText(t("vault.copy_notes_btn"))
        self.unlock_sensitive_btn.setText(t("vault.unlock_sensitive_btn"))
        self.detail_totp_lbl.setText(t("vault.totp_label"))
        self.copy_totp_btn.setText(t("vault.copy_totp_btn"))
        self.edit_btn.setText(t("vault.edit_btn"))
        self.trash_btn.setText(t("vault.trash_btn"))
        self.restore_btn.setText(t("vault.restore_btn"))
        self.delete_perm_btn.setText(t("vault.delete_perm_btn"))
        self.categories_hdr_lbl.setText(t("vault.categories_header"))
        self.add_category_btn.setToolTip(t("vault.add_category_tooltip"))
        self.add_category_btn.setAccessibleName(t("vault.add_category_title"))
        self.detail_reauth_hint_lbl.setText(t("vault.quick_reauth_hint"))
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
        self.table.setUpdatesEnabled(False)
        self.table.blockSignals(True)
        target_row = 0
        try:
            self.table.clearSelection()
            self.table.setRowCount(len(self._summaries))
            for row_idx, summary in enumerate(self._summaries):
                if select_entry_id is not None and summary.entry_id == select_entry_id:
                    target_row = row_idx
                star = "★ " if summary.favorite else ""
                cat_text = format_category_label(summary.category, self._translator.t)
                vals = (
                    f"{star}{summary.title}",
                    cat_text,
                    summary.username,
                    summary.url,
                    _format_display_timestamp(summary.updated_at),
                )
                for col_idx, val in enumerate(vals):
                    cell = QTableWidgetItem(val)
                    cell.setToolTip(val)
                    if col_idx == 0:
                        cell.setData(Qt.ItemDataRole.UserRole, summary.entry_id)
                    self.table.setItem(row_idx, col_idx, cell)
        finally:
            self.table.blockSignals(False)
            self.table.setUpdatesEnabled(True)

        if not self._summaries:
            self._selected_entry_id = None
            self._set_detail_visible(False)
        else:
            self.table.selectRow(target_row)
            self._on_table_selection_changed()

    def _on_table_selection_changed(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or self._session is None:
            self._selected_entry_id = None
            self._set_detail_visible(False)
            return
        row_idx = rows[0].row()
        first_item = self.table.item(row_idx, 0)
        if first_item is None:
            return
        entry_id = str(first_item.data(Qt.ItemDataRole.UserRole))
        self._selected_entry_id = entry_id
        entry = self._session.get_entry(entry_id)
        if entry is None:
            self._set_detail_visible(False)
            return
        self._populate_detail(entry)

    def _render_tag_chips(self, tags: list[str]) -> None:
        while self._detail_tags_flow.count():
            item = self._detail_tags_flow.takeAt(0)
            if item is not None:
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
        self._detail_tag_chips.clear()
        cleaned = [tag.strip() for tag in tags if tag.strip()]
        for tag in cleaned:
            chip = QLabel(f"#{tag}", self.detail_tags_host)
            chip.setObjectName("DetailTagChip")
            self._detail_tags_flow.addWidget(chip)
            self._detail_tag_chips.append(chip)
        has_tags = bool(cleaned)
        self.detail_tags_lbl.setVisible(has_tags)
        self.detail_tags_host.setVisible(has_tags)

    def _set_detail_visible(self, visible: bool) -> None:
        self.detail_empty_lbl.setVisible(not visible)
        show_reauth_hint = (
            visible
            and self._session is not None
            and not self._session.is_locked
            and self._session.unlocked_via_quick_unlock
        )
        self.detail_reauth_hint_lbl.setVisible(show_reauth_hint)
        self.unlock_sensitive_btn.setVisible(visible and self._is_sensitive_locked())
        if not visible:
            self.detail_favorite_badge.hide()
            self.detail_tags_lbl.hide()
            self.detail_tags_host.hide()
            self.detail_totp_widget.hide()
        for widget in (
            self.detail_title_val,
            self.detail_badges_host,
            self.detail_sep_top,
            self.detail_user_group,
            self.detail_pw_group,
            self.detail_url_group,
            self.detail_notes_group,
            self.detail_sep_actions,
            self.detail_actions_lbl,
            self.copy_actions_host,
            self.crud_actions_host,
            self.detail_sep_meta,
            self.detail_meta_card,
        ):
            widget.setVisible(visible)

    def _populate_detail(self, entry: VaultEntry) -> None:
        self._set_detail_visible(True)
        sensitive_locked = self._is_sensitive_locked()
        self.detail_title_val.setText(entry.title)
        self.detail_cat_val.setText(format_category_label(entry.category, self._translator.t))
        self.detail_favorite_badge.setVisible(entry.favorite)
        self._render_tag_chips(entry.tags)
        self.detail_user_val.setText(entry.username)
        # Never load plaintext saved passwords into detail widgets
        self.detail_pw_field.set_text("••••••••••••" if entry.password else "")
        self.detail_url_val.setText(entry.url)
        if sensitive_locked:
            self.detail_notes_val.setPlainText(
                self._translator.t("vault.notes_locked_placeholder") if entry.notes else ""
            )
        else:
            self.detail_notes_val.setPlainText(entry.notes)
        self._refresh_totp_widget(entry)
        self.detail_meta_created_val.setText(_format_display_timestamp(entry.created_at))
        self.detail_meta_updated_val.setText(_format_display_timestamp(entry.updated_at))
        self.detail_meta_pw_updated_val.setText(
            _format_display_timestamp(entry.password_updated_at)
        )
        self.detail_meta_cipher_val.setText(_format_cipher_name(entry.cipher_id))
        in_trash = entry.deleted_at is not None
        self.trash_btn.setVisible(not in_trash)
        self.restore_btn.setVisible(in_trash)
        self.delete_perm_btn.setVisible(in_trash)

    def _refresh_totp_widget(self, entry: VaultEntry) -> None:
        if not entry.totp_secret:
            self.detail_totp_widget.hide()
            self.detail_totp_val.clear()
            return
        if self._is_sensitive_locked():
            self.detail_totp_val.setText("••••••")
            self.detail_totp_widget.show()
            return
        try:
            totp = generate_totp(entry.totp_secret)
            self.detail_totp_val.setText(f"{totp.code} ({totp.remaining_seconds}s)")
            self.detail_totp_widget.show()
        except CryptoError:
            self.detail_totp_widget.hide()
            self.detail_totp_val.clear()

    def _selected_entry(self) -> VaultEntry | None:
        if self._session is None or self._selected_entry_id is None:
            return None
        return self._session.get_entry(self._selected_entry_id)

    def _on_new_clicked(self) -> None:
        if self._session is not None:
            self.open_entry_editor_requested.emit(None)

    def _on_edit_clicked(self) -> None:
        entry = self._selected_entry()
        if entry is not None:
            self.open_entry_editor_requested.emit(entry)

    def _on_copy_totp(self) -> None:
        entry = self._selected_entry()
        if entry is None or not entry.totp_secret:
            return
        if not self._authorize_sensitive_access():
            return
        try:
            totp = generate_totp(entry.totp_secret)
            self.copy_secret_requested.emit(totp.code)
        except CryptoError:
            pass

    def _on_copy_password(self) -> None:
        entry = self._selected_entry()
        if entry is None or not entry.password:
            return
        if not self._authorize_sensitive_access():
            return
        self.copy_secret_requested.emit(entry.password)

    def _on_copy_username(self) -> None:
        entry = self._selected_entry()
        if entry is not None and entry.username:
            self.copy_secret_requested.emit(entry.username)

    def _on_copy_notes(self) -> None:
        entry = self._selected_entry()
        if entry is None or not entry.notes:
            return
        if not self._authorize_sensitive_access():
            return
        self.copy_secret_requested.emit(entry.notes)

    def _on_soft_delete_clicked(self) -> None:
        entry = self._selected_entry()
        if self._session is None or self._session.is_locked or entry is None:
            return
        if not self._verify_protected_action("sensitive_auth.prompt_move_trash"):
            return
        if self._session is None or self._session.is_locked:
            return
        entry_id = entry.entry_id
        entry_title = entry.title
        self._entries.soft_delete_entry(self._session, entry_id)
        self._show_undo_banner(entry_id, entry_title)
        self.refresh_entries()

    def _on_restore_clicked(self) -> None:
        entry = self._selected_entry()
        if self._session is None or self._session.is_locked or entry is None:
            return
        self._entries.restore_entry(self._session, entry.entry_id)
        if self._last_trashed_entry_id == entry.entry_id:
            self._dismiss_undo_banner()
        self.refresh_entries()

    def _on_delete_perm_clicked(self) -> None:
        entry = self._selected_entry()
        if self._session is None or self._session.is_locked or entry is None:
            return
        ans = QMessageBox.question(
            self,
            self._translator.t("vault.delete_perm_btn"),
            self._translator.t("vault.confirm_delete_perm"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        if not self._verify_protected_action("sensitive_auth.prompt_delete_perm"):
            return
        if self._session is None or self._session.is_locked:
            return
        entry_id = entry.entry_id
        self._entries.delete_entry_permanently(self._session, entry_id)
        if self._last_trashed_entry_id == entry_id:
            self._dismiss_undo_banner()
        self.refresh_entries()

    def _on_empty_trash_clicked(self) -> None:
        if self._session is None or self._session.is_locked:
            return
        if not any(entry.deleted_at is not None for entry in self._session.list_entries()):
            return
        ans = QMessageBox.question(
            self,
            self._translator.t("vault.empty_trash_btn"),
            self._translator.t("vault.confirm_empty_trash"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        if not self._verify_protected_action("sensitive_auth.prompt_empty_trash"):
            return
        if self._session is None or self._session.is_locked:
            return
        self._entries.empty_trash(self._session)
        self._dismiss_undo_banner()
        self.refresh_entries()

    def clear_sensitive_ui(self) -> None:
        """Clear table rows, search bar, and secret detail widgets immediately on lock."""
        self._summaries = []
        self._selected_entry_id = None
        self._dismiss_undo_banner()
        self.search_edit.clear()
        self.table.setRowCount(0)
        self.detail_title_val.clear()
        self.detail_cat_val.clear()
        self._render_tag_chips([])
        self.detail_user_val.clear()
        self.detail_pw_field.clear_secret()
        self.detail_totp_val.clear()
        self.detail_totp_widget.hide()
        self.detail_url_val.clear()
        self.detail_notes_val.clear()
        self.detail_meta_created_val.clear()
        self.detail_meta_updated_val.clear()
        self.detail_meta_pw_updated_val.clear()
        self.detail_meta_cipher_val.clear()
        self.copy_toast.reset()
        self._set_detail_visible(False)

    def show_dialog_safely(self, dialog: QDialog) -> int:
        """Helper to execute modal dialogs cleanly."""
        return dialog.exec()
