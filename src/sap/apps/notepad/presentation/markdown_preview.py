"""Offline-safe QTextBrowser Markdown preview pane blocking remote network fetches."""

from __future__ import annotations

import urllib.parse
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QImage, QTextDocument, QWheelEvent
from PySide6.QtWidgets import QTextBrowser, QWidget


class MarkdownPreviewPane(QTextBrowser):
    """Sanitized offline-first Markdown preview widget."""

    local_file_link_clicked = Signal(object)  # Path
    zoom_delta_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MarkdownPreview")
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setReadOnly(True)
        self._base_dir: Path | None = None
        self.anchorClicked.connect(self._on_anchor_clicked)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Support Ctrl+Wheel zooming synchronized with the editor."""
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = 10 if event.angleDelta().y() > 0 else -10
            self.zoom_delta_requested.emit(delta)
            event.accept()
            return
        super().wheelEvent(event)

    def set_markdown_html(
        self,
        html_doc: str,
        *,
        base_dir: Path | None = None,
        scroll_ratio: float | None = None,
    ) -> None:
        """Render themed HTML document while preserving optional relative scroll ratio."""
        self._base_dir = base_dir
        self.setHtml(html_doc)
        if scroll_ratio is not None:
            bar = self.verticalScrollBar()
            bar.setValue(round(max(0.0, min(1.0, scroll_ratio)) * bar.maximum()))

    def loadResource(self, res_type: int, name: QUrl | str) -> object:
        """Block all remote network resource loads (http/https/ftp/data) to protect privacy."""
        url = QUrl(name) if isinstance(name, str) else name
        scheme = url.scheme().lower()
        if scheme in {"http", "https", "ftp", "data", "javascript", "vbscript"}:
            return None
        if self._base_dir is not None and not url.isEmpty():
            raw_path = url.toLocalFile() if scheme == "file" else urllib.parse.unquote(url.path())
            rel = Path(raw_path)
            candidate = rel if rel.is_absolute() else (self._base_dir / rel)
            try:
                resolved = candidate.resolve()
                base_resolved = self._base_dir.resolve()
                if resolved.is_relative_to(base_resolved) and resolved.is_file():
                    if res_type == int(QTextDocument.ResourceType.ImageResource):
                        img = QImage(str(resolved))
                        if img.isNull():
                            return None
                        max_w = max(240, self.viewport().width() - 64)
                        if img.width() > max_w:
                            return img.scaledToWidth(
                                max_w, Qt.TransformationMode.SmoothTransformation
                            )
                        return img
                    return super().loadResource(res_type, QUrl.fromLocalFile(str(resolved)))
            except OSError:
                return None
        return None

    def _on_anchor_clicked(self, url: QUrl) -> None:
        raw = url.toString().strip()
        if not raw:
            return
        if raw.startswith("#"):
            self.scrollToAnchor(raw[1:])
            return
        scheme = url.scheme().lower()
        if scheme in {"http", "https", "mailto"}:
            QDesktopServices.openUrl(url)
            return
        if scheme in {"", "file"}:
            target_text = url.toLocalFile() if scheme == "file" else url.path()
            if not target_text:
                return
            candidate = Path(target_text)
            if not candidate.is_absolute() and self._base_dir is not None:
                candidate = self._base_dir / candidate
            if candidate.is_file():
                self.local_file_link_clicked.emit(candidate.resolve())
