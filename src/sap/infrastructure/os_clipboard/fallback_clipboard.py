"""Legacy alias for sap.apps.vault.infrastructure.os_clipboard.fallback_clipboard (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.infrastructure.os_clipboard.fallback_clipboard import *  # noqa: F403
else:
    from sap.apps.vault.infrastructure.os_clipboard import fallback_clipboard as _implementation

    sys.modules[__name__] = _implementation
