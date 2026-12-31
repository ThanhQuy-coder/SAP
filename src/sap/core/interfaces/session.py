"""Legacy alias for sap.apps.vault.core.interfaces.session (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.core.interfaces.session import *  # noqa: F403
else:
    from sap.apps.vault.core.interfaces import session as _implementation

    sys.modules[__name__] = _implementation
