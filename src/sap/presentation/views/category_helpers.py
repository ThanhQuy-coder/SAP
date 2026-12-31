"""Legacy alias for sap.apps.vault.presentation.views.category_helpers (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.presentation.views.category_helpers import *  # noqa: F403
else:
    from sap.apps.vault.presentation.views import category_helpers as _implementation

    sys.modules[__name__] = _implementation
