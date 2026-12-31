"""Legacy alias for sap.apps.vault.infrastructure.security.win32_session (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.infrastructure.security.win32_session import *  # noqa: F403
else:
    from sap.apps.vault.infrastructure.security import win32_session as _implementation

    sys.modules[__name__] = _implementation
