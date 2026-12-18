"""Dialog for creating or editing an encrypted VaultEntry."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from sap.application import ClipboardService
from sap.core.models import EntryCategory, VaultEntry, normalize_category
from sap.presentation.components import PasswordField, StrengthMeter
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon
from sap.presentation.views.category_helpers import (
    category_item_data,
    format_category_label,
    prompt_custom_category,
)
from sap.presentation.views.generator_dialog import GeneratorDialog


@dataclass(frozen=True, slots=True)
class EntryFormData:
    """Validated values captured from EntryDialog."""

    title: str
    category: EntryCategory | str
    tags: list[str]
    username: str
    password: str
    url: str
    notes: str
    favorite: bool
    totp_secret: str


class EntryDialog(QDialog):
    """Modal editor for adding or updating an account entry."""

    def __init__(
        self,
        translator: Translator,
        clipboard_service: ClipboardService,
        theme_name: str = "dark",
        existing: VaultEntry | None = None,
        categories: Sequence[EntryCategory | str] | None = None,
        initial_category: EntryCategory | str | None = None,
        authorize_sensitive_cb: Callable[[], bool] | None = None,
        verify_action_cb: Callable[[str], bool] | None = None,
        on_copy_secret: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._clipboard = clipboard_service
        self._theme_name = theme_name
        self._authorize_sensitive_cb = authorize_sensitive_cb
        self._verify_action_cb = verify_action_cb
        self._on_copy_secret = on_copy_secret
        self._is_edit = existing is not None
        self._existing_password = existing.password if existing is not None else ""
        self._existing_totp_secret = existing.totp_secret if existing is not None else ""
        self.form_data: EntryFormData | None = None

        self.setMinimumSize(500, 480)
        self.resize(580, 640)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        form_host = QWidget(scroll)
        form = QFormLayout(form_host)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setContentsMargins(2, 2, 6, 2)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)

        self.title_edit = QLineEdit(form_host)
        cat_container = QWidget(form_host)
        cat_container.setObjectName("TransparentRow")
        cat_row = QHBoxLayout(cat_container)
        cat_row.setContentsMargins(0, 0, 0, 0)
        cat_row.setSpacing(8)
        self.category_combo = QComboBox(cat_container)
        all_cats: list[EntryCategory | str] = list(
            categories if categories is not None else EntryCategory
        )
        if existing is not None and all(
            category_item_data(c).casefold() != category_item_data(existing.category).casefold()
            for c in all_cats
        ):
            all_cats.append(existing.category)
        if initial_category is not None and all(
            category_item_data(c).casefold() != category_item_data(initial_category).casefold()
            for c in all_cats
        ):
            all_cats.append(initial_category)
        for cat in all_cats:
            self.category_combo.addItem("", category_item_data(cat))
        self.add_category_btn = QPushButton(cat_container)
        self.add_category_btn.setObjectName("IconButton")
        self.add_category_btn.setIcon(themed_icon("plus", theme_name, size=16))
        self.add_category_btn.setIconSize(QSize(16, 16))
        self.add_category_btn.setFixedWidth(38)
        self.add_category_btn.setMinimumHeight(34)
        cat_row.addWidget(self.category_combo, stretch=1)
        cat_row.addWidget(self.add_category_btn)
        self.tags_edit = QLineEdit(form_host)
        self.username_edit = QLineEdit(form_host)

        pw_container = QWidget(form_host)
        pw_container.setObjectName("TransparentRow")
        pw_row = QHBoxLayout(pw_container)
        pw_row.setContentsMargins(0, 0, 0, 0)
        pw_row.setSpacing(8)
        self.password_field = PasswordField(
            translator,
            theme_name=theme_name,
            parent=pw_container,
        )
        if existing is not None and self._existing_password:
            self.password_field.set_reveal_allowed(False)
        self.generate_btn = QPushButton(pw_container)
        self.generate_btn.setIcon(themed_icon("key", theme_name, size=15))
        self.generate_btn.setIconSize(QSize(15, 15))
        self.generate_btn.setMinimumHeight(34)
        pw_row.addWidget(self.password_field, stretch=1)
        pw_row.addWidget(self.generate_btn)

        self.strength_meter = StrengthMeter(translator, theme_name=theme_name, parent=form_host)
        self.url_edit = QLineEdit(form_host)
        self.totp_edit = QLineEdit(form_host)
        self.notes_edit = QPlainTextEdit(form_host)
        self.notes_edit.setMinimumHeight(80)
        self.notes_edit.setMaximumHeight(110)
        self.favorite_chk = QCheckBox(form_host)

        self.title_lbl = QLabel(form_host)
        self.category_lbl = QLabel(form_host)
        self.tags_lbl = QLabel(form_host)
        self.username_lbl = QLabel(form_host)
        self.password_lbl = QLabel(form_host)
        self.url_lbl = QLabel(form_host)
        self.totp_lbl = QLabel(form_host)
        self.notes_lbl = QLabel(form_host)

        form.addRow(self.title_lbl, self.title_edit)
        form.addRow(self.category_lbl, cat_container)
        form.addRow(self.tags_lbl, self.tags_edit)
        form.addRow(self.username_lbl, self.username_edit)
        form.addRow(self.password_lbl, pw_container)
        form.addRow("", self.strength_meter)
        form.addRow(self.url_lbl, self.url_edit)
        form.addRow(self.totp_lbl, self.totp_edit)
        form.addRow(self.notes_lbl, self.notes_edit)
        form.addRow("", self.favorite_chk)
        scroll.setWidget(form_host)
        root.addWidget(scroll, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()
        self.cancel_btn = QPushButton(self)
        self.cancel_btn.setIcon(themed_icon("x", theme_name, size=16))
        self.cancel_btn.setIconSize(QSize(16, 16))
        self.cancel_btn.setMinimumHeight(36)
        self.save_btn = QPushButton(self)
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setIcon(themed_icon("check", theme_name, on_accent=True, size=16))
        self.save_btn.setIconSize(QSize(16, 16))
        self.save_btn.setMinimumHeight(36)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.save_btn)
        root.addLayout(btn_row)

        if existing is not None:
            self.title_edit.setText(existing.title)
            self._select_category(existing.category)
            self.tags_edit.setText(", ".join(existing.tags))
            self.username_edit.setText(existing.username)
            # Never populate or allow revealing previously saved passwords
            self.url_edit.setText(existing.url)
            self.notes_edit.setPlainText(existing.notes)
            self.favorite_chk.setChecked(existing.favorite)
            self.strength_meter.update_for_password(self._existing_password)
        elif initial_category is not None:
            self._select_category(initial_category)

        self.add_category_btn.clicked.connect(self._on_add_custom_category)
        self.password_field.text_changed.connect(self._on_password_text_changed)
        self.generate_btn.clicked.connect(self._open_generator)
        self.cancel_btn.clicked.connect(self.reject)
        self.save_btn.clicked.connect(self._on_save)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def _select_category(self, category: EntryCategory | str) -> None:
        target = category_item_data(normalize_category(category)).casefold()
        for idx in range(self.category_combo.count()):
            data = self.category_combo.itemData(idx)
            if isinstance(data, str) and data.casefold() == target:
                self.category_combo.setCurrentIndex(idx)
                return

    def _on_add_custom_category(self) -> None:
        resolved = prompt_custom_category(self, self._translator)
        if resolved is None:
            return
        slug = category_item_data(resolved)
        for idx in range(self.category_combo.count()):
            existing = self.category_combo.itemData(idx)
            if isinstance(existing, str) and existing.casefold() == slug.casefold():
                self.category_combo.setCurrentIndex(idx)
                return
        self.category_combo.addItem(format_category_label(resolved, self._translator.t), slug)
        self.category_combo.setCurrentIndex(self.category_combo.count() - 1)

    def _on_password_text_changed(self, text: str) -> None:
        if self._is_edit and self._existing_password:
            if text:
                self.password_field.set_reveal_allowed(True)
                self.strength_meter.update_for_password(text)
            else:
                self.password_field.set_reveal_allowed(False)
                self.strength_meter.update_for_password(self._existing_password)
        else:
            self.strength_meter.update_for_password(text)

    def mask_sensitive_ui(self) -> None:
        """Re-mask the entry password field cleanly when the re-auth window expires."""
        self.password_field.set_masked(True)

    def clear_sensitive_ui(self) -> None:
        """Clear sensitive widgets when closing on vault lock."""
        self._existing_password = ""
        self._existing_totp_secret = ""
        self.password_field.clear_secret()
        self.totp_edit.clear()
        self.notes_edit.clear()

    def retranslate_ui(self) -> None:
        """Update labels and category item text."""
        t = self._translator.t
        self.setWindowTitle(t("entry.edit_title" if self._is_edit else "entry.create_title"))
        self.title_lbl.setText(t("entry.title_label"))
        self.category_lbl.setText(t("entry.category_label"))
        self.add_category_btn.setToolTip(t("vault.add_category_tooltip"))
        self.add_category_btn.setAccessibleName(t("vault.add_category_title"))
        self.tags_lbl.setText(t("entry.tags_label"))
        self.tags_edit.setPlaceholderText(t("entry.tags_placeholder"))
        self.username_lbl.setText(t("entry.username_label"))
        self.password_lbl.setText(t("entry.password_label"))
        self.password_field.line_edit.setPlaceholderText(
            t("entry.saved_password_placeholder")
            if self._is_edit and self._existing_password
            else ""
        )
        self.generate_btn.setText(t("entry.generate_btn"))
        self.url_lbl.setText(t("entry.url_label"))
        self.totp_lbl.setText(t("entry.totp_label"))
        self.totp_edit.setPlaceholderText(
            t("entry.saved_totp_placeholder")
            if self._is_edit and self._existing_totp_secret
            else t("entry.totp_placeholder")
        )
        self.notes_lbl.setText(t("entry.notes_label"))
        self.favorite_chk.setText(t("entry.favorite_label"))
        self.cancel_btn.setText(t("app.cancel"))
        self.save_btn.setText(t("app.save"))
        for idx in range(self.category_combo.count()):
            cat_raw = self.category_combo.itemData(idx)
            if isinstance(cat_raw, str) and cat_raw:
                self.category_combo.setItemText(idx, format_category_label(cat_raw, t))

    def _open_generator(self) -> None:
        dlg = GeneratorDialog(
            self._translator,
            self._clipboard,
            theme_name=self._theme_name,
            on_copy_secret=self._on_copy_secret,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_password:
            self.password_field.set_text(dlg.selected_password)
            self.strength_meter.update_for_password(dlg.selected_password)

    def _on_save(self) -> None:
        title = self.title_edit.text().strip()
        if not title:
            QMessageBox.warning(
                self,
                self._translator.t("errors.title"),
                self._translator.t("entry.title_required"),
            )
            return

        cat_raw = self.category_combo.currentData()
        category = normalize_category(str(cat_raw)) if cat_raw is not None else EntryCategory.WEB
        tags = [t.strip() for t in self.tags_edit.text().split(",") if t.strip()]
        typed_pw = self.password_field.text()
        final_pw = typed_pw if typed_pw else (self._existing_password if self._is_edit else "")
        typed_totp = self.totp_edit.text().strip()
        final_totp = (
            typed_totp if typed_totp else (self._existing_totp_secret if self._is_edit else "")
        )
        secret_changed = self._is_edit and (
            final_pw != self._existing_password or final_totp != self._existing_totp_secret
        )
        if (
            secret_changed
            and self._verify_action_cb is not None
            and not self._verify_action_cb("sensitive_auth.prompt_edit_secret")
        ):
            return
        self.form_data = EntryFormData(
            title=title,
            category=category,
            tags=tags,
            username=self.username_edit.text().strip(),
            password=final_pw,
            url=self.url_edit.text().strip(),
            notes=self.notes_edit.toPlainText(),
            favorite=self.favorite_chk.isChecked(),
            totp_secret=final_totp,
        )
        self.accept()
