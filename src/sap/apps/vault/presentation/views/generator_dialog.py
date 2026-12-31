"""Password and Diceware passphrase generator dialog."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from sap.apps.vault.application import ClipboardService
from sap.apps.vault.core.password import (
    PassphraseGenConfig,
    PasswordGenConfig,
    generate_passphrase,
    generate_password,
    parse_wordlist,
)
from sap.infrastructure.resources import resource_path
from sap.presentation.components import FlowLayout, StrengthMeter
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


class GeneratorDialog(QDialog):
    """Generates CSPRNG random passwords or Diceware passphrases with live strength meter."""

    def __init__(
        self,
        translator: Translator,
        clipboard_service: ClipboardService,
        theme_name: str = "dark",
        on_copy_secret: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._clipboard = clipboard_service
        self._theme_name = theme_name
        self._on_copy_secret = on_copy_secret
        self._wordlist = parse_wordlist(
            resource_path("assets/wordlists/diceware_en.txt").read_text(encoding="utf-8")
        )
        self.selected_password: str = ""

        self.setMinimumSize(460, 440)
        self.resize(520, 510)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget(scroll)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 4, 0)
        content_layout.setSpacing(10)

        self.tabs = QTabWidget(content)
        self.random_tab = QWidget(self.tabs)
        self.phrase_tab = QWidget(self.tabs)

        # Random tab
        rand_form = QFormLayout(self.random_tab)
        rand_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        rand_form.setContentsMargins(14, 14, 14, 14)
        rand_form.setHorizontalSpacing(14)
        rand_form.setVerticalSpacing(8)
        self.length_spin = QSpinBox(self.random_tab)
        self.length_spin.setRange(8, 128)
        self.length_spin.setValue(16)
        self.chk_upper = QCheckBox(self.random_tab)
        self.chk_upper.setChecked(True)
        self.chk_lower = QCheckBox(self.random_tab)
        self.chk_lower.setChecked(True)
        self.chk_digits = QCheckBox(self.random_tab)
        self.chk_digits.setChecked(True)
        self.chk_symbols = QCheckBox(self.random_tab)
        self.chk_symbols.setChecked(True)
        self.chk_ambiguous = QCheckBox(self.random_tab)

        self.length_label = QLabel(self.random_tab)
        rand_form.addRow(self.length_label, self.length_spin)
        rand_form.addRow(self.chk_upper)
        rand_form.addRow(self.chk_lower)
        rand_form.addRow(self.chk_digits)
        rand_form.addRow(self.chk_symbols)
        rand_form.addRow(self.chk_ambiguous)

        # Passphrase tab
        phrase_form = QFormLayout(self.phrase_tab)
        phrase_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        phrase_form.setContentsMargins(14, 14, 14, 14)
        phrase_form.setHorizontalSpacing(14)
        phrase_form.setVerticalSpacing(10)
        self.words_spin = QSpinBox(self.phrase_tab)
        self.words_spin.setRange(4, 10)
        self.words_spin.setValue(5)
        self.sep_combo = QComboBox(self.phrase_tab)
        self.sep_combo.addItems(["-", "_", " ", "."])
        self.chk_capitalize = QCheckBox(self.phrase_tab)
        self.words_label = QLabel(self.phrase_tab)
        self.sep_label = QLabel(self.phrase_tab)
        phrase_form.addRow(self.words_label, self.words_spin)
        phrase_form.addRow(self.sep_label, self.sep_combo)
        phrase_form.addRow(self.chk_capitalize)

        self.tabs.addTab(self.random_tab, "")
        self.tabs.addTab(self.phrase_tab, "")
        content_layout.addWidget(self.tabs)

        # Output & strength
        self.result_label = QLabel(content)
        self.result_edit = QLineEdit(content)
        self.result_edit.setReadOnly(True)
        self.strength_meter = StrengthMeter(translator, theme_name=theme_name, parent=content)

        content_layout.addWidget(self.result_label)
        content_layout.addWidget(self.result_edit)
        content_layout.addWidget(self.strength_meter)
        content_layout.addStretch()

        scroll.setWidget(content)
        root.addWidget(scroll, stretch=1)

        btn_host = QWidget(self)
        btn_host.setObjectName("TransparentRow")
        btn_flow = FlowLayout(btn_host, margin=0, h_spacing=8, v_spacing=8)
        self.regen_btn = QPushButton(btn_host)
        self.regen_btn.setIcon(themed_icon("refresh", theme_name, size=16))
        self.copy_btn = QPushButton(btn_host)
        self.copy_btn.setIcon(themed_icon("copy", theme_name, size=16))
        self.use_btn = QPushButton(btn_host)
        self.use_btn.setObjectName("PrimaryButton")
        self.use_btn.setIcon(themed_icon("check", theme_name, on_accent=True, size=16))
        self.close_btn = QPushButton(btn_host)
        self.close_btn.setIcon(themed_icon("x", theme_name, size=16))

        for btn in (self.regen_btn, self.copy_btn, self.use_btn, self.close_btn):
            btn.setIconSize(QSize(16, 16))
            btn.setMinimumHeight(34)
            btn_flow.addWidget(btn)
        root.addWidget(btn_host)

        # Wiring
        self.tabs.currentChanged.connect(lambda _: self.regenerate())
        self.length_spin.valueChanged.connect(lambda _: self.regenerate())
        for chk in (
            self.chk_upper,
            self.chk_lower,
            self.chk_digits,
            self.chk_symbols,
            self.chk_ambiguous,
            self.chk_capitalize,
        ):
            chk.toggled.connect(lambda _: self.regenerate())
        self.words_spin.valueChanged.connect(lambda _: self.regenerate())
        self.sep_combo.currentTextChanged.connect(lambda _: self.regenerate())
        self.regen_btn.clicked.connect(self.regenerate)
        self.copy_btn.clicked.connect(self._copy_current)
        self.use_btn.clicked.connect(self._accept_selected)
        self.close_btn.clicked.connect(self.reject)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        self.regenerate()

    def retranslate_ui(self) -> None:
        """Update localized labels."""
        t = self._translator.t
        self.setWindowTitle(t("generator.title"))
        self.tabs.setTabText(0, t("generator.mode_random"))
        self.tabs.setTabText(1, t("generator.mode_passphrase"))
        self.length_label.setText(t("generator.length_label"))
        self.chk_upper.setText(t("generator.upper"))
        self.chk_lower.setText(t("generator.lower"))
        self.chk_digits.setText(t("generator.digits"))
        self.chk_symbols.setText(t("generator.symbols"))
        self.chk_ambiguous.setText(t("generator.exclude_ambiguous"))
        self.words_label.setText(t("generator.words_label"))
        self.sep_label.setText(t("generator.separator_label"))
        self.chk_capitalize.setText(t("generator.capitalize"))
        self.result_label.setText(t("generator.result_label"))
        self.regen_btn.setText(t("generator.regenerate_btn"))
        self.copy_btn.setText(t("app.copy"))
        self.use_btn.setText(t("generator.use_btn"))
        self.close_btn.setText(t("app.close"))

    def regenerate(self) -> str:
        """Generate a fresh password or passphrase and update strength meter."""
        if self.tabs.currentIndex() == 0:
            if not any(
                (
                    self.chk_upper.isChecked(),
                    self.chk_lower.isChecked(),
                    self.chk_digits.isChecked(),
                    self.chk_symbols.isChecked(),
                )
            ):
                self.chk_lower.setChecked(True)
            cfg = PasswordGenConfig(
                length=self.length_spin.value(),
                use_upper=self.chk_upper.isChecked(),
                use_lower=self.chk_lower.isChecked(),
                use_digits=self.chk_digits.isChecked(),
                use_symbols=self.chk_symbols.isChecked(),
                exclude_ambiguous=self.chk_ambiguous.isChecked(),
            )
            value = generate_password(cfg)
        else:
            phrase_cfg = PassphraseGenConfig(
                word_count=self.words_spin.value(),
                separator=self.sep_combo.currentText(),
                capitalize=self.chk_capitalize.isChecked(),
            )
            value = generate_passphrase(self._wordlist, phrase_cfg)

        self.result_edit.setText(value)
        self.strength_meter.update_for_password(value)
        return value

    def clear_sensitive_ui(self) -> None:
        """Scrub generated password state before closing on Vault lock."""
        self.selected_password = ""
        self.result_edit.clear()

    def reject(self) -> None:
        """Clear generated password buffer before dismissing dialog."""
        self.clear_sensitive_ui()
        super().reject()

    def _copy_current(self) -> None:
        secret = self.result_edit.text()
        if not secret:
            return
        if self._on_copy_secret is not None:
            self._on_copy_secret(secret)
        else:
            self._clipboard.copy_secret(secret)

    def _accept_selected(self) -> None:
        self.selected_password = self.result_edit.text()
        self.accept()
