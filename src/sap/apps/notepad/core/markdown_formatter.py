"""Pure-Python VS Code-style Markdown document formatter (GFM tables, headings, lists, fences)."""

from __future__ import annotations

import re

from sap.apps.notepad.core.markdown_editing import renumber_ordered_lists

_FENCE_OPEN_RE = re.compile(r"^(\s*(?:>\s*)*)(`{3,}|~{3,})(.*)$")
_ATX_HEADING_SPACE_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+[ \t]*)?$")
_ATX_HEADING_COMPACT_RE = re.compile(r"^(#{2,6})([^\s#].*)$")
_THEMATIC_BREAK_RE = re.compile(r"^(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$")
_BLOCKQUOTE_RE = re.compile(r"^(\s*)((?:>[ \t]*)+)(.*)$")
_TASK_ITEM_RE = re.compile(r"^(\s*)([-*+])[ \t]+\[([ xX])\][ \t]*(.*)$")
_UNORDERED_ITEM_RE = re.compile(r"^(\s*)([*+\-])[ \t]+(.*)$")
_ORDERED_ITEM_RE = re.compile(r"^(\s*)(\d+)([.)])[ \t]+(.*)$")
_TABLE_ALIGN_CELL_RE = re.compile(r"^:?-{3,}:?$")
_HARD_BREAK_SUFFIX_RE = re.compile(r"^(.*?[^ \t]) {2}$")


def _split_frontmatter(lines: list[str]) -> tuple[list[str], list[str]]:
    """Separate optional YAML frontmatter at top of document (preserved verbatim)."""
    if not lines or lines[0].strip() != "---":
        return [], lines
    for idx in range(1, len(lines)):
        if lines[idx].strip() in {"---", "..."}:
            return lines[: idx + 1], lines[idx + 1 :]
    return [], lines


def _split_table_cells(line: str) -> list[str]:
    """Split a GFM table row into trimmed cells ignoring escaped pipes and inline code."""
    raw = line.strip()
    if raw.startswith("|"):
        raw = raw[1:]
    if raw.endswith("|") and not raw.endswith(r"\|"):
        raw = raw[:-1]

    cells: list[str] = []
    buf: list[str] = []
    in_code = False
    code_fence_len = 0
    idx = 0
    n = len(raw)

    while idx < n:
        ch = raw[idx]
        if ch == "\\" and idx + 1 < n and raw[idx + 1] == "|":
            buf.append(r"\|")
            idx += 2
            continue
        if ch == "`":
            tick_end = idx
            while tick_end < n and raw[tick_end] == "`":
                tick_end += 1
            tick_len = tick_end - idx
            if not in_code:
                in_code = True
                code_fence_len = tick_len
            elif tick_len == code_fence_len:
                in_code = False
                code_fence_len = 0
            buf.append(raw[idx:tick_end])
            idx = tick_end
            continue
        if ch == "|" and not in_code:
            cells.append("".join(buf).strip())
            buf = []
            idx += 1
            continue
        buf.append(ch)
        idx += 1

    cells.append("".join(buf).strip())
    return cells


def _is_table_delimiter_row(line: str) -> list[str] | None:
    """Return column alignment specs if ``line`` is a valid GFM table delimiter row."""
    if "|" not in line and "-" not in line:
        return None
    cells = _split_table_cells(line)
    if not cells or (len(cells) == 1 and "|" not in line):
        return None
    alignments: list[str] = []
    for cell in cells:
        compact = cell.replace(" ", "")
        if not _TABLE_ALIGN_CELL_RE.match(compact):
            return None
        left = compact.startswith(":")
        right = compact.endswith(":")
        if left and right:
            alignments.append("center")
        elif right:
            alignments.append("right")
        elif left:
            alignments.append("left")
        else:
            alignments.append("default")
    return alignments


def _format_table_block(rows: list[str], alignments: list[str]) -> list[str]:
    """Align header, delimiter, and body rows of a GFM table cleanly."""
    parsed_rows = [_split_table_cells(rows[0])]
    for body_row in rows[2:]:
        parsed_rows.append(_split_table_cells(body_row))

    col_count = max(len(alignments), max(len(r) for r in parsed_rows))
    norm_align = list(alignments) + ["default"] * (col_count - len(alignments))
    norm_rows = [r + [""] * (col_count - len(r)) for r in parsed_rows]

    widths = [3] * col_count
    for r in norm_rows:
        for col_idx, cell in enumerate(r):
            widths[col_idx] = max(widths[col_idx], len(cell))

    def _pad_cell(cell: str, width: int, align: str) -> str:
        pad = width - len(cell)
        if pad <= 0:
            return cell
        if align == "right":
            return (" " * pad) + cell
        if align == "center":
            left_pad = pad // 2
            right_pad = pad - left_pad
            return (" " * left_pad) + cell + (" " * right_pad)
        return cell + (" " * pad)

    def _delim_cell(width: int, align: str) -> str:
        if align == "center":
            return ":" + ("-" * max(1, width - 2)) + ":"
        if align == "right":
            return ("-" * max(2, width - 1)) + ":"
        if align == "left":
            return ":" + ("-" * max(2, width - 1))
        return "-" * width

    header_line = (
        "| "
        + " | ".join(_pad_cell(c, widths[i], norm_align[i]) for i, c in enumerate(norm_rows[0]))
        + " |"
    )
    delim_line = (
        "| " + " | ".join(_delim_cell(widths[i], norm_align[i]) for i in range(col_count)) + " |"
    )
    out = [header_line, delim_line]
    for body in norm_rows[1:]:
        out.append(
            "| "
            + " | ".join(_pad_cell(c, widths[i], norm_align[i]) for i, c in enumerate(body))
            + " |"
        )
    return out


def _trim_trailing_preserving_hard_break(line: str) -> str:
    """Strip trailing spaces/tabs except an exact 2-space Markdown hard line break."""
    if not line.strip():
        return ""
    if _HARD_BREAK_SUFFIX_RE.match(line):
        return line
    return line.rstrip(" \t")


def _normalize_blockquote_prefix(line: str) -> tuple[str, str]:
    """Normalize blockquote marker spacing (e.g. ``>>text`` -> ``> > text``)."""
    m = _BLOCKQUOTE_RE.match(line)
    if not m:
        return "", line
    indent, raw_quotes, rest = m.groups()
    prefix = indent + ("> " * raw_quotes.count(">"))
    return prefix, rest


def _normalize_content_line(line: str) -> tuple[str, str]:
    """Normalize one non-fence, non-table line and return ``(formatted_line, kind)``."""
    trimmed = _trim_trailing_preserving_hard_break(line)
    if not trimmed:
        return "", "blank"

    quote_prefix, rest = _normalize_blockquote_prefix(trimmed)
    is_quoted = bool(quote_prefix)

    # Thematic break (top-level only when no text)
    if not is_quoted and _THEMATIC_BREAK_RE.match(rest.strip()):
        return "---", "hr"

    # ATX heading (top-level or quoted)
    h_space = _ATX_HEADING_SPACE_RE.match(rest)
    if h_space:
        hashes, title = h_space.groups()
        return f"{quote_prefix}{hashes} {title.strip()}", "heading"
    h_compact = _ATX_HEADING_COMPACT_RE.match(rest)
    if h_compact:
        hashes, title = h_compact.groups()
        return f"{quote_prefix}{hashes} {title.strip()}", "heading"

    # Task list item
    task_m = _TASK_ITEM_RE.match(rest)
    if task_m:
        indent, _marker, state, body = task_m.groups()
        norm_state = "x" if state.lower() == "x" else " "
        norm_body = _trim_trailing_preserving_hard_break(body)
        return f"{quote_prefix}{indent}- [{norm_state}] {norm_body}".rstrip(
            " \t"
        ) if not norm_body else f"{quote_prefix}{indent}- [{norm_state}] {norm_body}", "list"

    # Unordered list item
    unord_m = _UNORDERED_ITEM_RE.match(rest)
    if unord_m:
        indent, _marker, body = unord_m.groups()
        norm_body = _trim_trailing_preserving_hard_break(body)
        return f"{quote_prefix}{indent}- {norm_body}", "list"

    # Ordered list item
    ord_m = _ORDERED_ITEM_RE.match(rest)
    if ord_m:
        indent, num_str, sep, body = ord_m.groups()
        norm_body = _trim_trailing_preserving_hard_break(body)
        return f"{quote_prefix}{indent}{num_str}{sep} {norm_body}", "list"

    if is_quoted:
        if not rest.strip():
            return quote_prefix.rstrip(), "quote"
        return f"{quote_prefix}{_trim_trailing_preserving_hard_break(rest)}", "quote"

    return trimmed, "text"


def _append_blank_if_needed(out: list[str]) -> None:
    if out and out[-1] != "":
        out.append("")


def format_markdown_document(text: str) -> str:
    """Format a Markdown document cleanly (VS Code-style) preserving code blocks & frontmatter.

    Rules applied idempotently:
    - Preserves YAML frontmatter and fenced code blocks verbatim.
    - Aligns GFM table columns and normalizes alignment delimiter rows.
    - Normalizes ATX heading spacing and ensures blank lines around headings,
      tables, thematic breaks, and top-level fenced code blocks.
    - Normalizes unordered list markers to ``-``, task checkboxes to ``[ ]``/``[x]``,
      ordered list numbering sequentially, and blockquote ``> `` spacing.
    - Strips trailing whitespace (preserving exact 2-space hard breaks), collapses
      repeated blank lines to one, and ends non-empty documents with a single ``\\n``.
    """
    if not text or not text.strip():
        return ""

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    raw_lines = normalized.split("\n")
    frontmatter, body_lines = _split_frontmatter(raw_lines)

    out: list[str] = []
    if frontmatter:
        out.extend(frontmatter)
        out.append("")

    idx = 0
    total = len(body_lines)
    prev_kind = "blank"
    body_start_idx = len(out)

    while idx < total:
        line = body_lines[idx]

        # 1. Fenced code block (preserved verbatim)
        fence_m = _FENCE_OPEN_RE.match(line)
        if fence_m:
            _prefix, marker, _info = fence_m.groups()
            fence_char = marker[0]
            fence_len = len(marker)
            is_top_level = not line.lstrip(" \t").startswith(">")
            if is_top_level and prev_kind != "blank" and prev_kind != "list":
                _append_blank_if_needed(out)

            out.append(line.rstrip(" \t"))
            idx += 1
            while idx < total:
                inner = body_lines[idx]
                out.append(inner)
                idx += 1
                close_m = _FENCE_OPEN_RE.match(inner)
                if (
                    close_m
                    and close_m.group(2)[0] == fence_char
                    and len(close_m.group(2)) >= fence_len
                    and not close_m.group(3).strip()
                ):
                    break
            prev_kind = "fence"
            if is_top_level and idx < total and body_lines[idx].strip():
                out.append("")
                prev_kind = "blank"
            continue

        # 2. GFM Table block (header + delimiter + 0+ pipe rows)
        if "|" in line and idx + 1 < total:
            alignments = _is_table_delimiter_row(body_lines[idx + 1])
            if alignments is not None:
                table_rows = [line, body_lines[idx + 1]]
                idx += 2
                while idx < total and body_lines[idx].strip() and "|" in body_lines[idx]:
                    if _FENCE_OPEN_RE.match(body_lines[idx]):
                        break
                    table_rows.append(body_lines[idx])
                    idx += 1

                if prev_kind != "blank":
                    _append_blank_if_needed(out)
                out.extend(_format_table_block(table_rows, alignments))
                prev_kind = "table"
                if idx < total and body_lines[idx].strip():
                    out.append("")
                    prev_kind = "blank"
                continue

        # 3. Normal line
        formatted, kind = _normalize_content_line(line)
        if kind == "blank":
            if out and out[-1] != "":
                out.append("")
            prev_kind = "blank"
            idx += 1
            continue

        if kind in {"heading", "hr"}:
            if prev_kind != "blank" and len(out) > body_start_idx:
                _append_blank_if_needed(out)
            out.append(formatted)
            prev_kind = kind
            if idx + 1 < total and body_lines[idx + 1].strip():
                out.append("")
                prev_kind = "blank"
            idx += 1
            continue

        out.append(formatted)
        prev_kind = kind
        idx += 1

    # Remove trailing blank lines
    while out and out[-1] == "":
        out.pop()
    # Remove leading blank lines if no frontmatter
    while not frontmatter and out and out[0] == "":
        out.pop(0)

    # Renumber ordered lists sequentially outside fenced code blocks
    if frontmatter:
        fm_len = len(frontmatter)
        if len(out) > fm_len + 1:
            body_part = renumber_ordered_lists(out[fm_len + 1 :])
            out = [*frontmatter, "", *body_part]
        else:
            out = list(frontmatter)
    else:
        out = renumber_ordered_lists(out)

    return ("\n".join(out) + "\n") if out else ""
