"""Offline-safe QTextBrowser Markdown preview pane blocking remote network fetches."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QTextBrowser, QWidget


class MarkdownPreviewPane(QTextBrowser):
    """Sanitized offline-first Markdown preview widget."""

    local_file_link_clicked = Signal(object)  # Path

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MarkdownPreview")
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setReadOnly(True)
        self._base_dir: Path | None = None
        self.anchorClicked.connect(self._on_anchor_clicked)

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
            rel = Path(url.toLocalFile() if scheme == "file" else url.path())
            candidate = rel if rel.is_absolute() else (self._base_dir / rel)
            try:
                resolved = candidate.resolve()
                base_resolved = self._base_dir.resolve()
                if resolved.is_relative_to(base_resolved) and resolved.is_file():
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
