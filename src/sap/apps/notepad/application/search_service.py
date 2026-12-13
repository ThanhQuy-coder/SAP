"""Search and replace application service for SAP Notepad."""

from __future__ import annotations

from sap.apps.notepad.core import (
    FindMatch,
    FindQuery,
    find_all_matches,
    replace_all_matches,
)


class SearchService:
    """Coordinates Find and Replace queries across document text."""

    def find_matches(self, text: str, query: FindQuery) -> list[FindMatch]:
        """Return all matching spans in ``text``."""
        return find_all_matches(text, query)

    def replace_all(
        self,
        text: str,
        query: FindQuery,
        replacement: str,
    ) -> tuple[str, int]:
        """Replace all matching spans and return updated text and replacement count."""
        return replace_all_matches(text, query, replacement)
