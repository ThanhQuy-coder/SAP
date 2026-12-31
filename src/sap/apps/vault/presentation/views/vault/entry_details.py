"""Display the current entry without retaining the entry or session."""

from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from sap.apps.vault.core.models import (
    CipherAlgorithm,
    VaultEntry,
)
from sap.apps.vault.presentation.views.category_helpers import (
    format_category_label,
)
from sap.apps.vault.presentation.views.vault.display import format_display_timestamp
from sap.presentation.components import (
    FlowLayout,
    PasswordField,
    block_manual_copy,
)
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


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


class EntryDetails(QFrame):
    def __init__(self, translator: Translator, theme_name: str, parent: QWidget) -> None:
        super().__init__(parent)
        self._translator = translator
        self._detail_tag_chips: list[QLabel] = []
        self.setObjectName("Card")
        self.setMinimumWidth(0)
        detail_outer = QVBoxLayout(self)
        detail_outer.setContentsMargins(0, 0, 0, 0)

        detail_scroll = QScrollArea(self)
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

    def retranslate_ui(self) -> None:
        t = self._translator.t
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
        self.copy_pw_btn.setText(t("vault.copy_pw_btn"))
        self.copy_pw_btn.setToolTip("")
        self.copy_user_btn.setText(t("vault.copy_user_btn"))
        self.copy_user_btn.setToolTip("")
        self.copy_notes_btn.setText(t("vault.copy_notes_btn"))
        self.edit_btn.setText(t("vault.edit_btn"))
        self.trash_btn.setText(t("vault.trash_btn"))
        self.restore_btn.setText(t("vault.restore_btn"))
        self.delete_perm_btn.setText(t("vault.delete_perm_btn"))

    def apply_icons(self, theme: str) -> None:
        self.copy_pw_btn.setIcon(themed_icon("copy", theme, on_accent=True, size=16))
        self.copy_user_btn.setIcon(themed_icon("copy", theme, size=16))
        self.copy_notes_btn.setIcon(themed_icon("copy", theme, size=16))
        self.edit_btn.setIcon(themed_icon("edit", theme, size=16))
        self.trash_btn.setIcon(themed_icon("trash", theme, size=16))
        self.restore_btn.setIcon(themed_icon("restore", theme, size=16))
        self.delete_perm_btn.setIcon(themed_icon("trash", theme, on_accent=True, size=16))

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

    def set_detail_visible(self, visible: bool) -> None:
        self.detail_empty_lbl.setVisible(not visible)
        if not visible:
            self.detail_favorite_badge.hide()
            self.detail_tags_lbl.hide()
            self.detail_tags_host.hide()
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

    def populate(self, entry: VaultEntry) -> None:
        self.set_detail_visible(True)
        self.detail_title_val.setText(entry.title)
        self.detail_cat_val.setText(format_category_label(entry.category, self._translator.t))
        self.detail_favorite_badge.setVisible(entry.favorite)
        self._render_tag_chips(entry.tags)
        self.detail_user_val.setText(entry.username)
        # Never load plaintext saved passwords into detail widgets
        self.detail_pw_field.set_text("••••••••••••" if entry.password else "")
        self.detail_url_val.setText(entry.url)
        self.detail_notes_val.setPlainText(entry.notes)
        self.detail_meta_created_val.setText(format_display_timestamp(entry.created_at))
        self.detail_meta_updated_val.setText(format_display_timestamp(entry.updated_at))
        self.detail_meta_pw_updated_val.setText(format_display_timestamp(entry.password_updated_at))
        self.detail_meta_cipher_val.setText(_format_cipher_name(entry.cipher_id))
        in_trash = entry.deleted_at is not None
        self.trash_btn.setVisible(not in_trash)
        self.restore_btn.setVisible(in_trash)
        self.delete_perm_btn.setVisible(in_trash)

    def clear_sensitive_ui(self) -> None:
        self.detail_title_val.clear()
        self.detail_cat_val.clear()
        self._render_tag_chips([])
        self.detail_user_val.clear()
        self.detail_pw_field.clear_secret()
        self.detail_url_val.clear()
        self.detail_notes_val.clear()
        self.detail_meta_created_val.clear()
        self.detail_meta_updated_val.clear()
        self.detail_meta_pw_updated_val.clear()
        self.detail_meta_cipher_val.clear()
        self.set_detail_visible(False)
