"""Atomic HTML and QPdfWriter PDF exporters for SAP Notepad (zero QtWebEngine/QtPdf)."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import (
    QFont,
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


def write_rendered_html_to_pdf(dest: Path, html_doc: str) -> Path:
    """Print pre-rendered HTML5 into an A4 PDF file atomically on the GUI thread."""
    resolved = dest.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = resolved.parent / f".{resolved.name}.{uuid.uuid4().hex}.tmp"

    try:
        writer = QPdfWriter(str(tmp_path))
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        writer.setPageMargins(QMarginsF(16, 16, 16, 16), QPageLayout.Unit.Millimeter)
        writer.setTitle(resolved.stem)

        doc = QTextDocument()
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
) -> Path:
    """Export rendered Markdown to PDF atomically using PySide6.QtGui.QPdfWriter."""
    _ = theme_name  # PDF print output always uses clean light paper palette
    html_doc = renderer.render_html(markdown_text, theme_name="light", for_pdf=True)
    return write_rendered_html_to_pdf(dest, html_doc)
