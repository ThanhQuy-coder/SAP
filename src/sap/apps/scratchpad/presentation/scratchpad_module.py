"""AppModulePort implementation for SAP Dev Scratchpad (Transforms, JWT Decoder, Text Diff)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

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
from sap.apps.scratchpad.presentation.diff_tab import DiffTab
from sap.apps.scratchpad.presentation.jwt_tab import JwtTab
from sap.platform.app_module import CommandAction, ModuleBadge
from sap.platform.settings_service import AppSettings
from sap.presentation.i18n import Translator


class ScratchpadModule(QWidget):
    """Offline developer utility module: Quick Transforms, JWT Decoder, and Text Diff."""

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
        self.header_lbl.setWordWrap(True)
        self.header_lbl.setObjectName("WorkspaceHeading")
        root.addWidget(self.header_lbl)

        self.mode_tabs = QTabWidget(self)
        self.mode_tabs.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        root.addWidget(self.mode_tabs, stretch=1)

        # Tab 0: Quick Transforms (preserves existing widget attributes)
        self.transforms_tab = QWidget(self.mode_tabs)
        t_layout = QVBoxLayout(self.transforms_tab)
        t_layout.setContentsMargins(8, 10, 8, 8)
        t_layout.setSpacing(8)

        actions_host = QWidget(self.transforms_tab)
        actions_host.setObjectName("TransparentRow")
        self._tool_layout = QBoxLayout(QBoxLayout.Direction.TopToBottom, actions_host)
        self._tool_layout.setContentsMargins(0, 0, 0, 0)
        self._tool_layout.setSpacing(6)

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
            self._tool_layout.addWidget(btn)
        self._tool_layout.addStretch()
        self._tool_scroll = QScrollArea(self.transforms_tab)
        self._tool_scroll.setWidgetResizable(True)
        self._tool_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._tool_scroll.setWidget(actions_host)
        self._tool_scroll.setObjectName("ToolShelf")
        self._work_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._work_layout.addWidget(self._tool_scroll)
        t_layout.addLayout(self._work_layout, stretch=1)

        splitter = QSplitter(Qt.Orientation.Horizontal, self.transforms_tab)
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
        self._work_layout.addWidget(splitter, stretch=1)

        self.status_lbl = QLabel(self.transforms_tab)
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setObjectName("MutedLabel")
        t_layout.addWidget(self.status_lbl)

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

        # Keep existing widget references for commands and automation.
        self.jwt_tab = JwtTab(translator, settings.theme, self.mode_tabs)
        self.jwt_input_lbl = self.jwt_tab.jwt_input_lbl
        self.jwt_copy_header_btn = self.jwt_tab.jwt_copy_header_btn
        self.jwt_copy_payload_btn = self.jwt_tab.jwt_copy_payload_btn
        self.jwt_clear_btn = self.jwt_tab.jwt_clear_btn
        self.jwt_input_edit = self.jwt_tab.jwt_input_edit
        self.jwt_status_banner = self.jwt_tab.jwt_status_banner
        self.jwt_claims_card = self.jwt_tab.jwt_claims_card
        self.jwt_alg_val = self.jwt_tab.jwt_alg_val
        self.jwt_iat_val = self.jwt_tab.jwt_iat_val
        self.jwt_exp_val = self.jwt_tab.jwt_exp_val
        self.jwt_nbf_val = self.jwt_tab.jwt_nbf_val
        self.jwt_header_lbl = self.jwt_tab.jwt_header_lbl
        self.jwt_header_edit = self.jwt_tab.jwt_header_edit
        self.jwt_payload_lbl = self.jwt_tab.jwt_payload_lbl
        self.jwt_payload_edit = self.jwt_tab.jwt_payload_edit
        self.jwt_offline_lbl = self.jwt_tab.jwt_offline_lbl
        self.diff_tab = DiffTab(translator, settings.theme, self.mode_tabs)
        self.diff_ignore_ws_chk = self.diff_tab.diff_ignore_ws_chk
        self.diff_ignore_case_chk = self.diff_tab.diff_ignore_case_chk
        self.diff_side_btn = self.diff_tab.diff_side_btn
        self.diff_unified_btn = self.diff_tab.diff_unified_btn
        self.diff_swap_btn = self.diff_tab.diff_swap_btn
        self.diff_clear_btn = self.diff_tab.diff_clear_btn
        self.diff_stats_lbl = self.diff_tab.diff_stats_lbl
        self.diff_left_lbl = self.diff_tab.diff_left_lbl
        self.diff_left_edit = self.diff_tab.diff_left_edit
        self.diff_right_lbl = self.diff_tab.diff_right_lbl
        self.diff_right_edit = self.diff_tab.diff_right_edit
        self.diff_output_browser = self.diff_tab.diff_output_browser
        self._editor_splits = (splitter, self.jwt_tab.editor_split, self.diff_tab.editor_split)
        self.mode_tabs.addTab(self.transforms_tab, "")
        self.mode_tabs.addTab(self.jwt_tab, "")
        self.mode_tabs.addTab(self.diff_tab, "")

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        self.jwt_tab.decode_live()
        self._recompute_diff()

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

    def open_tab(self, index: int) -> None:
        """Switch Scratchpad tab (0=Transforms, 1=JWT Decoder, 2=Text Diff)."""
        if 0 <= index < self.mode_tabs.count():
            self.mode_tabs.setCurrentIndex(index)
            self.on_activate()

    def on_activate(self) -> None:
        """Focus active tab input editor when user switches to Scratchpad."""
        idx = self.mode_tabs.currentIndex()
        if idx == 1:
            self.jwt_input_edit.setFocus()
        elif idx == 2:
            self.diff_left_edit.setFocus()
        else:
            self.input_edit.setFocus()

    def on_deactivate(self) -> None:
        """No background work to tear down on switch."""

    def on_theme_changed(self, theme_name: str) -> None:
        """Keep theme snapshot synchronized and refresh rendered JWT/Diff styles."""
        self._settings.theme = theme_name
        self.jwt_tab.set_theme(self._settings.theme)
        self.diff_tab.set_theme(self._settings.theme)

    def on_language_changed(self, language: str) -> None:
        """Keep language synchronized."""
        self._settings.language = language

    def on_settings_updated(self, settings: AppSettings) -> None:
        """Accept updated platform settings."""
        self._settings = settings
        self.jwt_tab.set_theme(self._settings.theme)
        self.diff_tab.set_theme(self._settings.theme)

    def _cmd_format_json(self) -> None:
        self.open_tab(0)
        self._apply(format_json_text)

    def _cmd_generate_uuid(self) -> None:
        self.open_tab(0)
        self._generate_uuid()

    def command_actions(self) -> list[CommandAction]:
        """Expose quick utility transforms, JWT Decoder, and Text Diff to Command Palette."""
        t = self._translator.t
        cat = t("platform.cmd_category_scratchpad")
        return [
            CommandAction(
                action_id="scratchpad.json_format",
                title=f"{cat}: {t('scratchpad.json_format')}",
                callback=self._cmd_format_json,
                category=cat,
            ),
            CommandAction(
                action_id="scratchpad.uuid",
                title=f"{cat}: {t('scratchpad.uuid_gen')}",
                callback=self._cmd_generate_uuid,
                category=cat,
            ),
            CommandAction(
                action_id="scratchpad.jwt_decoder",
                title=f"{cat}: {t('scratchpad.tab_jwt')}",
                callback=lambda: self.open_tab(1),
                category=cat,
            ),
            CommandAction(
                action_id="scratchpad.text_diff",
                title=f"{cat}: {t('scratchpad.tab_diff')}",
                callback=lambda: self.open_tab(2),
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
        """Stop debounce timers cleanly on shutdown."""
        self.diff_tab.shutdown()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        compact = self.width() < 830
        direction = QBoxLayout.Direction
        self._work_layout.setDirection(direction.TopToBottom if compact else direction.LeftToRight)
        self._tool_layout.setDirection(direction.LeftToRight if compact else direction.TopToBottom)
        self._tool_scroll.setMinimumWidth(0 if compact else 210)
        self._tool_scroll.setMaximumWidth(16777215 if compact else 210)
        self._tool_scroll.setMinimumHeight(64 if compact else 0)
        self._tool_scroll.setMaximumHeight(64 if compact else 16777215)
        orientation = Qt.Orientation.Vertical if compact else Qt.Orientation.Horizontal
        for splitter in self._editor_splits:
            splitter.setOrientation(orientation)

    def retranslate_ui(self) -> None:
        """Refresh localized strings."""
        t = self._translator.t
        self.header_lbl.setText(t("scratchpad.title"))
        self.mode_tabs.setTabText(0, t("scratchpad.tab_transforms"))
        self.mode_tabs.setTabText(1, t("scratchpad.tab_jwt"))
        self.mode_tabs.setTabText(2, t("scratchpad.tab_diff"))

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

        self.jwt_tab.retranslate_ui()
        self.diff_tab.retranslate_ui()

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

    def _recompute_diff(self) -> None:
        self.diff_tab.recompute()
