"""OS clipboard adapters (Win32 clipboard protection and fallback)."""

from sap.infrastructure.os_clipboard.fallback_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.os_clipboard.win32_clipboard import Win32ClipboardAdapter

__all__ = ["InMemoryClipboardAdapter", "Win32ClipboardAdapter"]
