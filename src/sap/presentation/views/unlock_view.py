"""Legacy alias for sap.apps.vault.presentation.views.unlock_view (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.presentation.views.unlock_view import *  # noqa: F403
else:
    from sap.apps.vault.presentation.views import unlock_view as _implementation

    sys.modules[__name__] = _implementation
