"""Bilingual offline User Guide dialog accessible from Activity Rail and F1."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from sap import __version__
from sap.presentation.i18n import Translator
from sap.presentation.themes import get_palette, themed_icon


class HelpDialog(QDialog):
    """Offline bilingual User Guide covering Quick Start, Notepad, Vault, Scratchpad, Shortcuts."""

    def __init__(
        self,
        translator: Translator,
        *,
        theme_name: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._theme_name = theme_name

        self.setMinimumSize(640, 500)
        self.resize(780, 620)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 14)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(10)
        self.icon_lbl = QLabel(self)
        self.title_lbl = QLabel(self)
        self.title_lbl.setStyleSheet("font-size: 17px; font-weight: 700;")
        self.subtitle_lbl = QLabel(self)
        self.subtitle_lbl.setObjectName("MutedLabel")
        self.subtitle_lbl.setWordWrap(True)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(self.title_lbl)
        title_col.addWidget(self.subtitle_lbl)
        header.addWidget(self.icon_lbl, alignment=Qt.AlignmentFlag.AlignTop)
        header.addLayout(title_col, stretch=1)
        root.addLayout(header)

        self.tabs = QTabWidget(self)
        self._browsers: list[tuple[QTextBrowser, str]] = []
        for body_key in (
            "help.body_quickstart",
            "help.body_notepad",
            "help.body_vault",
            "help.body_scratchpad",
            "help.body_scheduler",
            "help.body_shortcuts",
        ):
            browser = QTextBrowser(self.tabs)
            browser.setOpenLinks(False)
            browser.setOpenExternalLinks(False)
            browser.setReadOnly(True)
            self._browsers.append((browser, body_key))
            self.tabs.addTab(browser, "")
        root.addWidget(self.tabs, stretch=1)

        bottom = QHBoxLayout()
        bottom.addStretch()
        self.close_btn = QPushButton(self)
        self.close_btn.setObjectName("PrimaryButton")
        self.close_btn.setIconSize(QSize(16, 16))
        self.close_btn.setMinimumHeight(34)
        self.close_btn.clicked.connect(self.accept)
        bottom.addWidget(self.close_btn)
        root.addLayout(bottom)

        self._translator.language_changed.connect(self.retranslate_ui)
        self._refresh_icons()
        self.retranslate_ui()

    def set_theme(self, theme_name: str) -> None:
        """Refresh dialog colors and icons on Dark/Light theme change."""
        self._theme_name = theme_name
        self._refresh_icons()
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Render localized guide headings and styled HTML pages."""
        t = self._translator.t
        self.setWindowTitle(t("help.title"))
        self.title_lbl.setText(f"{t('help.title')} · v{__version__}")
        self.subtitle_lbl.setText(t("help.subtitle"))
        self.close_btn.setText(t("app.close"))

        tab_keys = (
            "help.tab_quickstart",
            "help.tab_notepad",
            "help.tab_vault",
            "help.tab_scratchpad",
            "help.tab_scheduler",
            "help.tab_shortcuts",
        )
        for idx, tab_key in enumerate(tab_keys):
            self.tabs.setTabText(idx, t(tab_key))

        css = self._build_help_css()
        for browser, body_key in self._browsers:
            browser.setHtml(
                "<!DOCTYPE html><html><head><meta charset='utf-8'>"
                f"<style>{css}</style></head><body>{t(body_key)}</body></html>"
            )

    def _refresh_icons(self) -> None:
        self.icon_lbl.setPixmap(
            themed_icon("help_circle", self._theme_name, size=24).pixmap(24, 24)
        )
        self.close_btn.setIcon(themed_icon("check", self._theme_name, on_accent=True, size=15))

    def _build_help_css(self) -> str:
        p = get_palette(self._theme_name)
        return f"""
            body {{
                background-color: {p.bg_secondary};
                color: {p.text_primary};
                font-family: "Segoe UI", sans-serif;
                font-size: 13px;
                line-height: 1.65;
            }}
            h2 {{
                color: {p.accent};
                font-size: 16px;
                margin-top: 8px;
                margin-bottom: 6px;
                border-bottom: 1px solid {p.border};
                padding-bottom: 4px;
            }}
            h3 {{
                color: {p.text_primary};
                font-size: 14px;
                margin-top: 12px;
                margin-bottom: 4px;
            }}
            p {{ margin: 6px 0 10px 0; }}
            code {{
                background-color: {p.bg_elevated};
                color: {p.accent};
                font-family: "Consolas", monospace;
                padding: 2px 5px;
            }}
            table {{
                border-collapse: collapse;
                width: 100%;
                margin: 10px 0;
            }}
            th {{
                background-color: {p.bg_elevated};
                color: {p.text_primary};
                border: 1px solid {p.border};
                padding: 7px 10px;
                text-align: left;
            }}
            td {{
                border: 1px solid {p.border};
                padding: 6px 10px;
            }}
        """
