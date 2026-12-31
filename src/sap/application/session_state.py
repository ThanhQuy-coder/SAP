"""Legacy alias for sap.apps.vault.application.session_state (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.application.session_state import *  # noqa: F403
else:
    from sap.apps.vault.application import session_state as _implementation

    sys.modules[__name__] = _implementation
