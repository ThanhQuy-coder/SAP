"""Pure-Python parser and validator for Diceware wordlists."""

from __future__ import annotations

from sap.apps.vault.core.exceptions import CryptoError

MIN_WORDLIST_SIZE = 256


def parse_wordlist(raw_text: str) -> tuple[str, ...]:
    """Parse newline-delimited words (supporting plain or ``code\\tword`` lines)."""
    words: list[str] = []
    seen: set[str] = set()
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        word = parts[-1].strip().lower()
        if word.isalpha() and word not in seen:
            seen.add(word)
            words.append(word)
    if len(words) < MIN_WORDLIST_SIZE:
        raise CryptoError(
            f"Wordlist must contain at least {MIN_WORDLIST_SIZE} unique words, got {len(words)}"
        )
    return tuple(words)
