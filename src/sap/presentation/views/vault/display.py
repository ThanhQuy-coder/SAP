"""Legacy alias for sap.apps.vault.presentation.views.vault.display (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.presentation.views.vault.display import *  # noqa: F403
else:
    from sap.apps.vault.presentation.views.vault import display as _implementation

    sys.modules[__name__] = _implementation
