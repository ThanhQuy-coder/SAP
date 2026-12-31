"""Scratchpad JWT workspace."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from sap.apps.scratchpad.core import (
    JwtDecodeResult,
    ScratchpadTransformError,
    decode_jwt_offline,
)
from sap.presentation.components import FlowLayout
from sap.presentation.i18n import Translator
from sap.presentation.themes import get_palette


class JwtTab(QWidget):
    def __init__(self, translator: Translator, theme: str, parent: QWidget) -> None:
        super().__init__(parent)
        self._translator = translator
        self._theme = theme
        self._last_jwt: JwtDecodeResult | None = None
        self._last_jwt_error: str | None = None
        j_layout = QVBoxLayout(self)
        j_layout.setContentsMargins(8, 10, 8, 8)
        j_layout.setSpacing(8)

        jwt_bar = QWidget(self)
        jwt_actions = FlowLayout(jwt_bar, margin=0, h_spacing=8, v_spacing=6)
        self.jwt_input_lbl = QLabel(self)
        self.jwt_copy_header_btn = QPushButton(self)
        self.jwt_copy_header_btn.setObjectName("ToggleChipButton")
        self.jwt_copy_payload_btn = QPushButton(self)
        self.jwt_copy_payload_btn.setObjectName("ToggleChipButton")
        self.jwt_clear_btn = QPushButton(self)
        self.jwt_clear_btn.setObjectName("ToggleChipButton")
        jwt_actions.addWidget(self.jwt_input_lbl)
        jwt_actions.addWidget(self.jwt_copy_header_btn)
        jwt_actions.addWidget(self.jwt_copy_payload_btn)
        jwt_actions.addWidget(self.jwt_clear_btn)
        j_layout.addWidget(jwt_bar)

        self.jwt_input_edit = QPlainTextEdit(self)
        self.jwt_input_edit.setObjectName("CodeEditor")
        self.jwt_input_edit.setMaximumHeight(92)
        j_layout.addWidget(self.jwt_input_edit)

        self.jwt_status_banner = QLabel(self)
        self.jwt_status_banner.setWordWrap(True)
        j_layout.addWidget(self.jwt_status_banner)

        self.jwt_claims_card = QFrame(self)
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

        jwt_split = QSplitter(Qt.Orientation.Horizontal, self)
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

        self.jwt_offline_lbl = QLabel(self)
        self.jwt_offline_lbl.setWordWrap(True)
        self.jwt_offline_lbl.setObjectName("MutedLabel")
        j_layout.addWidget(self.jwt_offline_lbl)

        self.jwt_input_edit.textChanged.connect(self.decode_live)
        self.jwt_copy_header_btn.clicked.connect(
            lambda: self._copy_text(self.jwt_header_edit.toPlainText())
        )
        self.jwt_copy_payload_btn.clicked.connect(
            lambda: self._copy_text(self.jwt_payload_edit.toPlainText())
        )
        self.jwt_clear_btn.clicked.connect(self.jwt_input_edit.clear)

        self.editor_split = jwt_split

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self._refresh_jwt_display()

    def retranslate_ui(self) -> None:
        t = self._translator.t
        self.jwt_input_lbl.setText(t("scratchpad.jwt_input_label"))
        self.jwt_input_edit.setPlaceholderText(t("scratchpad.jwt_input_placeholder"))
        self.jwt_copy_header_btn.setText(t("scratchpad.jwt_copy_header"))
        self.jwt_copy_payload_btn.setText(t("scratchpad.jwt_copy_payload"))
        self.jwt_clear_btn.setText(t("scratchpad.clear"))
        self.jwt_header_lbl.setText(t("scratchpad.jwt_header_label"))
        self.jwt_payload_lbl.setText(t("scratchpad.jwt_payload_label"))
        self.jwt_offline_lbl.setText(t("scratchpad.jwt_offline_note"))
        self._refresh_jwt_display()

    @staticmethod
    def _copy_text(text: str) -> None:
        if not text:
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(text)

    def decode_live(self) -> None:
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
        p = get_palette(self._theme)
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
