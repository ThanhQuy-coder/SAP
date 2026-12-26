"""Split Editor + Live Preview container widget for one SAP Notepad document tab."""

from __future__ import annotations

import contextlib
from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from sap.apps.notepad.core import MarkdownRendererPort, ViewMode
from sap.apps.notepad.presentation.editor_widget import PlainCodeEditor
from sap.apps.notepad.presentation.markdown_preview import MarkdownPreviewPane
from sap.apps.notepad.presentation.notepad_theme import fade_in_widget
from sap.presentation.workers import WorkerRunnable, run_in_background


class MarkdownTabPane(QWidget):
    """Hosts PlainCodeEditor + MarkdownPreviewPane inside a synchronized Edit/Split/Preview."""

    local_file_link_clicked = Signal(object)  # Path
    zoom_delta_requested = Signal(int)

    def __init__(
        self,
        editor: PlainCodeEditor,
        renderer: MarkdownRendererPort,
        *,
        theme_name: str = "dark",
        view_mode: ViewMode = ViewMode.SPLIT,
        large_file_limit_bytes: int = 1_048_576,
        zoom_percent: int = 100,
        line_spacing: float = 1.6,
        base_dir: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.editor = editor
        self.editor.setParent(self)
        self.editor.set_delegate_zoom(True)
        self._renderer = renderer
        self._theme_name = theme_name
        self._view_mode = view_mode
        self._large_file_limit = large_file_limit_bytes
        self._zoom_percent = max(50, min(250, int(zoom_percent)))
        self._line_spacing = round(max(1.0, min(2.0, float(line_spacing))), 2)
        self._base_dir = base_dir
        self._sync_scroll = True
        self._syncing_scroll = False
        self._render_generation = 0
        self._worker: WorkerRunnable | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.setObjectName("NpEditorSplitter")
        self.splitter.setHandleWidth(5)
        self.splitter.setChildrenCollapsible(False)
        self.paper_mode = False
        self.preview = MarkdownPreviewPane(self.splitter)
        self.splitter.addWidget(self.editor)
        self.splitter.addWidget(self.preview)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        layout.addWidget(self.splitter)

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(150)
        self._render_timer.timeout.connect(self.refresh_preview_now)

        self.editor.textChanged.connect(self._on_text_changed)
        self.editor.verticalScrollBar().valueChanged.connect(self._on_editor_scrolled)
        self.editor.zoom_delta_requested.connect(self.zoom_delta_requested.emit)
        self.preview.local_file_link_clicked.connect(self.local_file_link_clicked.emit)
        self.preview.zoom_delta_requested.connect(self.zoom_delta_requested.emit)

        self.editor.set_zoom_percent(self._zoom_percent)
        self.editor.set_line_spacing(self._line_spacing)
        self.set_view_mode(view_mode)

    @property
    def zoom_percent(self) -> int:
        """Return active synchronized zoom percentage."""
        return self._zoom_percent

    @property
    def line_spacing(self) -> float:
        """Return active synchronized line spacing multiplier."""
        return self._line_spacing

    def set_line_spacing(self, spacing: float) -> None:
        """Apply synchronized line spacing (1.0..2.0) across Editor and Preview."""
        clamped = round(max(1.0, min(2.0, float(spacing))), 2)
        self._line_spacing = clamped
        self.editor.set_line_spacing(clamped)
        if self._view_mode is not ViewMode.EDIT:
            self.refresh_preview_now()

    def set_zoom_percent(self, percent: int) -> None:
        """Apply synchronized zoom percentage (50%..250%) across Editor and Preview."""
        clamped = max(50, min(250, int(percent)))
        self._zoom_percent = clamped
        self.editor.set_zoom_percent(clamped)
        if self._view_mode is not ViewMode.EDIT:
            self.refresh_preview_now()

    @property
    def view_mode(self) -> ViewMode:
        """Return active Edit/Split/Preview layout mode."""
        return self._view_mode

    def set_base_dir(self, base_dir: Path | None) -> None:
        """Update base directory used to resolve relative local Markdown links."""
        self._base_dir = base_dir

    def set_theme(self, theme_name: str) -> None:
        """Update editor and preview CSS on Dark/Light toggle."""
        self._theme_name = theme_name
        self.editor.set_theme(theme_name)
        if self._view_mode is not ViewMode.EDIT:
            self.refresh_preview_now()

    def set_large_file_limit(self, limit_bytes: int) -> None:
        """Update threshold above which Markdown preview renders on QThreadPool."""
        self._large_file_limit = max(65_536, limit_bytes)

    def set_view_mode(self, mode: ViewMode) -> None:
        """Switch between Edit, Split, and Preview modes cleanly."""
        was_edit = not self.preview.isVisible()
        self._view_mode = mode
        if mode is ViewMode.EDIT:
            self.editor.show()
            self.preview.hide()
        elif mode is ViewMode.SPLIT:
            self.editor.show()
            self.preview.show()
            self.splitter.setSizes([1, 1])
            self.refresh_preview_now()
            if was_edit and self.isVisible():
                fade_in_widget(self.preview, duration_ms=140)
        else:
            self.editor.hide()
            self.preview.show()
            self.refresh_preview_now()
            if was_edit and self.isVisible():
                fade_in_widget(self.preview, duration_ms=140)

    def cycle_view_mode(self) -> ViewMode:
        """Cycle Edit -> Split -> Preview -> Edit."""
        order = (ViewMode.EDIT, ViewMode.SPLIT, ViewMode.PREVIEW)
        next_mode = order[(order.index(self._view_mode) + 1) % len(order)]
        self.set_view_mode(next_mode)
        return next_mode

    def set_paper_mode(self, enabled: bool) -> None:
        """Keep paper styling local to this tab and preserve the preview position."""
        bar = self.preview.verticalScrollBar()
        ratio = bar.value() / max(1, bar.maximum())
        self.paper_mode = enabled
        self.preview.setStyleSheet(
            "QTextBrowser#MarkdownPreview { background: #fffdf7; color: #332d27; padding: 22px; }"
            if enabled
            else ""
        )
        if self._view_mode is ViewMode.EDIT and enabled:
            self.set_view_mode(ViewMode.PREVIEW)
            return
        self.refresh_preview_now(scroll_ratio=ratio)

    def refresh_preview_now(self, *, scroll_ratio: float | None = None) -> None:
        """Render active editor Markdown into QTextBrowser immediately or via QThreadPool."""
        if self._view_mode is ViewMode.EDIT:
            return
        text = self.editor.toPlainText()
        theme = "paper" if self.paper_mode else self._theme_name
        ratio = self._current_editor_scroll_ratio() if scroll_ratio is None else scroll_ratio

        self._render_generation += 1
        gen = self._render_generation

        async_limit = min(self._large_file_limit, 16_384)
        if len(text) <= async_limit:
            html_doc = self._renderer.render_html(
                text,
                theme_name=theme,
                zoom_percent=self._zoom_percent,
                line_spacing=self._line_spacing,
            )
            self.preview.set_markdown_html(
                html_doc,
                base_dir=self._base_dir,
                scroll_ratio=ratio,
            )
            return

        self._worker = run_in_background(
            self._renderer.render_html,
            text,
            theme_name=theme,
            zoom_percent=self._zoom_percent,
            line_spacing=self._line_spacing,
            on_success=partial(self._on_async_render_done, gen, ratio),
        )

    def _on_async_render_done(self, gen: int, ratio: float, html_doc: object) -> None:
        if gen != self._render_generation or not isinstance(html_doc, str):
            return
        with contextlib.suppress(RuntimeError):
            self.preview.set_markdown_html(
                html_doc,
                base_dir=self._base_dir,
                scroll_ratio=ratio,
            )

    def _on_text_changed(self) -> None:
        if self._view_mode is not ViewMode.EDIT:
            self._render_timer.start()

    def _current_editor_scroll_ratio(self) -> float:
        bar = self.editor.verticalScrollBar()
        maximum = bar.maximum()
        return (bar.value() / maximum) if maximum > 0 else 0.0

    def _on_editor_scrolled(self, _value: int) -> None:
        if not self._sync_scroll or self._syncing_scroll or self._view_mode is not ViewMode.SPLIT:
            return
        self._syncing_scroll = True
        try:
            ratio = self._current_editor_scroll_ratio()
            p_bar = self.preview.verticalScrollBar()
            p_bar.setValue(round(ratio * p_bar.maximum()))
        finally:
            self._syncing_scroll = False
