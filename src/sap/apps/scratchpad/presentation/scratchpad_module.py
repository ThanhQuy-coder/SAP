"""AppModulePort implementation for SAP Work Scratchpad (JSON, Base64, URL, UUID, Hash)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from sap.application import AppSettings
from sap.apps.scratchpad.core import (
    ScratchpadTransformError,
    compute_sha256_sha512,
    convert_unix_timestamp,
    decode_base64_utf8,
    decode_url_text,
    encode_base64_utf8,
    encode_url_text,
    format_json_text,
    generate_uuid_v4,
    minify_json_text,
)
from sap.platform.app_module import CommandAction, ModuleBadge
from sap.presentation.components import FlowLayout
from sap.presentation.i18n import Translator


class ScratchpadModule(QWidget):
    """Lightweight developer/work utility module plugged cleanly into ModuleRegistry."""

    def __init__(
        self,
        *,
        translator: Translator,
        settings: AppSettings,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._settings = settings

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        self.header_lbl = QLabel(self)
        self.header_lbl.setStyleSheet("font-size: 16px; font-weight: 700;")
        root.addWidget(self.header_lbl)

        actions_host = QWidget(self)
        actions_host.setObjectName("TransparentRow")
        flow = FlowLayout(actions_host, margin=0, h_spacing=6, v_spacing=6)

        self.json_fmt_btn = QPushButton(actions_host)
        self.json_min_btn = QPushButton(actions_host)
        self.b64_enc_btn = QPushButton(actions_host)
        self.b64_dec_btn = QPushButton(actions_host)
        self.url_enc_btn = QPushButton(actions_host)
        self.url_dec_btn = QPushButton(actions_host)
        self.uuid_btn = QPushButton(actions_host)
        self.time_btn = QPushButton(actions_host)
        self.hash_btn = QPushButton(actions_host)
        self.swap_btn = QPushButton(actions_host)

        for btn in (
            self.json_fmt_btn,
            self.json_min_btn,
            self.b64_enc_btn,
            self.b64_dec_btn,
            self.url_enc_btn,
            self.url_dec_btn,
            self.uuid_btn,
            self.time_btn,
            self.hash_btn,
            self.swap_btn,
        ):
            btn.setObjectName("ToggleChipButton")
            flow.addWidget(btn)

        root.addWidget(actions_host)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setChildrenCollapsible(False)
        self.input_edit = QPlainTextEdit(splitter)
        self.input_edit.setObjectName("CodeEditor")
        self.output_edit = QPlainTextEdit(splitter)
        self.output_edit.setObjectName("CodeEditor")
        self.output_edit.setReadOnly(True)
        splitter.addWidget(self.input_edit)
        splitter.addWidget(self.output_edit)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, stretch=1)

        self.status_lbl = QLabel(self)
        self.status_lbl.setObjectName("MutedLabel")
        root.addWidget(self.status_lbl)

        self.json_fmt_btn.clicked.connect(lambda: self._apply(format_json_text))
        self.json_min_btn.clicked.connect(lambda: self._apply(minify_json_text))
        self.b64_enc_btn.clicked.connect(lambda: self._apply(encode_base64_utf8))
        self.b64_dec_btn.clicked.connect(lambda: self._apply(decode_base64_utf8))
        self.url_enc_btn.clicked.connect(lambda: self._apply(encode_url_text))
        self.url_dec_btn.clicked.connect(lambda: self._apply(decode_url_text))
        self.uuid_btn.clicked.connect(self._generate_uuid)
        self.time_btn.clicked.connect(lambda: self._apply(convert_unix_timestamp))
        self.hash_btn.clicked.connect(self._hash_input)
        self.swap_btn.clicked.connect(self._swap_panes)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()

    @property
    def module_id(self) -> str:
        """Unique stable module ID."""
        return "scratchpad"

    @property
    def title_key(self) -> str:
        """i18n translation key for module label."""
        return "platform.module_scratchpad"

    @property
    def icon_name(self) -> str:
        """SVG icon stem in assets/icons."""
        return "wrench"

    def widget(self) -> QWidget:
        """Return root QWidget."""
        return self

    def on_activate(self) -> None:
        """Focus input editor when user switches to Scratchpad."""
        self.input_edit.setFocus()

    def on_deactivate(self) -> None:
        """No background work to tear down on switch."""

    def on_theme_changed(self, theme_name: str) -> None:
        """Keep theme snapshot synchronized."""
        self._settings.theme = theme_name

    def on_language_changed(self, language: str) -> None:
        """Keep language synchronized."""
        self._settings.language = language

    def on_settings_updated(self, settings: AppSettings) -> None:
        """Accept updated platform settings."""
        self._settings = settings

    def command_actions(self) -> list[CommandAction]:
        """Expose quick utility transforms to Command Palette."""
        t = self._translator.t
        cat = t("platform.cmd_category_scratchpad")
        return [
            CommandAction(
                action_id="scratchpad.json_format",
                title=f"{cat}: {t('scratchpad.json_format')}",
                callback=lambda: self._apply(format_json_text),
                category=cat,
            ),
            CommandAction(
                action_id="scratchpad.uuid",
                title=f"{cat}: {t('scratchpad.uuid_gen')}",
                callback=self._generate_uuid,
                category=cat,
            ),
        ]

    def badge_state(self) -> ModuleBadge | None:
        """No badge required for stateless Scratchpad."""
        return None

    def can_close(self) -> bool:
        """Always safe to close."""
        return True

    def shutdown(self) -> None:
        """Nothing persistent to flush."""

    def retranslate_ui(self) -> None:
        """Refresh localized strings."""
        t = self._translator.t
        self.header_lbl.setText(t("scratchpad.title"))
        self.json_fmt_btn.setText(t("scratchpad.json_format"))
        self.json_min_btn.setText(t("scratchpad.json_minify"))
        self.b64_enc_btn.setText("Base64 Enc")
        self.b64_dec_btn.setText("Base64 Dec")
        self.url_enc_btn.setText("URL Enc")
        self.url_dec_btn.setText("URL Dec")
        self.uuid_btn.setText(t("scratchpad.uuid_gen"))
        self.time_btn.setText(t("scratchpad.timestamp"))
        self.hash_btn.setText("SHA-256 / 512")
        self.swap_btn.setText(t("scratchpad.swap"))
        self.input_edit.setPlaceholderText(t("scratchpad.input_placeholder"))
        self.output_edit.setPlaceholderText(t("scratchpad.output_placeholder"))

    def _apply(self, fn: Callable[[str], str]) -> None:
        try:
            out = fn(self.input_edit.toPlainText())
            self.output_edit.setPlainText(out)
            self.status_lbl.setText("")
        except ScratchpadTransformError as exc:
            self.status_lbl.setText(str(exc))

    def _generate_uuid(self) -> None:
        self.output_edit.setPlainText(generate_uuid_v4())
        self.status_lbl.setText("")

    def _hash_input(self) -> None:
        s256, s512 = compute_sha256_sha512(self.input_edit.toPlainText())
        self.output_edit.setPlainText(f"SHA-256: {s256}\nSHA-512: {s512}")
        self.status_lbl.setText("")

    def _swap_panes(self) -> None:
        out = self.output_edit.toPlainText()
        if out:
            self.input_edit.setPlainText(out)
