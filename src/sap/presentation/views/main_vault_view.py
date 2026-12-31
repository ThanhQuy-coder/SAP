"""Legacy alias for sap.apps.vault.presentation.views.main_vault_view (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.presentation.views.main_vault_view import *  # noqa: F403
else:
    from sap.apps.vault.presentation.views import main_vault_view as _implementation

    sys.modules[__name__] = _implementation
