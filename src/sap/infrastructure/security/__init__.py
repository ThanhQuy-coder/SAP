"""OS-level memory hygiene, Windows session monitor, and DPAPI Quick Unlock adapters."""

from sap.infrastructure.os_security.win32_dpapi import (
    InMemoryQuickUnlockStore,
    Win32DpapiQuickUnlockStore,
)
from sap.infrastructure.security.ctypes_memory import CtypesMemoryWiper
from sap.infrastructure.security.logging_config import (
    SecretRedactionFilter,
    configure_logging,
    default_log_dir,
    redact_text,
)
from sap.infrastructure.security.win32_session import Win32SessionMonitor

__all__ = [
    "CtypesMemoryWiper",
    "InMemoryQuickUnlockStore",
    "SecretRedactionFilter",
    "Win32DpapiQuickUnlockStore",
    "Win32SessionMonitor",
    "configure_logging",
    "default_log_dir",
    "redact_text",
]
