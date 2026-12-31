"""Legacy alias for sap.apps.vault.presentation.views.settings_dialog (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.presentation.views.settings_dialog import *  # noqa: F403
else:
    from sap.apps.vault.presentation.views import settings_dialog as _implementation

    sys.modules[__name__] = _implementation
