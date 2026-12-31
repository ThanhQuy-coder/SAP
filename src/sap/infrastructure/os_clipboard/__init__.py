"""OS clipboard adapters (Win32 clipboard protection, POSIX, and fallback)."""

from sap.apps.vault.infrastructure.os_clipboard.fallback_clipboard import InMemoryClipboardAdapter
from sap.apps.vault.infrastructure.os_clipboard.posix_clipboard import PosixClipboardAdapter
from sap.apps.vault.infrastructure.os_clipboard.win32_clipboard import Win32ClipboardAdapter

__all__ = ["InMemoryClipboardAdapter", "PosixClipboardAdapter", "Win32ClipboardAdapter"]
