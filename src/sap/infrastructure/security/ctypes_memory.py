"""Legacy alias for sap.apps.vault.infrastructure.security.ctypes_memory (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.infrastructure.security.ctypes_memory import *  # noqa: F403
else:
    from sap.apps.vault.infrastructure.security import ctypes_memory as _implementation

    sys.modules[__name__] = _implementation
