"""Atomic HTML and QPdfWriter PDF exporters for SAP Notepad (zero QtWebEngine/QtPdf)."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

from sap.apps.notepad.core import DocumentStorageError
from sap.apps.notepad.infrastructure.markdown_renderer import MarkdownItRenderer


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


def export_markdown_pdf(
    dest: Path,
    markdown_text: str,
    *,
    theme_name: str,
    renderer: MarkdownItRenderer,
) -> Path:
    """Export rendered Markdown to PDF atomically using PySide6.QtGui.QPdfWriter."""
    resolved = dest.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    html_doc = renderer.render_html(markdown_text, theme_name=theme_name)
    tmp_path = resolved.parent / f".{resolved.name}.{uuid.uuid4().hex}.tmp"

    try:
        writer = QPdfWriter(str(tmp_path))
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        writer.setPageMargins(QMarginsF(16, 16, 16, 16), QPageLayout.Unit.Millimeter)
        writer.setTitle(resolved.stem)

        doc = QTextDocument()
        doc.setHtml(html_doc)
        doc.print_(writer)
        del writer
        os.replace(tmp_path, resolved)
    except OSError as exc:
        raise DocumentStorageError(f"Failed to export PDF: {resolved.name}") from exc
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    return resolved
