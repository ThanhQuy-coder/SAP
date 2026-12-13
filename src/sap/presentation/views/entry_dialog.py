"""Dialog for creating or editing an encrypted VaultEntry."""

from __future__ import annotations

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
from sap.core.models import EntryCategory, VaultEntry
from sap.presentation.components import PasswordField, StrengthMeter
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon
from sap.presentation.views.generator_dialog import GeneratorDialog


@dataclass(frozen=True, slots=True)
class EntryFormData:
    """Validated values captured from EntryDialog."""

    title: str
    category: EntryCategory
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
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._clipboard = clipboard_service
        self._theme_name = theme_name
        self._is_edit = existing is not None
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
        self.category_combo = QComboBox(form_host)
        for cat in EntryCategory:
            self.category_combo.addItem("", cat.value)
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
        form.addRow(self.category_lbl, self.category_combo)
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
            idx = self.category_combo.findData(existing.category.value)
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)
            self.tags_edit.setText(", ".join(existing.tags))
            self.username_edit.setText(existing.username)
            self.password_field.set_text(existing.password)
            self.url_edit.setText(existing.url)
            self.totp_edit.setText(existing.totp_secret)
            self.notes_edit.setPlainText(existing.notes)
            self.favorite_chk.setChecked(existing.favorite)
            self.strength_meter.update_for_password(existing.password)

        self.password_field.text_changed.connect(self.strength_meter.update_for_password)
        self.generate_btn.clicked.connect(self._open_generator)
        self.cancel_btn.clicked.connect(self.reject)
        self.save_btn.clicked.connect(self._on_save)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Update labels and category item text."""
        t = self._translator.t
        self.setWindowTitle(t("entry.edit_title" if self._is_edit else "entry.create_title"))
        self.title_lbl.setText(t("entry.title_label"))
        self.category_lbl.setText(t("entry.category_label"))
        self.tags_lbl.setText(t("entry.tags_label"))
        self.tags_edit.setPlaceholderText(t("entry.tags_placeholder"))
        self.username_lbl.setText(t("entry.username_label"))
        self.password_lbl.setText(t("entry.password_label"))
        self.generate_btn.setText(t("entry.generate_btn"))
        self.url_lbl.setText(t("entry.url_label"))
        self.totp_lbl.setText(t("entry.totp_label"))
        self.totp_edit.setPlaceholderText(t("entry.totp_placeholder"))
        self.notes_lbl.setText(t("entry.notes_label"))
        self.favorite_chk.setText(t("entry.favorite_label"))
        self.cancel_btn.setText(t("app.cancel"))
        self.save_btn.setText(t("app.save"))
        for idx in range(self.category_combo.count()):
            cat_raw = self.category_combo.itemData(idx)
            if isinstance(cat_raw, str) and cat_raw:
                self.category_combo.setItemText(idx, t(f"vault.category.{cat_raw}"))

    def _open_generator(self) -> None:
        dlg = GeneratorDialog(
            self._translator,
            self._clipboard,
            theme_name=self._theme_name,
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
        try:
            category = EntryCategory(str(cat_raw))
        except ValueError:
            category = EntryCategory.WEB
        tags = [t.strip() for t in self.tags_edit.text().split(",") if t.strip()]
        self.form_data = EntryFormData(
            title=title,
            category=category,
            tags=tags,
            username=self.username_edit.text().strip(),
            password=self.password_field.text(),
            url=self.url_edit.text().strip(),
            notes=self.notes_edit.toPlainText(),
            favorite=self.favorite_chk.isChecked(),
            totp_secret=self.totp_edit.text().strip(),
        )
        self.accept()
