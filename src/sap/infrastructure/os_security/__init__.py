"""OS-specific DPAPI Quick Unlock adapters."""

from sap.infrastructure.os_security.win32_dpapi import (
    InMemoryQuickUnlockStore,
    Win32DpapiQuickUnlockStore,
)

__all__ = ["InMemoryQuickUnlockStore", "Win32DpapiQuickUnlockStore"]
