"""Legacy alias for sap.apps.vault.infrastructure.os_clipboard.win32_clipboard (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.infrastructure.os_clipboard.win32_clipboard import *  # noqa: F403
else:
    from sap.apps.vault.infrastructure.os_clipboard import win32_clipboard as _implementation

    sys.modules[__name__] = _implementation
