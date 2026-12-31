"""Legacy alias for sap.apps.vault.core.crypto.memory (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.core.crypto.memory import *  # noqa: F403
else:
    from sap.apps.vault.core.crypto import memory as _implementation

    sys.modules[__name__] = _implementation
