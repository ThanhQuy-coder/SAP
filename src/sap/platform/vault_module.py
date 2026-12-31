"""Legacy alias for sap.apps.vault.presentation.vault_module (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.presentation.vault_module import *  # noqa: F403
else:
    from sap.apps.vault.presentation import vault_module as _implementation

    sys.modules[__name__] = _implementation
