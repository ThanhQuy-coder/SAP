"""Pure-Python text metrics calculator for Notepad status bar."""

from __future__ import annotations

from sap.apps.notepad.core.models import DocumentStats


def compute_document_stats(text: str) -> DocumentStats:
    """Compute line count, word count, char count, and reading time estimate (~200 wpm)."""
    if not text:
        return DocumentStats(lines=1, words=0, chars=0, reading_minutes=0)
    lines = text.count("\n") + 1
    words = len(text.split())
    chars = len(text)
    reading_minutes = max(1, (words + 199) // 200) if words > 0 else 0
    return DocumentStats(
        lines=lines,
        words=words,
        chars=chars,
        reading_minutes=reading_minutes,
    )
