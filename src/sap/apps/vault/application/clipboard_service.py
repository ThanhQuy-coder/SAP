"""Clipboard security service with SHA-256 Smart Auto-Clear verification."""

from __future__ import annotations

import hashlib
import hmac

from sap.apps.vault.core.interfaces import ClipboardPort


class ClipboardService:
    """Copies secrets safely and clears clipboard only when SHA-256 hash matches."""

    def __init__(self, clipboard: ClipboardPort) -> None:
        self._clipboard = clipboard
        self._last_secret_sha256: bytes | None = None

    @property
    def has_pending_secret(self) -> bool:
        """Return True if a copied secret is awaiting auto-clear verification."""
        return self._last_secret_sha256 is not None

    def copy_secret(self, secret: str) -> None:
        """Write secret to clipboard and store only its SHA-256 digest in memory."""
        digest = hashlib.sha256(secret.encode("utf-8")).digest()
        self._clipboard.set_secret_text(secret)
        self._last_secret_sha256 = digest

    def clear_if_matches(self) -> bool:
        """Clear clipboard only if its current content still hashes to the copied secret."""
        expected = self._last_secret_sha256
        if expected is None:
            return False

        current_text = self._clipboard.read_text()
        current_hash = hashlib.sha256(current_text.encode("utf-8")).digest()
        matches = hmac.compare_digest(current_hash, expected)
        if matches:
            # Keep the digest if the OS rejects the clear. Recheck on retry.
            self._clipboard.clear()
        self._last_secret_sha256 = None
        return matches

    def clear_state(self) -> None:
        """Forget tracked digest without altering unrelated clipboard contents."""
        self._last_secret_sha256 = None
