"""Password and Diceware passphrase generator dialog."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from sap.application import ClipboardService
from sap.core.password import (
    PassphraseGenConfig,
    PasswordGenConfig,
    generate_passphrase,
    generate_password,
    parse_wordlist,
)
from sap.infrastructure.resources import resource_path
from sap.presentation.components import StrengthMeter
from sap.presentation.i18n import Translator


class GeneratorDialog(QDialog):
    """Generates CSPRNG random passwords or Diceware passphrases with live strength meter."""

    def __init__(
        self,
        translator: Translator,
        clipboard_service: ClipboardService,
        theme_name: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._clipboard = clipboard_service
        self._wordlist = parse_wordlist(
            resource_path("assets/wordlists/diceware_en.txt").read_text(encoding="utf-8")
        )
        self.selected_password: str = ""

        self.setMinimumWidth(460)
        root = QVBoxLayout(self)

        self.tabs = QTabWidget(self)
        self.random_tab = QWidget(self.tabs)
        self.phrase_tab = QWidget(self.tabs)

        # Random tab
        rand_form = QFormLayout(self.random_tab)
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
        root.addWidget(self.tabs)

        # Output & strength
        self.result_label = QLabel(self)
        self.result_edit = QLineEdit(self)
        self.result_edit.setReadOnly(True)
        self.strength_meter = StrengthMeter(translator, theme_name=theme_name, parent=self)

        root.addWidget(self.result_label)
        root.addWidget(self.result_edit)
        root.addWidget(self.strength_meter)

        btn_row = QHBoxLayout()
        self.regen_btn = QPushButton(self)
        self.copy_btn = QPushButton(self)
        self.use_btn = QPushButton(self)
        self.use_btn.setObjectName("PrimaryButton")
        self.close_btn = QPushButton(self)

        btn_row.addWidget(self.regen_btn)
        btn_row.addWidget(self.copy_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.use_btn)
        btn_row.addWidget(self.close_btn)
        root.addLayout(btn_row)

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

    def _copy_current(self) -> None:
        self._clipboard.copy_secret(self.result_edit.text())

    def _accept_selected(self) -> None:
        self.selected_password = self.result_edit.text()
        self.accept()
