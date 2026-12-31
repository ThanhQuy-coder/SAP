"""Pure text edits for Notepad. The widget owns Qt cursors and undo boundaries."""

import re
from dataclasses import dataclass

from sap.apps.notepad.core.markdown_editing import parse_markdown_line

_OPEN_TO_CLOSE: dict[str, str] = {
    "(": ")",
    "[": "]",
    "{": "}",
    '"': '"',
    "`": "`",
    "*": "*",
}
_CLOSING_CHARS = frozenset(_OPEN_TO_CLOSE.values())
_SYMMETRIC_PAIRS = frozenset({'"', "`", "*"})
_LIST_OR_QUOTE_LINE_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|>\s*)")


def minimal_edit(full_text: str, updated: str) -> tuple[int, int, str]:
    """Return the smallest replaced range so unrelated blocks retain their state."""
    p_len = 0
    max_p = min(len(full_text), len(updated))
    while p_len < max_p and full_text[p_len] == updated[p_len]:
        p_len += 1
    s_len = 0
    max_s = min(len(full_text) - p_len, len(updated) - p_len)
    while (
        s_len < max_s and full_text[len(full_text) - 1 - s_len] == updated[len(updated) - 1 - s_len]
    ):
        s_len += 1
    return p_len, len(full_text) - s_len, updated[p_len : len(updated) - s_len]


def fenced_selection(selected: str, before_on_line: str, after_on_line: str) -> str:
    lead = "\n" if before_on_line.strip() else ""
    trail = "\n" if after_on_line.strip() else ""
    inner = selected.strip("\n")
    return f"{lead}```\n{inner}\n```{trail}"


def code_template(line_text: str) -> tuple[str, int]:
    """Return the fence and the caret offset relative to the original block."""
    parsed = parse_markdown_line(line_text)
    prefix = f"{parsed.indent}{parsed.quote_prefix}"
    lead = "\n" if line_text.strip() else ""
    opening = f"{lead}{prefix}```\n{prefix}"
    return f"{opening}\n{prefix}\n{prefix}```", (len(line_text) if lead else 0) + len(opening)


def link_template(selected: str) -> tuple[str, int, int]:
    """Select the placeholder label for a URL, otherwise select the URL field."""
    if selected.strip().startswith(("http://", "https://", "mailto:")):
        return f"[link]({selected.strip()})", 1, 5
    label = selected or "link"
    start = len(label) + 3
    return f"[{label}](https://)", start, start + len("https://")


def table_template(line_text: str, previous: str) -> str:
    parsed = parse_markdown_line(line_text)
    prefix = f"{parsed.indent}{parsed.quote_prefix}"
    rows = (
        f"{prefix}| Column 1 | Column 2 |\n{prefix}| :--- | :--- |\n{prefix}| Value 1 | Value 2 |\n"
    )
    lead = "\n" if line_text.strip() else ""
    if previous.strip():
        lead += "\n"
    return lead + rows


@dataclass(frozen=True, slots=True)
class PairEdit:
    text: str = ""
    skip: bool = False


def pair_edit(ch: str, line: str, position: int, selected: str) -> PairEdit | None:
    if selected and ch in _OPEN_TO_CLOSE:
        return PairEdit(f"{ch}{selected}{_OPEN_TO_CLOSE[ch]}")
    next_char = line[position : position + 1]
    prev_char = line[position - 1 : position] if position > 0 else ""
    if ch in _CLOSING_CHARS and next_char == ch and (ch not in _SYMMETRIC_PAIRS or prev_char != ch):
        return PairEdit(skip=True)
    if ch not in _OPEN_TO_CLOSE or (ch in _SYMMETRIC_PAIRS and prev_char.isalnum()):
        return None
    return PairEdit(ch + _OPEN_TO_CLOSE[ch])


def indent_at_start(line: str, position: int, *, markdown: bool) -> bool:
    leading = len(line) - len(line.lstrip(" \t"))
    return position <= leading or (markdown and bool(_LIST_OR_QUOTE_LINE_RE.match(line)))


def outdent_width(line: str, tab_size: int) -> int:
    if line.startswith("\t"):
        return 1
    return min(tab_size, len(line) - len(line.lstrip(" ")))
