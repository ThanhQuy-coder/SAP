"""Pure-Python Markdown editing intelligence (list continuation, wrapping, tasks, headings)."""

from __future__ import annotations

import re

_TASK_RE = re.compile(r"^(\s*)([-*+])\s+\[([ xX])\]\s*(.*)$")
_UNORDERED_RE = re.compile(r"^(\s*)([-*+])\s+(.*)$")
_ORDERED_RE = re.compile(r"^(\s*)(\d+)([.)])\s+(.*)$")
_QUOTE_RE = re.compile(r"^(\s*(?:>\s*)+)(.*)$")
_TASK_TOGGLE_RE = re.compile(r"^(\s*(?:[-*+]|\d+[.)])\s+\[)([ xX])(\].*)$")
_LIST_MARKER_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_HEADING_LINE_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")


def compute_smart_newline(line_text: str) -> tuple[bool, str, bool]:
    """Compute Markdown list/quote continuation after pressing Enter on ``line_text``.

    Returns:
        ``(handled, text_to_insert, clear_current_line)``
    """
    task_m = _TASK_RE.match(line_text)
    if task_m:
        indent, marker, _state, body = task_m.groups()
        if not body.strip():
            return True, "", True
        return True, f"\n{indent}{marker} [ ] ", False

    unordered_m = _UNORDERED_RE.match(line_text)
    if unordered_m:
        indent, marker, body = unordered_m.groups()
        if not body.strip():
            return True, "", True
        return True, f"\n{indent}{marker} ", False

    ordered_m = _ORDERED_RE.match(line_text)
    if ordered_m:
        indent, num_str, sep, body = ordered_m.groups()
        if not body.strip():
            return True, "", True
        next_num = int(num_str) + 1
        return True, f"\n{indent}{next_num}{sep} ", False

    quote_m = _QUOTE_RE.match(line_text)
    if quote_m:
        prefix, body = quote_m.groups()
        if not body.strip():
            return True, "", True
        normalized_prefix = prefix if prefix.endswith(" ") else f"{prefix} "
        return True, f"\n{normalized_prefix}", False

    return False, "", False


def toggle_task_checkbox(line_text: str) -> str:
    """Toggle `- [ ]` <-> `- [x]` on a task line, or convert a list/plain line to a task."""
    task_m = _TASK_TOGGLE_RE.match(line_text)
    if task_m:
        head, state, tail = task_m.groups()
        next_state = " " if state.lower() == "x" else "x"
        return f"{head}{next_state}{tail}"

    list_m = _LIST_MARKER_RE.match(line_text)
    if list_m:
        indent, marker, body = list_m.groups()
        return f"{indent}{marker} [ ] {body}"

    stripped = line_text.lstrip()
    indent = line_text[: len(line_text) - len(stripped)]
    if not stripped:
        return f"{indent}- [ ] "
    return f"{indent}- [ ] {stripped}"


def apply_wrap_format(
    text: str,
    sel_start: int,
    sel_end: int,
    prefix: str,
    suffix: str | None = None,
    *,
    placeholder: str = "text",
) -> tuple[str, int, int]:
    """Wrap or unwrap ``text[sel_start:sel_end]`` with Markdown inline delimiters."""
    end_delim = prefix if suffix is None else suffix
    start = min(sel_start, sel_end)
    end = max(sel_start, sel_end)
    selected = text[start:end]

    if selected:
        # Unwrap if user already selected the delimiters
        if (
            selected.startswith(prefix)
            and selected.endswith(end_delim)
            and len(selected) >= len(prefix) + len(end_delim)
        ):
            inner = selected[len(prefix) : len(selected) - len(end_delim)]
            updated = text[:start] + inner + text[end:]
            return updated, start, start + len(inner)

        # Unwrap if delimiters immediately surround the selection
        before_ok = start >= len(prefix) and text[start - len(prefix) : start] == prefix
        after_ok = text[end : end + len(end_delim)] == end_delim
        if before_ok and after_ok:
            updated = text[: start - len(prefix)] + selected + text[end + len(end_delim) :]
            new_start = start - len(prefix)
            return updated, new_start, new_start + len(selected)

        wrapped = f"{prefix}{selected}{end_delim}"
        updated = text[:start] + wrapped + text[end:]
        return updated, start + len(prefix), start + len(prefix) + len(selected)

    inserted = f"{prefix}{placeholder}{end_delim}"
    updated = text[:start] + inserted + text[end:]
    return updated, start + len(prefix), start + len(prefix) + len(placeholder)


def toggle_heading_prefix(line_text: str, level: int) -> str:
    """Toggle or replace a Markdown ATX heading level ``1..6`` on ``line_text``."""
    clamped = max(1, min(6, level))
    target_prefix = "#" * clamped + " "
    m = re.match(r"^(\s*)(#{1,6})\s+(.*)$", line_text)
    if m:
        indent, existing_hashes, body = m.groups()
        if len(existing_hashes) == clamped:
            return f"{indent}{body}"
        return f"{indent}{target_prefix}{body}"
    stripped = line_text.lstrip()
    indent = line_text[: len(line_text) - len(stripped)]
    return f"{indent}{target_prefix}{stripped}"


def extract_markdown_headings(markdown_text: str) -> list[tuple[int, int, str]]:
    """Extract ``(line_1based, level, heading_title)`` skipping fenced code blocks."""
    headings: list[tuple[int, int, str]] = []
    in_fence = False
    fence_char = ""
    for idx, line in enumerate(markdown_text.splitlines(), start=1):
        fence_m = _FENCE_RE.match(line)
        if fence_m:
            marker = fence_m.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                continue
            if marker[0] == fence_char:
                in_fence = False
                fence_char = ""
                continue
        if in_fence:
            continue
        heading_m = _HEADING_LINE_RE.match(line)
        if heading_m:
            hashes, title = heading_m.groups()
            headings.append((idx, len(hashes), title.strip()))
    return headings
