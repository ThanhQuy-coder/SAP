"""Legacy alias for sap.apps.vault.presentation.views.vault.entry_details (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.presentation.views.vault.entry_details import *  # noqa: F403
else:
    from sap.apps.vault.presentation.views.vault import entry_details as _implementation

    sys.modules[__name__] = _implementation
