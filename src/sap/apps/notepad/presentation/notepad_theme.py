"""Scoped Notion/Obsidian-inspired QSS theme & micro-animation helpers for Notepad."""

from __future__ import annotations

from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QPropertyAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from sap.presentation.themes import get_palette


def fade_in_widget(widget: QWidget, *, duration_ms: int = 160) -> None:
    """Apply a lightweight fade-in micro-transition without blocking child rendering."""
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)

    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _cleanup() -> None:
        if widget.graphicsEffect() is effect:
            effect.setEnabled(False)
            effect.deleteLater()

    anim.finished.connect(_cleanup)
    widget.setProperty("_np_fade_anim", anim)
    anim.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)


def repolish_widget(widget: QWidget) -> None:
    """Force Qt QSS re-evaluation cleanly after updating a dynamic property."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)


def build_notepad_qss(theme_name: str) -> str:
    """Build scoped Qt6 stylesheet exclusively for ``#NotepadWorkspace``."""
    p = get_palette(theme_name)
    is_dark = p.name == "dark"

    canvas_bg = "#10151b" if is_dark else "#fbfcfe"
    preview_bg = "#151d25" if is_dark else "#ffffff"
    chrome_bg = "#19212b" if is_dark else "#f1f5f9"
    surface_subtle = "#253340" if is_dark else "#e6ecf4"
    chip_bg = "#19212b" if is_dark else "#ffffff"
    chip_border = "#344150" if is_dark else "#cbd5e1"
    divider = "#344150" if is_dark else "#e2e8f0"
    active_tint = "rgba(115, 228, 193, 0.22)" if is_dark else "rgba(22, 85, 189, 0.12)"
    hover_chip_fg = "#ffffff" if is_dark else "#1655bd"
    code_chip_fg = "#fbbf24" if is_dark else "#b45309"
    saved_bg = "rgba(16, 185, 129, 0.14)" if is_dark else "rgba(5, 150, 105, 0.12)"
    saved_fg = "#6ee7b7" if is_dark else "#047857"
    saving_bg = "rgba(115, 228, 193, 0.16)" if is_dark else "rgba(22, 85, 189, 0.12)"
    saving_fg = "#97efd4" if is_dark else "#1655bd"
    dirty_bg = "rgba(245, 158, 11, 0.16)" if is_dark else "rgba(217, 119, 6, 0.12)"
    dirty_fg = "#fcd34d" if is_dark else "#b45309"

    return f"""
    QWidget#NotepadWorkspace {{
        background-color: {canvas_bg};
    }}

    QFrame#NotepadHeaderBar {{
        background-color: {chrome_bg};
        border-bottom: 1px solid {divider};
    }}

    QFrame#NpLocationBar {{
        background-color: {canvas_bg};
        border-bottom: 1px solid {divider};
    }}
    QLabel#NpPathLabel {{
        color: {p.text_muted};
        font-size: 11.5px;
    }}

    QFrame#NpVertSep {{
        background-color: {divider};
        max-width: 1px;
        min-width: 1px;
        margin: 4px 2px;
    }}

    QPushButton#NpPrimaryPill {{
        background-color: {p.accent_hover};
        border: 1px solid {p.accent};
        color: #ffffff;
        border-radius: 7px;
        padding: 5px 12px;
        min-height: 20px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#NpPrimaryPill:hover {{
        color: {p.bg_primary if is_dark else "#ffffff"};
        background-color: {p.accent};
    }}

    QPushButton#NpGhostBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        color: {p.text_primary};
        padding: 5px 8px;
        min-height: 20px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#NpGhostBtn:hover {{
        background-color: {surface_subtle};
        border-color: {divider};
    }}
    QPushButton#NpGhostBtn:pressed {{
        background-color: {canvas_bg};
    }}
    QPushButton#NpGhostBtn:checked {{
        background-color: {active_tint};
        border-color: {p.accent};
        color: {saving_fg};
    }}
    QPushButton#NpGhostBtn[dirty="true"] {{
        background-color: {dirty_bg};
        border-color: {p.warning};
        color: {dirty_fg};
        font-weight: 600;
    }}

    QLabel#NpDocTitle {{
        color: {p.text_primary};
        font-size: 13px;
        font-weight: 600;
        padding: 0 4px;
    }}

    QLabel#NpSaveBadge {{
        border-radius: 10px;
        padding: 2px 9px;
        font-size: 11px;
        font-weight: 600;
        color: {p.text_muted};
        background-color: transparent;
    }}
    QLabel#NpSaveBadge[saveState="saved"] {{
        background-color: {saved_bg};
        color: {saved_fg};
    }}
    QLabel#NpSaveBadge[saveState="saving"] {{
        background-color: {saving_bg};
        color: {saving_fg};
    }}
    QLabel#NpSaveBadge[saveState="dirty"] {{
        background-color: {dirty_bg};
        color: {dirty_fg};
    }}

    QFrame#ViewSegmentedControl {{
        background-color: {canvas_bg};
        border: 1px solid {divider};
        border-radius: 8px;
        padding: 2px;
    }}
    QPushButton#SegmentBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        color: {p.text_muted};
        padding: 3px 10px;
        min-height: 18px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#SegmentBtn:hover {{
        color: {p.text_primary};
        background-color: {surface_subtle};
    }}
    QPushButton#SegmentBtn:checked {{
        background-color: {p.accent_hover};
        color: #ffffff;
        font-weight: 600;
    }}

    QFrame#MarkdownRibbon {{
        background-color: {chrome_bg};
        border-bottom: 1px solid {divider};
    }}
    QPushButton#MdChipBtn {{
        background-color: {chip_bg};
        border: 1px solid {chip_border};
        border-radius: 6px;
        color: {p.text_primary};
        padding: 4px 10px;
        min-height: 22px;
        font-size: 12.5px;
        font-weight: 600;
    }}
    QPushButton#MdChipBtn:hover {{
        background-color: {active_tint};
        border-color: {p.accent};
        color: {hover_chip_fg};
    }}
    QPushButton#MdChipBtn:pressed {{
        background-color: {surface_subtle};
    }}
    QPushButton#MdChipBtn[mdKind="bold"] {{
        font-weight: 800;
    }}
    QPushButton#MdChipBtn[mdKind="italic"] {{
        font-style: italic;
        font-family: "Georgia", "Segoe UI", serif;
    }}
    QPushButton#MdChipBtn[mdKind="strike"] {{
        text-decoration: line-through;
    }}
    QPushButton#MdChipBtn[mdKind="code"] {{
        font-family: "Consolas", monospace;
        color: {code_chip_fg};
    }}

    QComboBox#MdLineSpacingCombo {{
        background-color: {chip_bg};
        border: 1px solid {chip_border};
        border-radius: 6px;
        color: {p.text_primary};
        padding: 3px 22px 3px 8px;
        min-height: 22px;
        font-size: 12px;
        font-weight: 600;
    }}
    QComboBox#MdLineSpacingCombo:hover {{
        background-color: {active_tint};
        border-color: {p.accent};
        color: {hover_chip_fg};
    }}
    QComboBox#MdLineSpacingCombo::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 18px;
        border: none;
        background-color: transparent;
    }}

    QWidget#NotepadWorkspace QMenu {{
        background-color: {preview_bg};
        color: {p.text_primary};
        border: 1px solid {chip_border};
        border-radius: 8px;
        padding: 4px;
    }}
    QWidget#NotepadWorkspace QMenu::item {{
        background-color: transparent;
        color: {p.text_primary};
        padding: 6px 24px 6px 12px;
        border-radius: 5px;
        margin: 1px 2px;
    }}
    QWidget#NotepadWorkspace QMenu::item:selected {{
        background-color: {p.accent_hover};
        color: #ffffff;
    }}
    QWidget#NotepadWorkspace QMenu::item:pressed {{
        background-color: {p.accent_hover};
        color: #ffffff;
    }}
    QWidget#NotepadWorkspace QMenu::item:disabled {{
        color: {p.text_muted};
        background-color: transparent;
    }}
    QWidget#NotepadWorkspace QMenu::separator {{
        height: 1px;
        background-color: {divider};
        margin: 4px 8px;
    }}

    QSplitter#NpWorkspaceSplitter::handle, QSplitter#NpEditorSplitter::handle {{
        background-color: {divider};
        width: 1px;
    }}
    QSplitter#NpWorkspaceSplitter::handle:hover, QSplitter#NpEditorSplitter::handle:hover {{
        background-color: {p.accent};
        width: 3px;
    }}

    QWidget#WorkspaceSidebar {{
        background-color: {p.bg_secondary};
    }}
    QTabWidget#SidebarTabs::pane {{
        border: none;
        border-top: 1px solid {divider};
        background-color: {p.bg_secondary};
        padding: 0;
    }}
    QTabWidget#SidebarTabs > QTabBar::tab {{
        background-color: transparent;
        color: {p.text_muted};
        border: none;
        border-bottom: 2px solid transparent;
        border-radius: 0;
        padding: 8px 10px;
        margin: 0 2px;
        font-size: 12px;
        font-weight: 600;
    }}
    QTabWidget#SidebarTabs > QTabBar::tab:hover {{
        color: {p.text_primary};
    }}
    QTabWidget#SidebarTabs > QTabBar::tab:selected {{
        background-color: transparent;
        color: {p.text_primary};
        border-bottom: 2px solid {p.accent};
    }}

    QLineEdit#NpSearchInput {{
        background-color: {canvas_bg};
        color: {p.text_primary};
        border: 1px solid {divider};
        border-radius: 7px;
        padding: 5px 10px;
        min-height: 20px;
    }}
    QLineEdit#NpSearchInput:focus {{
        border: 1px solid {p.accent};
    }}

    QPushButton#FilterChipBtn {{
        background-color: transparent;
        border: 1px solid {divider};
        border-radius: 11px;
        color: {p.text_muted};
        padding: 2px 9px;
        min-height: 18px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton#FilterChipBtn:hover {{
        border-color: {p.accent};
        color: {p.text_primary};
    }}
    QPushButton#FilterChipBtn:checked {{
        background-color: {active_tint};
        border-color: {p.accent};
        color: {saving_fg};
    }}

    QListWidget#NpNotesList, QListWidget#NpOutlineList, QListWidget#NpSearchList {{
        background-color: transparent;
        border: none;
        padding: 2px 4px;
    }}
    QTreeWidget#NpFileTree {{
        background-color: transparent;
        border: none;
        padding: 2px 4px;
    }}
    QTreeWidget#NpFileTree::item {{
        padding: 5px 8px;
        border-radius: 6px;
        margin: 1px 0;
    }}
    QTreeWidget#NpFileTree::item:hover {{
        background-color: {surface_subtle};
    }}
    QTreeWidget#NpFileTree::item:selected {{
        background-color: {active_tint};
        color: {p.text_primary};
    }}

    QTabWidget#NotepadTabs::pane {{
        border: none;
        background-color: {canvas_bg};
        padding: 0;
    }}
    QTabWidget#NotepadTabs > QTabBar {{
        background-color: {chrome_bg};
        padding-left: 6px;
    }}
    QTabWidget#NotepadTabs > QTabBar::tab {{
        background-color: transparent;
        color: {p.text_muted};
        border: none;
        border-bottom: 2px solid transparent;
        border-top-left-radius: 7px;
        border-top-right-radius: 7px;
        padding: 9px 14px 9px 18px;
        min-height: 24px;
        margin: 4px 4px 0px 4px;
        font-size: 12.5px;
        font-weight: 500;
    }}
    QTabWidget#NotepadTabs > QTabBar::tab:hover {{
        background-color: {surface_subtle};
        color: {p.text_primary};
    }}
    QTabWidget#NotepadTabs > QTabBar::tab:selected {{
        background-color: {canvas_bg};
        color: {p.text_primary};
        border-bottom: 2px solid {p.accent};
        font-weight: 600;
    }}
    QPushButton#NpTabCloseBtn {{
        background-color: transparent;
        border: none;
        border-radius: 5px;
        padding: 2px;
        margin: 0px 4px 0px 8px;
        min-width: 20px;
        max-width: 20px;
        min-height: 20px;
        max-height: 20px;
    }}
    QPushButton#NpTabCloseBtn:hover {{
        background-color: {surface_subtle};
    }}

    QPlainTextEdit#CodeEditor {{
        background-color: {canvas_bg};
        color: {p.text_primary};
        border: none;
        border-radius: 0;
        padding: 10px 14px;
        selection-background-color: {p.accent_hover};
        selection-color: #ffffff;
    }}
    QPlainTextEdit#CodeEditor:focus {{
        border: none;
    }}

    QTextBrowser#MarkdownPreview {{
        background-color: {preview_bg};
        color: {p.text_primary};
        border: none;
        border-radius: 0;
        padding: 20px 28px;
    }}

    QFrame#FindReplaceBar {{
        background-color: {chrome_bg};
        border: 1px solid {divider};
        border-radius: 9px;
        margin: 6px 12px 2px 12px;
        padding: 6px 8px;
    }}

    QFrame#InfoBanner {{
        background-color: {saving_bg};
        border: 1px solid {p.accent};
        border-radius: 8px;
        margin: 6px 12px 2px 12px;
        padding: 6px 12px;
    }}

    QFrame#NotepadEmptyCard {{
        background-color: {p.bg_secondary};
        border: 1px solid {divider};
        border-radius: 14px;
        padding: 28px 34px;
    }}
    QLabel#EmptyTitle {{
        color: {p.text_primary};
        font-size: 19px;
        font-weight: 700;
    }}
    QLabel#EmptySubtitle {{
        color: {p.text_muted};
        font-size: 13px;
    }}
    QLabel#EmptyShortcutHint {{
        color: {p.text_muted};
        font-size: 11px;
        padding-top: 6px;
    }}

    QFrame#NotepadStatusBar {{
        background-color: {chrome_bg};
        border-top: 1px solid {divider};
        padding: 2px 12px;
    }}
    """
