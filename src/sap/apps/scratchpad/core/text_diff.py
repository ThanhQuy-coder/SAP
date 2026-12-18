"""Pure-Python line-by-line Side-by-Side and Unified text diff engine."""

from __future__ import annotations

import difflib
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DiffRow:
    """Aligned comparison row between left and right text inputs."""

    kind: str  # "equal" | "replace" | "delete" | "insert"
    left_line_no: int | None
    right_line_no: int | None
    left_text: str
    right_text: str


@dataclass(frozen=True, slots=True)
class TextDiffResult:
    """Complete diff computation result with aligned rows, unified text, and counters."""

    rows: tuple[DiffRow, ...]
    unified_diff: str
    added_lines: int
    removed_lines: int
    changed_lines: int
    unchanged_lines: int


def _normalize_line(line: str, *, ignore_whitespace: bool, ignore_case: bool) -> str:
    val = line
    if ignore_whitespace:
        val = " ".join(val.split())
    if ignore_case:
        val = val.casefold()
    return val


def compute_text_diff(
    left_text: str,
    right_text: str,
    *,
    ignore_whitespace: bool = False,
    ignore_case: bool = False,
    left_label: str = "Original",
    right_label: str = "Modified",
) -> TextDiffResult:
    """Compute aligned Side-by-Side rows and Unified Diff between two strings."""
    left_lines = left_text.splitlines()
    right_lines = right_text.splitlines()

    norm_left = [
        _normalize_line(line, ignore_whitespace=ignore_whitespace, ignore_case=ignore_case)
        for line in left_lines
    ]
    norm_right = [
        _normalize_line(line, ignore_whitespace=ignore_whitespace, ignore_case=ignore_case)
        for line in right_lines
    ]

    matcher = difflib.SequenceMatcher(None, norm_left, norm_right, autojunk=False)
    rows: list[DiffRow] = []
    added = 0
    removed = 0
    changed = 0
    unchanged = 0

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                rows.append(
                    DiffRow(
                        kind="equal",
                        left_line_no=i1 + offset + 1,
                        right_line_no=j1 + offset + 1,
                        left_text=left_lines[i1 + offset],
                        right_text=right_lines[j1 + offset],
                    )
                )
                unchanged += 1
        elif tag == "delete":
            for idx in range(i1, i2):
                rows.append(
                    DiffRow(
                        kind="delete",
                        left_line_no=idx + 1,
                        right_line_no=None,
                        left_text=left_lines[idx],
                        right_text="",
                    )
                )
                removed += 1
        elif tag == "insert":
            for jdx in range(j1, j2):
                rows.append(
                    DiffRow(
                        kind="insert",
                        left_line_no=None,
                        right_line_no=jdx + 1,
                        left_text="",
                        right_text=right_lines[jdx],
                    )
                )
                added += 1
        elif tag == "replace":
            left_span = i2 - i1
            right_span = j2 - j1
            paired = min(left_span, right_span)
            for offset in range(paired):
                rows.append(
                    DiffRow(
                        kind="replace",
                        left_line_no=i1 + offset + 1,
                        right_line_no=j1 + offset + 1,
                        left_text=left_lines[i1 + offset],
                        right_text=right_lines[j1 + offset],
                    )
                )
                changed += 1
            for offset in range(paired, left_span):
                rows.append(
                    DiffRow(
                        kind="delete",
                        left_line_no=i1 + offset + 1,
                        right_line_no=None,
                        left_text=left_lines[i1 + offset],
                        right_text="",
                    )
                )
                removed += 1
            for offset in range(paired, right_span):
                rows.append(
                    DiffRow(
                        kind="insert",
                        left_line_no=None,
                        right_line_no=j1 + offset + 1,
                        left_text="",
                        right_text=right_lines[j1 + offset],
                    )
                )
                added += 1

    unified_lines = list(
        difflib.unified_diff(
            left_lines,
            right_lines,
            fromfile=left_label,
            tofile=right_label,
            lineterm="",
        )
    )

    return TextDiffResult(
        rows=tuple(rows),
        unified_diff="\n".join(unified_lines),
        added_lines=added,
        removed_lines=removed,
        changed_lines=changed,
        unchanged_lines=unchanged,
    )
