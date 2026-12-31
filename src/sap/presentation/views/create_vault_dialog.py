"""Legacy alias for sap.apps.vault.presentation.views.create_vault_dialog (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.presentation.views.create_vault_dialog import *  # noqa: F403
else:
    from sap.apps.vault.presentation.views import create_vault_dialog as _implementation

    sys.modules[__name__] = _implementation
