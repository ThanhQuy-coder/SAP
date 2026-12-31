"""Legacy alias for sap.apps.vault.presentation.views.main_window (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.presentation.views.main_window import *  # noqa: F403
else:
    from sap.apps.vault.presentation.views import main_window as _implementation

    sys.modules[__name__] = _implementation
