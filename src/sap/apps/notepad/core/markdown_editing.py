"""Pure-Python Markdown editing intelligence (lists, quotes, tasks, code blocks, renumbering)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_FENCE_RE = re.compile(r"^(\s*(?:>\s*)*)(```|~~~)(.*)$")
_HEADING_LINE_RE = re.compile(r"^(\s*(?:>\s*)*)(#{1,6})\s+(.*)$")
_OUTLINE_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_QUOTE_PREFIX_RE = re.compile(r"^(\s*)((?:>\s*)+)(.*)$")
_TASK_LINE_RE = re.compile(r"^(\s*(?:>\s*)*)([-*+]|\d+[.)])\s+\[([ xX])\]\s*(.*)$")
_UNORDERED_LINE_RE = re.compile(r"^(\s*(?:>\s*)*)([-*+])\s+(.*)$")
_ORDERED_LINE_RE = re.compile(r"^(\s*(?:>\s*)*)(\d+)([.)])\s+(.*)$")
_SPLIT_HEAD_RE = re.compile(r"^(\s*)((?:>\s*)*)(.*)$")
_TASK_REST_RE = re.compile(r"^([-*+]|\d+[.)])\s+\[([ xX])\]\s*(.*)$")
_ORD_MARKER_RE = re.compile(r"^(\d+)([.)])$")
_UNORD_REST_RE = re.compile(r"^([-*+])\s+(.*)$")
_ORD_REST_RE = re.compile(r"^(\d+)([.)])\s+(.*)$")
_HEAD_REST_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_OUTER_QUOTE_RE = re.compile(r"^>\s?")


@dataclass(frozen=True, slots=True)
class ParsedMarkdownLine:
    """Structured decomposition of one Markdown line preserving indent and quote layers."""

    indent: str
    quote_prefix: str
    heading_level: int
    list_kind: str  # "" | "unordered" | "ordered" | "task"
    list_marker: str  # "-", "*", "+", "1.", etc.
    ordered_num: int | None
    ordered_sep: str
    task_state: str  # "" | " " | "x"
    body: str


def parse_markdown_line(line: str) -> ParsedMarkdownLine:
    """Decompose ``line`` into indent, quote layers, heading/list/task markers, and body."""
    head_m = _SPLIT_HEAD_RE.match(line)
    indent = head_m.group(1) if head_m else ""
    raw_quotes = head_m.group(2) if head_m else ""
    rest = head_m.group(3) if head_m else line
    quote_prefix = "> " * raw_quotes.count(">")

    task_m = _TASK_REST_RE.match(rest)
    if task_m:
        marker, state, body = task_m.groups()
        ord_m = _ORD_MARKER_RE.match(marker)
        return ParsedMarkdownLine(
            indent=indent,
            quote_prefix=quote_prefix,
            heading_level=0,
            list_kind="task",
            list_marker=marker,
            ordered_num=int(ord_m.group(1)) if ord_m else None,
            ordered_sep=ord_m.group(2) if ord_m else "",
            task_state="x" if state.lower() == "x" else " ",
            body=body,
        )

    unord_m = _UNORD_REST_RE.match(rest)
    if unord_m:
        marker, body = unord_m.groups()
        return ParsedMarkdownLine(
            indent=indent,
            quote_prefix=quote_prefix,
            heading_level=0,
            list_kind="unordered",
            list_marker=marker,
            ordered_num=None,
            ordered_sep="",
            task_state="",
            body=body,
        )

    ord_line_m = _ORD_REST_RE.match(rest)
    if ord_line_m:
        num_str, sep, body = ord_line_m.groups()
        return ParsedMarkdownLine(
            indent=indent,
            quote_prefix=quote_prefix,
            heading_level=0,
            list_kind="ordered",
            list_marker=f"{num_str}{sep}",
            ordered_num=int(num_str),
            ordered_sep=sep,
            task_state="",
            body=body,
        )

    heading_m = _HEAD_REST_RE.match(rest)
    if heading_m:
        hashes, body = heading_m.groups()
        return ParsedMarkdownLine(
            indent=indent,
            quote_prefix=quote_prefix,
            heading_level=len(hashes),
            list_kind="",
            list_marker="",
            ordered_num=None,
            ordered_sep="",
            task_state="",
            body=body,
        )

    return ParsedMarkdownLine(
        indent=indent,
        quote_prefix=quote_prefix,
        heading_level=0,
        list_kind="",
        list_marker="",
        ordered_num=None,
        ordered_sep="",
        task_state="",
        body=rest,
    )


def find_fenced_code_block(
    lines: list[str],
    line_idx: int,
) -> tuple[bool, int | None, int | None, str]:
    """Return ``(inside_body, open_idx, close_idx, block_prefix)`` for ``line_idx``."""
    in_fence = False
    fence_char = ""
    fence_len = 0
    open_idx: int | None = None
    open_prefix = ""

    for idx, line in enumerate(lines):
        m = _FENCE_RE.match(line)
        if m:
            prefix, marker, info = m.groups()
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                open_idx = idx
                open_prefix = prefix
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and not info.strip():
                if open_idx is not None and open_idx < line_idx < idx:
                    return True, open_idx, idx, open_prefix
                if idx == line_idx or open_idx == line_idx:
                    return False, open_idx, idx, open_prefix
                in_fence = False
                fence_char = ""
                fence_len = 0
                open_idx = None
                open_prefix = ""

    if in_fence and open_idx is not None and open_idx < line_idx:
        return True, open_idx, None, open_prefix
    return False, None, None, ""


def compute_smart_newline(
    line_text: str,
    *,
    inside_code_block: bool = False,
) -> tuple[bool, str, bool]:
    """Compute smart newline continuation on ``line_text``.

    Returns:
        ``(handled, text_to_insert, clear_current_line)``
    """
    if inside_code_block:
        leading_ws = line_text[: len(line_text) - len(line_text.lstrip(" \t"))]
        return True, f"\n{leading_ws}", False

    parsed = parse_markdown_line(line_text)
    prefix = f"{parsed.indent}{parsed.quote_prefix}"

    if parsed.list_kind == "task":
        if not parsed.body.strip():
            return True, "", True
        marker = "-" if parsed.ordered_num is not None else parsed.list_marker
        return True, f"\n{prefix}{marker} [ ] ", False

    if parsed.list_kind == "unordered":
        if not parsed.body.strip():
            return True, "", True
        return True, f"\n{prefix}{parsed.list_marker} ", False

    if parsed.list_kind == "ordered" and parsed.ordered_num is not None:
        if not parsed.body.strip():
            return True, "", True
        next_num = parsed.ordered_num + 1
        return True, f"\n{prefix}{next_num}{parsed.ordered_sep} ", False

    if parsed.quote_prefix:
        if not parsed.body.strip():
            return True, "", True
        return True, f"\n{prefix}", False

    return False, "", False


def toggle_task_checkbox(line_text: str) -> str:
    """Toggle `- [ ]` <-> `- [x]` on a task line, or convert list/quote/plain line to task."""
    parsed = parse_markdown_line(line_text)
    prefix = f"{parsed.indent}{parsed.quote_prefix}"

    if parsed.list_kind == "task":
        next_state = " " if parsed.task_state == "x" else "x"
        return f"{prefix}{parsed.list_marker} [{next_state}] {parsed.body}"

    if parsed.list_kind == "unordered":
        return f"{prefix}{parsed.list_marker} [ ] {parsed.body}"

    if parsed.list_kind == "ordered":
        return f"{prefix}- [ ] {parsed.body}"

    if not parsed.body.strip():
        return f"{prefix}- [ ] "
    return f"{prefix}- [ ] {parsed.body}"


def toggle_quote_lines(lines: list[str]) -> list[str]:
    """Toggle one ``> `` quote layer across ``lines`` while keeping leading indentation."""
    non_empty = [ln for ln in lines if ln.strip()]
    all_quoted = bool(non_empty) and all(parse_markdown_line(ln).quote_prefix for ln in non_empty)
    out: list[str] = []
    for line in lines:
        if not line.strip():
            out.append(line)
            continue
        m = _SPLIT_HEAD_RE.match(line)
        indent = m.group(1) if m else ""
        raw_quotes = m.group(2) if m else ""
        rest = m.group(3) if m else line
        if all_quoted:
            # Remove exactly one outer '>' marker cleanly
            stripped = _OUTER_QUOTE_RE.sub("", raw_quotes, count=1)
            out.append(f"{indent}{stripped}{rest}")
        else:
            out.append(f"{indent}> {raw_quotes}{rest}")
    return out


def toggle_bullet_lines(lines: list[str]) -> list[str]:
    """Toggle unordered ``- `` bullets across ``lines`` without stacking prefixes."""
    parsed_list = [parse_markdown_line(ln) for ln in lines]
    non_empty = [p for p, raw in zip(parsed_list, lines, strict=True) if raw.strip()]
    all_bullets = bool(non_empty) and all(p.list_kind == "unordered" for p in non_empty)

    out: list[str] = []
    for raw, parsed in zip(lines, parsed_list, strict=True):
        if len(lines) > 1 and not raw.strip():
            out.append(raw)
            continue
        prefix = f"{parsed.indent}{parsed.quote_prefix}"
        if all_bullets:
            out.append(f"{prefix}{parsed.body}")
        else:
            out.append(f"{prefix}- {parsed.body}")
    return out


def toggle_numbered_lines(lines: list[str]) -> list[str]:
    """Toggle sequential ``1. 2. 3.`` numbering across ``lines`` without stacking prefixes."""
    parsed_list = [parse_markdown_line(ln) for ln in lines]
    non_empty = [p for p, raw in zip(parsed_list, lines, strict=True) if raw.strip()]
    all_ordered = bool(non_empty) and all(p.list_kind == "ordered" for p in non_empty)

    out: list[str] = []
    counter = 1
    for raw, parsed in zip(lines, parsed_list, strict=True):
        if len(lines) > 1 and not raw.strip():
            out.append(raw)
            continue
        prefix = f"{parsed.indent}{parsed.quote_prefix}"
        if all_ordered:
            out.append(f"{prefix}{parsed.body}")
        else:
            out.append(f"{prefix}{counter}. {parsed.body}")
            counter += 1
    return out


def toggle_task_lines(lines: list[str]) -> list[str]:
    """Toggle task state or convert plain/list/quote lines to tasks across ``lines``."""
    if len(lines) == 1:
        return [toggle_task_checkbox(lines[0])]
    parsed_list = [parse_markdown_line(ln) for ln in lines]
    non_empty = [p for p, raw in zip(parsed_list, lines, strict=True) if raw.strip()]
    if non_empty and all(p.list_kind == "task" for p in non_empty):
        all_done = all(p.task_state == "x" for p in non_empty)
        target_state = " " if all_done else "x"
        out: list[str] = []
        for raw, parsed in zip(lines, parsed_list, strict=True):
            if not raw.strip():
                out.append(raw)
                continue
            prefix = f"{parsed.indent}{parsed.quote_prefix}"
            out.append(f"{prefix}{parsed.list_marker} [{target_state}] {parsed.body}")
        return out
    return [toggle_task_checkbox(ln) if ln.strip() else ln for ln in lines]


def toggle_heading_prefix(line_text: str, level: int) -> str:
    """Toggle or replace a Markdown ATX heading level ``1..6`` on ``line_text``."""
    clamped = max(1, min(6, level))
    target_prefix = "#" * clamped + " "
    parsed = parse_markdown_line(line_text)
    prefix = f"{parsed.indent}{parsed.quote_prefix}"
    if parsed.heading_level == clamped:
        return f"{prefix}{parsed.body}"
    return f"{prefix}{target_prefix}{parsed.body}"


def toggle_heading_lines(lines: list[str], level: int) -> list[str]:
    """Toggle ATX heading level across ``lines`` preserving indent and quotes."""
    return [toggle_heading_prefix(ln, level) if ln.strip() else ln for ln in lines]


def _indent_width(indent: str) -> int:
    return sum(4 if ch == "\t" else 1 for ch in indent)


def renumber_ordered_lists(
    lines: list[str],
    *,
    reset_at_line: int | None = None,
) -> list[str]:
    """Renumber contiguous ordered list siblings at each indent/quote depth cleanly.

    Skips fenced code blocks completely and continues numbering across a single
    blank line when subsequent numbered items do not explicitly restart at ``1``.
    """
    result = list(lines)
    n_lines = len(result)
    next_non_blank_idx = [-1] * n_lines
    next_seen = -1
    for i in range(n_lines - 1, -1, -1):
        if result[i].strip():
            next_seen = i
        next_non_blank_idx[i] = next_seen

    # Key: (indent, quote_prefix) -> next expected number
    counters: dict[tuple[str, str], int] = {}
    in_fence = False
    fence_char = ""
    fence_len = 0

    for idx, line in enumerate(result):
        fence_m = _FENCE_RE.match(line)
        if fence_m:
            _prefix, marker, info = fence_m.groups()
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and not info.strip():
                in_fence = False
                fence_char = ""
                fence_len = 0
                continue
        if in_fence:
            continue

        if not line.strip():
            # O(1) lookup of next non-blank line to decide if blank line separates distinct lists
            look_idx = next_non_blank_idx[idx]
            next_parsed = parse_markdown_line(result[look_idx]) if look_idx != -1 else None
            if next_parsed is not None and next_parsed.list_kind == "ordered":
                key = (next_parsed.indent, next_parsed.quote_prefix)
                if key in counters and next_parsed.ordered_num == 1:
                    counters.pop(key, None)
                # Drop deeper nested counters
                next_w = _indent_width(next_parsed.indent)
                for k in list(counters):
                    if _indent_width(k[0]) > next_w or k[1] != next_parsed.quote_prefix:
                        counters.pop(k, None)
            else:
                counters.clear()
            continue

        parsed = parse_markdown_line(line)
        cur_w = _indent_width(parsed.indent)

        # Clear any counters deeper than current indent or with different quote layer
        for k in list(counters):
            if _indent_width(k[0]) > cur_w or k[1] != parsed.quote_prefix:
                counters.pop(k, None)

        if parsed.list_kind == "ordered" and parsed.ordered_num is not None:
            key = (parsed.indent, parsed.quote_prefix)
            if reset_at_line is not None and idx == reset_at_line:
                expected = 1
            elif key in counters:
                expected = counters[key]
            else:
                expected = 1 if parsed.ordered_num == 1 else parsed.ordered_num
            if parsed.ordered_num != expected:
                prefix = f"{parsed.indent}{parsed.quote_prefix}"
                result[idx] = f"{prefix}{expected}{parsed.ordered_sep} {parsed.body}"
            counters[key] = expected + 1
        elif parsed.list_kind in {"unordered", "task"}:
            # Same-level unordered/task list breaks ordered sequence at this depth
            counters.pop((parsed.indent, parsed.quote_prefix), None)
        else:
            # Non-list text at same or shallower indent clears active counters at >= cur_w
            for k in list(counters):
                if _indent_width(k[0]) >= cur_w:
                    counters.pop(k, None)

    return result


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
        if (
            selected.startswith(prefix)
            and selected.endswith(end_delim)
            and len(selected) >= len(prefix) + len(end_delim)
        ):
            inner = selected[len(prefix) : len(selected) - len(end_delim)]
            updated = text[:start] + inner + text[end:]
            return updated, start, start + len(inner)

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


def extract_markdown_headings(markdown_text: str) -> list[tuple[int, int, str]]:
    """Extract ``(line_1based, level, heading_title)`` skipping fenced code blocks."""
    headings: list[tuple[int, int, str]] = []
    in_fence = False
    fence_char = ""
    for idx, line in enumerate(markdown_text.splitlines(), start=1):
        fence_m = _FENCE_RE.match(line)
        if fence_m:
            marker = fence_m.group(2)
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
        heading_m = _OUTLINE_HEADING_RE.match(line)
        if heading_m:
            hashes, title = heading_m.groups()
            headings.append((idx, len(hashes), title.strip()))
    return headings
