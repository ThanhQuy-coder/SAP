"""OS-level memory hygiene and Windows session monitor adapters."""

from sap.apps.vault.infrastructure.security.ctypes_memory import CtypesMemoryWiper
from sap.apps.vault.infrastructure.security.win32_session import Win32SessionMonitor
from sap.platform.logging_config import (
    SecretRedactionFilter,
    configure_logging,
    default_log_dir,
    redact_text,
)

__all__ = [
    "CtypesMemoryWiper",
    "SecretRedactionFilter",
    "Win32SessionMonitor",
    "configure_logging",
    "default_log_dir",
    "redact_text",
]
