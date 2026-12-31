"""Scratchpad DIFF workspace."""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from sap.apps.scratchpad.core import (
    TextDiffResult,
    compute_text_diff,
)
from sap.presentation.components import FlowLayout
from sap.presentation.i18n import Translator
from sap.presentation.themes import get_palette


class DiffTab(QWidget):
    def __init__(self, translator: Translator, theme: str, parent: QWidget) -> None:
        super().__init__(parent)
        self._translator = translator
        self._theme = theme
        self._last_diff: TextDiffResult | None = None
        self._diff_mode: str = "side"  # "side" | "unified"

        self._diff_timer = QTimer(self)
        self._diff_timer.setSingleShot(True)
        self._diff_timer.setInterval(120)
        self._diff_timer.timeout.connect(self.recompute)

        d_layout = QVBoxLayout(self)
        d_layout.setContentsMargins(8, 10, 8, 8)
        d_layout.setSpacing(8)

        diff_bar = QWidget(self)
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

        diff_vsplit = QSplitter(Qt.Orientation.Vertical, self)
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
        self.diff_ignore_ws_chk.toggled.connect(self.recompute)
        self.diff_ignore_case_chk.toggled.connect(self.recompute)
        self.diff_side_btn.clicked.connect(lambda: self._set_diff_mode("side"))
        self.diff_unified_btn.clicked.connect(lambda: self._set_diff_mode("unified"))
        self.diff_swap_btn.clicked.connect(self._swap_diff_inputs)
        self.diff_clear_btn.clicked.connect(self._clear_diff_inputs)

        self.editor_split = diff_inputs

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self._render_diff_output()

    def retranslate_ui(self) -> None:
        t = self._translator.t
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

    def recompute(self) -> None:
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
        p = get_palette(self._theme)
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

    def shutdown(self) -> None:
        self._diff_timer.stop()
