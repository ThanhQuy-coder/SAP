"""Legacy alias for sap.apps.vault.core.interfaces.repository (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.core.interfaces.repository import *  # noqa: F403
else:
    from sap.apps.vault.core.interfaces import repository as _implementation

    sys.modules[__name__] = _implementation
