"""Pure-Python Find & Replace engine supporting literal, whole-word, and regex modes."""

from __future__ import annotations

import bisect
import re

from sap.apps.notepad.core.exceptions import InvalidSearchRegexError
from sap.apps.notepad.core.models import FindMatch, FindQuery


def compile_find_pattern(query: FindQuery) -> re.Pattern[str]:
    """Compile a FindQuery into a regex Pattern, raising InvalidSearchRegexError if invalid."""
    if not query.pattern:
        raise InvalidSearchRegexError("Search pattern must not be empty")
    raw = query.pattern if query.use_regex else re.escape(query.pattern)
    if query.whole_word:
        raw = rf"\b(?:{raw})\b"
    flags = re.MULTILINE
    if not query.case_sensitive:
        flags |= re.IGNORECASE
    try:
        return re.compile(raw, flags)
    except re.error as exc:
        raise InvalidSearchRegexError(f"Invalid regular expression: {exc}") from exc


def _line_starts(text: str) -> list[int]:
    starts = [0]
    idx = text.find("\n")
    while idx != -1:
        starts.append(idx + 1)
        idx = text.find("\n", idx + 1)
    return starts


def find_all_matches(text: str, query: FindQuery) -> list[FindMatch]:
    """Return all non-overlapping matches with 1-based line and column coordinates."""
    if not query.pattern:
        return []
    regex = compile_find_pattern(query)
    starts = _line_starts(text)
    matches: list[FindMatch] = []
    for m in regex.finditer(text):
        start, end = m.span()
        if start == end:
            # Skip zero-width matches to avoid infinite loops on patterns like `a*`
            continue
        line_idx = bisect.bisect_right(starts, start) - 1
        col = start - starts[line_idx] + 1
        matches.append(FindMatch(start=start, end=end, line=line_idx + 1, column=col))
    return matches


def replace_all_matches(
    text: str,
    query: FindQuery,
    replacement: str,
) -> tuple[str, int]:
    """Replace all matches cleanly and return ``(updated_text, count)``."""
    if not query.pattern:
        return text, 0
    regex = compile_find_pattern(query)
    if query.use_regex:
        try:
            return regex.subn(replacement, text)
        except re.error as exc:
            raise InvalidSearchRegexError(f"Invalid replacement pattern: {exc}") from exc
    return regex.subn(lambda _m: replacement, text)
