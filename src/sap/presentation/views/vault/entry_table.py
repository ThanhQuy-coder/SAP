"""Legacy alias for sap.apps.vault.presentation.views.vault.entry_table (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.presentation.views.vault.entry_table import *  # noqa: F403
else:
    from sap.apps.vault.presentation.views.vault import entry_table as _implementation

    sys.modules[__name__] = _implementation
