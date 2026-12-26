"""AppModulePort implementation for SAP Dev Scratchpad (Transforms, JWT Decoder, Text Diff)."""

from __future__ import annotations

import html
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from sap.application import AppSettings
from sap.apps.scratchpad.core import (
    JwtDecodeResult,
    ScratchpadTransformError,
    TextDiffResult,
    compute_sha256_sha512,
    compute_text_diff,
    convert_unix_timestamp,
    decode_base64_utf8,
    decode_jwt_offline,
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
from sap.presentation.themes import get_palette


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
        self._last_jwt: JwtDecodeResult | None = None
        self._last_jwt_error: str | None = None
        self._last_diff: TextDiffResult | None = None
        self._diff_mode: str = "side"  # "side" | "unified"

        self._diff_timer = QTimer(self)
        self._diff_timer.setSingleShot(True)
        self._diff_timer.setInterval(120)
        self._diff_timer.timeout.connect(self._recompute_diff)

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

        # Tab 1: Offline JWT Decoder
        self.jwt_tab = QWidget(self.mode_tabs)
        j_layout = QVBoxLayout(self.jwt_tab)
        j_layout.setContentsMargins(8, 10, 8, 8)
        j_layout.setSpacing(8)

        jwt_bar = QWidget(self.jwt_tab)
        jwt_actions = FlowLayout(jwt_bar, margin=0, h_spacing=8, v_spacing=6)
        self.jwt_input_lbl = QLabel(self.jwt_tab)
        self.jwt_copy_header_btn = QPushButton(self.jwt_tab)
        self.jwt_copy_header_btn.setObjectName("ToggleChipButton")
        self.jwt_copy_payload_btn = QPushButton(self.jwt_tab)
        self.jwt_copy_payload_btn.setObjectName("ToggleChipButton")
        self.jwt_clear_btn = QPushButton(self.jwt_tab)
        self.jwt_clear_btn.setObjectName("ToggleChipButton")
        jwt_actions.addWidget(self.jwt_input_lbl)
        jwt_actions.addWidget(self.jwt_copy_header_btn)
        jwt_actions.addWidget(self.jwt_copy_payload_btn)
        jwt_actions.addWidget(self.jwt_clear_btn)
        j_layout.addWidget(jwt_bar)

        self.jwt_input_edit = QPlainTextEdit(self.jwt_tab)
        self.jwt_input_edit.setObjectName("CodeEditor")
        self.jwt_input_edit.setMaximumHeight(92)
        j_layout.addWidget(self.jwt_input_edit)

        self.jwt_status_banner = QLabel(self.jwt_tab)
        self.jwt_status_banner.setWordWrap(True)
        j_layout.addWidget(self.jwt_status_banner)

        self.jwt_claims_card = QFrame(self.jwt_tab)
        self.jwt_claims_card.setObjectName("Card")
        claims_row = QHBoxLayout(self.jwt_claims_card)
        claims_row.setContentsMargins(10, 8, 10, 8)
        claims_row.setSpacing(14)

        self.jwt_alg_val = QLabel(self.jwt_claims_card)
        self.jwt_iat_val = QLabel(self.jwt_claims_card)
        self.jwt_exp_val = QLabel(self.jwt_claims_card)
        self.jwt_nbf_val = QLabel(self.jwt_claims_card)
        for lbl in (self.jwt_alg_val, self.jwt_iat_val, self.jwt_exp_val, self.jwt_nbf_val):
            lbl.setWordWrap(True)
            lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            claims_row.addWidget(lbl)
        claims_row.addStretch()
        j_layout.addWidget(self.jwt_claims_card)

        jwt_split = QSplitter(Qt.Orientation.Horizontal, self.jwt_tab)
        jwt_split.setChildrenCollapsible(False)

        header_box = QWidget(jwt_split)
        header_col = QVBoxLayout(header_box)
        header_col.setContentsMargins(0, 0, 0, 0)
        header_col.setSpacing(4)
        self.jwt_header_lbl = QLabel(header_box)
        self.jwt_header_lbl.setObjectName("MutedLabel")
        self.jwt_header_edit = QPlainTextEdit(header_box)
        self.jwt_header_edit.setObjectName("CodeEditor")
        self.jwt_header_edit.setReadOnly(True)
        header_col.addWidget(self.jwt_header_lbl)
        header_col.addWidget(self.jwt_header_edit, stretch=1)

        payload_box = QWidget(jwt_split)
        payload_col = QVBoxLayout(payload_box)
        payload_col.setContentsMargins(0, 0, 0, 0)
        payload_col.setSpacing(4)
        self.jwt_payload_lbl = QLabel(payload_box)
        self.jwt_payload_lbl.setObjectName("MutedLabel")
        self.jwt_payload_edit = QPlainTextEdit(payload_box)
        self.jwt_payload_edit.setObjectName("CodeEditor")
        self.jwt_payload_edit.setReadOnly(True)
        payload_col.addWidget(self.jwt_payload_lbl)
        payload_col.addWidget(self.jwt_payload_edit, stretch=1)

        jwt_split.addWidget(header_box)
        jwt_split.addWidget(payload_box)
        jwt_split.setStretchFactor(0, 2)
        jwt_split.setStretchFactor(1, 3)
        j_layout.addWidget(jwt_split, stretch=1)

        self.jwt_offline_lbl = QLabel(self.jwt_tab)
        self.jwt_offline_lbl.setWordWrap(True)
        self.jwt_offline_lbl.setObjectName("MutedLabel")
        j_layout.addWidget(self.jwt_offline_lbl)

        self.jwt_input_edit.textChanged.connect(self._decode_jwt_live)
        self.jwt_copy_header_btn.clicked.connect(
            lambda: self._copy_text(self.jwt_header_edit.toPlainText())
        )
        self.jwt_copy_payload_btn.clicked.connect(
            lambda: self._copy_text(self.jwt_payload_edit.toPlainText())
        )
        self.jwt_clear_btn.clicked.connect(self.jwt_input_edit.clear)

        # Tab 2: Text Diff
        self.diff_tab = QWidget(self.mode_tabs)
        d_layout = QVBoxLayout(self.diff_tab)
        d_layout.setContentsMargins(8, 10, 8, 8)
        d_layout.setSpacing(8)

        diff_bar = QWidget(self.diff_tab)
        diff_bar.setObjectName("TransparentRow")
        diff_flow = FlowLayout(diff_bar, margin=0, h_spacing=8, v_spacing=6)

        self.diff_ignore_ws_chk = QCheckBox(diff_bar)
        self.diff_ignore_case_chk = QCheckBox(diff_bar)
        self.diff_side_btn = QPushButton(diff_bar)
        self.diff_side_btn.setObjectName("ToggleChipButton")
        self.diff_side_btn.setCheckable(True)
        self.diff_side_btn.setChecked(True)
        self.diff_unified_btn = QPushButton(diff_bar)
        self.diff_unified_btn.setObjectName("ToggleChipButton")
        self.diff_unified_btn.setCheckable(True)
        self._diff_mode_group = QButtonGroup(diff_bar)
        self._diff_mode_group.setExclusive(True)
        self._diff_mode_group.addButton(self.diff_side_btn)
        self._diff_mode_group.addButton(self.diff_unified_btn)

        self.diff_swap_btn = QPushButton(diff_bar)
        self.diff_swap_btn.setObjectName("ToggleChipButton")
        self.diff_clear_btn = QPushButton(diff_bar)
        self.diff_clear_btn.setObjectName("ToggleChipButton")
        self.diff_stats_lbl = QLabel(diff_bar)
        self.diff_stats_lbl.setObjectName("MutedLabel")

        for w in (
            self.diff_ignore_ws_chk,
            self.diff_ignore_case_chk,
            self.diff_side_btn,
            self.diff_unified_btn,
            self.diff_swap_btn,
            self.diff_clear_btn,
            self.diff_stats_lbl,
        ):
            diff_flow.addWidget(w)
        d_layout.addWidget(diff_bar)

        diff_vsplit = QSplitter(Qt.Orientation.Vertical, self.diff_tab)
        diff_vsplit.setChildrenCollapsible(False)

        diff_inputs = QSplitter(Qt.Orientation.Horizontal, diff_vsplit)
        diff_inputs.setChildrenCollapsible(False)
        left_wrap = QWidget(diff_inputs)
        left_col = QVBoxLayout(left_wrap)
        left_col.setContentsMargins(0, 0, 0, 0)
        left_col.setSpacing(3)
        self.diff_left_lbl = QLabel(left_wrap)
        self.diff_left_lbl.setObjectName("MutedLabel")
        self.diff_left_edit = QPlainTextEdit(left_wrap)
        self.diff_left_edit.setObjectName("CodeEditor")
        left_col.addWidget(self.diff_left_lbl)
        left_col.addWidget(self.diff_left_edit, stretch=1)

        right_wrap = QWidget(diff_inputs)
        right_col = QVBoxLayout(right_wrap)
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(3)
        self.diff_right_lbl = QLabel(right_wrap)
        self.diff_right_lbl.setObjectName("MutedLabel")
        self.diff_right_edit = QPlainTextEdit(right_wrap)
        self.diff_right_edit.setObjectName("CodeEditor")
        right_col.addWidget(self.diff_right_lbl)
        right_col.addWidget(self.diff_right_edit, stretch=1)

        diff_inputs.addWidget(left_wrap)
        diff_inputs.addWidget(right_wrap)

        self.diff_output_browser = QTextBrowser(diff_vsplit)
        self.diff_output_browser.setOpenLinks(False)
        self.diff_output_browser.setOpenExternalLinks(False)
        self.diff_output_browser.setReadOnly(True)

        diff_vsplit.addWidget(diff_inputs)
        diff_vsplit.addWidget(self.diff_output_browser)
        diff_vsplit.setStretchFactor(0, 1)
        diff_vsplit.setStretchFactor(1, 2)
        d_layout.addWidget(diff_vsplit, stretch=1)

        self.diff_left_edit.textChanged.connect(self._schedule_diff)
        self.diff_right_edit.textChanged.connect(self._schedule_diff)
        self.diff_ignore_ws_chk.toggled.connect(self._recompute_diff)
        self.diff_ignore_case_chk.toggled.connect(self._recompute_diff)
        self.diff_side_btn.clicked.connect(lambda: self._set_diff_mode("side"))
        self.diff_unified_btn.clicked.connect(lambda: self._set_diff_mode("unified"))
        self.diff_swap_btn.clicked.connect(self._swap_diff_inputs)
        self.diff_clear_btn.clicked.connect(self._clear_diff_inputs)

        self._editor_splits = (splitter, jwt_split, diff_inputs)
        self.mode_tabs.addTab(self.transforms_tab, "")
        self.mode_tabs.addTab(self.jwt_tab, "")
        self.mode_tabs.addTab(self.diff_tab, "")

        self._translator.language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        self._decode_jwt_live()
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
        self._refresh_jwt_display()
        self._render_diff_output()

    def on_language_changed(self, language: str) -> None:
        """Keep language synchronized."""
        self._settings.language = language

    def on_settings_updated(self, settings: AppSettings) -> None:
        """Accept updated platform settings."""
        self._settings = settings
        self._refresh_jwt_display()
        self._render_diff_output()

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
        self._diff_timer.stop()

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

        self.jwt_input_lbl.setText(t("scratchpad.jwt_input_label"))
        self.jwt_input_edit.setPlaceholderText(t("scratchpad.jwt_input_placeholder"))
        self.jwt_copy_header_btn.setText(t("scratchpad.jwt_copy_header"))
        self.jwt_copy_payload_btn.setText(t("scratchpad.jwt_copy_payload"))
        self.jwt_clear_btn.setText(t("scratchpad.clear"))
        self.jwt_header_lbl.setText(t("scratchpad.jwt_header_label"))
        self.jwt_payload_lbl.setText(t("scratchpad.jwt_payload_label"))
        self.jwt_offline_lbl.setText(t("scratchpad.jwt_offline_note"))
        self._refresh_jwt_display()

        self.diff_ignore_ws_chk.setText(t("scratchpad.diff_ignore_ws"))
        self.diff_ignore_case_chk.setText(t("scratchpad.diff_ignore_case"))
        self.diff_side_btn.setText(t("scratchpad.diff_side_by_side"))
        self.diff_unified_btn.setText(t("scratchpad.diff_unified"))
        self.diff_swap_btn.setText(t("scratchpad.swap"))
        self.diff_clear_btn.setText(t("scratchpad.clear"))
        self.diff_left_lbl.setText(t("scratchpad.diff_left_label"))
        self.diff_right_lbl.setText(t("scratchpad.diff_right_label"))
        self.diff_left_edit.setPlaceholderText(t("scratchpad.diff_left_placeholder"))
        self.diff_right_edit.setPlaceholderText(t("scratchpad.diff_right_placeholder"))
        self._render_diff_output()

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

    @staticmethod
    def _copy_text(text: str) -> None:
        if not text:
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(text)

    def _decode_jwt_live(self) -> None:
        raw = self.jwt_input_edit.toPlainText().strip()
        if not raw:
            self._last_jwt = None
            self._last_jwt_error = None
            self.jwt_header_edit.clear()
            self.jwt_payload_edit.clear()
            self._refresh_jwt_display()
            return
        try:
            res = decode_jwt_offline(raw)
        except ScratchpadTransformError as exc:
            self._last_jwt = None
            self._last_jwt_error = str(exc)
            self.jwt_header_edit.clear()
            self.jwt_payload_edit.clear()
            self._refresh_jwt_display()
            return
        self._last_jwt = res
        self._last_jwt_error = None
        self.jwt_header_edit.setPlainText(res.header_json)
        self.jwt_payload_edit.setPlainText(res.payload_json)
        self._refresh_jwt_display()

    def _refresh_jwt_display(self) -> None:
        t = self._translator.t
        p = get_palette(self._settings.theme)
        is_dark = p.name == "dark"

        def _set_banner(text: str, fg: str, bg: str, border: str, *, bold: bool = True) -> None:
            weight = "700" if bold else "500"
            self.jwt_status_banner.setText(text)
            self.jwt_status_banner.setStyleSheet(
                f"color: {fg}; background-color: {bg}; border: 1px solid {border}; "
                f"border-radius: 6px; padding: 6px 10px; font-weight: {weight};"
            )

        if self._last_jwt_error is not None:
            _set_banner(
                t("scratchpad.jwt_invalid", error=self._last_jwt_error),
                p.danger,
                p.danger_bg,
                p.danger,
            )
            self.jwt_alg_val.setText("alg: —")
            self.jwt_iat_val.setText("iat: —")
            self.jwt_exp_val.setText("exp: —")
            self.jwt_exp_val.setStyleSheet("")
            self.jwt_nbf_val.setText("nbf: —")
            return

        res = self._last_jwt
        if res is None:
            _set_banner(
                t("scratchpad.jwt_empty_hint"),
                p.text_muted,
                p.bg_elevated,
                p.border,
                bold=False,
            )
            self.jwt_alg_val.setText("alg: —")
            self.jwt_iat_val.setText("iat: —")
            self.jwt_exp_val.setText("exp: —")
            self.jwt_exp_val.setStyleSheet("")
            self.jwt_nbf_val.setText("nbf: —")
            return

        self.jwt_alg_val.setText(f"alg: {res.algorithm}")
        self.jwt_iat_val.setText(f"iat: {res.iat_local or '—'}")
        self.jwt_exp_val.setText(f"exp: {res.exp_local or '—'}")
        self.jwt_nbf_val.setText(f"nbf: {res.nbf_local or '—'}")

        warn_notes: list[str] = []
        if res.is_alg_none:
            warn_notes.append(t("scratchpad.jwt_warn_alg_none"))
        if not res.has_signature:
            warn_notes.append(t("scratchpad.jwt_warn_no_sig"))
        warn_suffix = f" · {' | '.join(warn_notes)}" if warn_notes else ""

        if res.is_expired:
            self.jwt_exp_val.setStyleSheet(f"color: {p.danger}; font-weight: 700;")
            _set_banner(
                f"{t('scratchpad.jwt_status_expired')}{warn_suffix}",
                p.danger,
                p.danger_bg,
                p.danger,
            )
        elif res.is_not_yet_valid:
            self.jwt_exp_val.setStyleSheet("")
            amber_bg = "#3b2a10" if is_dark else "#fef3c7"
            _set_banner(
                f"{t('scratchpad.jwt_status_nbf')}{warn_suffix}",
                p.warning,
                amber_bg,
                p.warning,
            )
        elif res.is_alg_none or not res.has_signature:
            self.jwt_exp_val.setStyleSheet("")
            amber_bg = "#3b2a10" if is_dark else "#fef3c7"
            _set_banner(
                f"{t('scratchpad.jwt_status_valid')}{warn_suffix}",
                p.warning,
                amber_bg,
                p.warning,
            )
        elif res.status == "valid_time":
            self.jwt_exp_val.setStyleSheet(f"color: {p.success}; font-weight: 600;")
            green_bg = "#0f2e24" if is_dark else "#dcfce7"
            _set_banner(
                t("scratchpad.jwt_status_valid"),
                p.success,
                green_bg,
                p.success,
            )
        else:
            self.jwt_exp_val.setStyleSheet("")
            _set_banner(
                t("scratchpad.jwt_status_no_exp"),
                p.text_primary,
                p.bg_elevated,
                p.border,
                bold=False,
            )

    def _schedule_diff(self) -> None:
        self._diff_timer.start()

    def _set_diff_mode(self, mode: str) -> None:
        self._diff_mode = mode
        self.diff_side_btn.setChecked(mode == "side")
        self.diff_unified_btn.setChecked(mode == "unified")
        self._render_diff_output()

    def _swap_diff_inputs(self) -> None:
        left = self.diff_left_edit.toPlainText()
        right = self.diff_right_edit.toPlainText()
        self.diff_left_edit.setPlainText(right)
        self.diff_right_edit.setPlainText(left)

    def _clear_diff_inputs(self) -> None:
        self.diff_left_edit.clear()
        self.diff_right_edit.clear()

    def _recompute_diff(self) -> None:
        t = self._translator.t
        self._last_diff = compute_text_diff(
            self.diff_left_edit.toPlainText(),
            self.diff_right_edit.toPlainText(),
            ignore_whitespace=self.diff_ignore_ws_chk.isChecked(),
            ignore_case=self.diff_ignore_case_chk.isChecked(),
            left_label=t("scratchpad.diff_left_label"),
            right_label=t("scratchpad.diff_right_label"),
        )
        self._render_diff_output()

    def _render_diff_output(self) -> None:
        t = self._translator.t
        res = self._last_diff
        if res is None:
            return
        self.diff_stats_lbl.setText(
            t(
                "scratchpad.diff_stats",
                added=res.added_lines,
                removed=res.removed_lines,
                changed=res.changed_lines,
                unchanged=res.unchanged_lines,
            )
        )
        p = get_palette(self._settings.theme)
        is_dark = p.name == "dark"
        bg = "#111726" if is_dark else "#ffffff"
        add_bg = "#113325" if is_dark else "#dcfce7"
        del_bg = "#3b1720" if is_dark else "#fee2e2"
        rep_bg = "#332812" if is_dark else "#fef3c7"
        ln_bg = p.bg_elevated

        if not res.rows:
            self.diff_output_browser.setHtml(
                f"<html><body style='background:{bg};color:{p.text_muted};"
                "font-family:Segoe UI,sans-serif;padding:12px;'>"
                f"{html.escape(t('scratchpad.diff_empty_hint'))}</body></html>"
            )
            return

        if self._diff_mode == "unified":
            lines_html: list[str] = []
            raw_unified = res.unified_diff or t("scratchpad.diff_no_changes")
            for ln in raw_unified.splitlines():
                esc = html.escape(ln)
                if ln.startswith("+") and not ln.startswith("+++"):
                    lines_html.append(
                        f"<div style='background:{add_bg};color:{p.text_primary};'>{esc}</div>"
                    )
                elif ln.startswith("-") and not ln.startswith("---"):
                    lines_html.append(
                        f"<div style='background:{del_bg};color:{p.text_primary};'>{esc}</div>"
                    )
                elif ln.startswith("@@"):
                    lines_html.append(f"<div style='color:{p.accent};font-weight:700;'>{esc}</div>")
                else:
                    lines_html.append(f"<div style='color:{p.text_muted};'>{esc}</div>")
            body = (
                "<pre style='margin:0;font-family:Consolas,monospace;font-size:12.5px;"
                f"line-height:1.5;'>{''.join(lines_html)}</pre>"
            )
            self.diff_output_browser.setHtml(
                f"<html><body style='background:{bg};padding:10px;'>{body}</body></html>"
            )
            return

        row_chunks: list[str] = []
        for row in res.rows:
            l_no = str(row.left_line_no) if row.left_line_no is not None else ""
            r_no = str(row.right_line_no) if row.right_line_no is not None else ""
            l_txt = html.escape(row.left_text) or "&nbsp;"
            r_txt = html.escape(row.right_text) or "&nbsp;"
            if row.kind == "delete":
                l_bg, r_bg = del_bg, bg
            elif row.kind == "insert":
                l_bg, r_bg = bg, add_bg
            elif row.kind == "replace":
                l_bg, r_bg = rep_bg, rep_bg
            else:
                l_bg, r_bg = bg, bg

            row_chunks.append(
                "<tr>"
                f"<td width='38' align='right' style='background:{ln_bg};color:{p.text_muted};"
                f"padding:2px 6px;border:1px solid {p.border};'>{l_no}</td>"
                f"<td width='46%' style='background:{l_bg};color:{p.text_primary};"
                f"padding:2px 8px;border:1px solid {p.border};white-space:pre-wrap;'>{l_txt}</td>"
                f"<td width='38' align='right' style='background:{ln_bg};color:{p.text_muted};"
                f"padding:2px 6px;border:1px solid {p.border};'>{r_no}</td>"
                f"<td width='46%' style='background:{r_bg};color:{p.text_primary};"
                f"padding:2px 8px;border:1px solid {p.border};white-space:pre-wrap;'>{r_txt}</td>"
                "</tr>"
            )

        table_html = (
            "<table width='100%' cellspacing='0' cellpadding='0' "
            "style='border-collapse:collapse;font-family:Consolas,monospace;font-size:12.5px;'>"
            + "".join(row_chunks)
            + "</table>"
        )
        self.diff_output_browser.setHtml(
            f"<html><body style='background:{bg};margin:4px;'>{table_html}</body></html>"
        )
