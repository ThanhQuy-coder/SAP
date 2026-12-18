"""Atomic HTML and QPdfWriter PDF exporters for SAP Notepad (zero QtWebEngine/QtPdf)."""

from __future__ import annotations

import os
import urllib.parse
import uuid
from pathlib import Path

from PySide6.QtCore import QMarginsF, Qt, QUrl
from PySide6.QtGui import (
    QFont,
    QImage,
    QPageLayout,
    QPageSize,
    QPdfWriter,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextFormat,
)

from sap.apps.notepad.core import DocumentStorageError
from sap.apps.notepad.infrastructure.markdown_renderer import MarkdownItRenderer


def _normalize_pdf_typography(doc: QTextDocument) -> None:
    """Enforce exact print font sizes: H1=16pt, H2..H6=14pt, normal body=13pt."""
    blk = doc.begin()
    while blk.isValid():
        heading_level = blk.blockFormat().headingLevel()
        if heading_level >= 1:
            target_pt = 16.0 if heading_level == 1 else 14.0
            it = blk.begin()
            while not it.atEnd():
                frag = it.fragment()
                it += 1
                if not frag.isValid():
                    continue
                cf = QTextCharFormat(frag.charFormat())
                family = cf.font().family().lower()
                if "consolas" in family or "mono" in family:
                    continue
                cf.clearProperty(QTextFormat.Property.FontSizeAdjustment)
                f = cf.font()
                f.setPointSizeF(target_pt)
                cf.setFont(f)
                cf.setFontPointSize(target_pt)
                cur = QTextCursor(doc)
                cur.setPosition(frag.position())
                cur.setPosition(frag.position() + frag.length(), QTextCursor.MoveMode.KeepAnchor)
                cur.setCharFormat(cf)
        blk = blk.next()


def export_markdown_html(
    dest: Path,
    markdown_text: str,
    *,
    theme_name: str,
    renderer: MarkdownItRenderer,
) -> Path:
    """Export Markdown as a self-contained themed HTML file atomically."""
    resolved = dest.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    html_bytes = renderer.render_html(markdown_text, theme_name=theme_name).encode("utf-8")
    tmp_path = resolved.parent / f".{resolved.name}.{uuid.uuid4().hex}.tmp"
    try:
        with tmp_path.open("wb") as handle:
            handle.write(html_bytes)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, resolved)
    except OSError as exc:
        raise DocumentStorageError(f"Failed to export HTML: {resolved.name}") from exc
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    return resolved


class _OfflinePdfTextDocument(QTextDocument):
    """QTextDocument blocking remote network loads while resolving safe local assets."""

    def __init__(self, base_dir: Path | None = None) -> None:
        super().__init__()
        self._base_dir = base_dir.resolve() if base_dir is not None else None

    def loadResource(self, res_type: int, name: QUrl) -> object:  # type: ignore[override]
        scheme = name.scheme().lower()
        if scheme in {"http", "https", "ftp", "data", "javascript", "vbscript"}:
            return None
        if self._base_dir is not None and not name.isEmpty():
            raw_path = name.toLocalFile() if scheme == "file" else urllib.parse.unquote(name.path())
            rel = Path(raw_path)
            candidate = rel if rel.is_absolute() else (self._base_dir / rel)
            try:
                resolved = candidate.resolve()
                if resolved.is_relative_to(self._base_dir) and resolved.is_file():
                    if res_type == int(QTextDocument.ResourceType.ImageResource):
                        img = QImage(str(resolved))
                        if not img.isNull() and img.width() > 620:
                            return img.scaledToWidth(
                                620, Qt.TransformationMode.SmoothTransformation
                            )
                        return img if not img.isNull() else None
                    return super().loadResource(res_type, QUrl.fromLocalFile(str(resolved)))
            except OSError:
                return None
        return None


def write_rendered_html_to_pdf(
    dest: Path,
    html_doc: str,
    *,
    base_dir: Path | None = None,
) -> Path:
    """Print pre-rendered HTML5 into an A4 PDF file atomically on the GUI thread."""
    resolved = dest.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = resolved.parent / f".{resolved.name}.{uuid.uuid4().hex}.tmp"

    try:
        writer = QPdfWriter(str(tmp_path))
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        writer.setPageMargins(QMarginsF(16, 16, 16, 16), QPageLayout.Unit.Millimeter)
        writer.setTitle(resolved.stem)

        doc = _OfflinePdfTextDocument(base_dir=base_dir)
        doc.setDefaultFont(QFont("Segoe UI", 13))
        doc.setHtml(html_doc)
        _normalize_pdf_typography(doc)
        doc.print_(writer)
        del writer
        os.replace(tmp_path, resolved)
    except OSError as exc:
        raise DocumentStorageError(f"Failed to export PDF: {resolved.name}") from exc
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    return resolved


def export_markdown_pdf(
    dest: Path,
    markdown_text: str,
    *,
    theme_name: str,
    renderer: MarkdownItRenderer,
    base_dir: Path | None = None,
) -> Path:
    """Export rendered Markdown to PDF atomically using PySide6.QtGui.QPdfWriter."""
    _ = theme_name  # PDF print output always uses clean light paper palette
    html_doc = renderer.render_html(markdown_text, theme_name="light", for_pdf=True)
    return write_rendered_html_to_pdf(dest, html_doc, base_dir=base_dir)
