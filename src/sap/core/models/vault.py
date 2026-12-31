"""Legacy alias for sap.apps.vault.core.models.vault (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.core.models.vault import *  # noqa: F403
else:
    from sap.apps.vault.core.models import vault as _implementation

    sys.modules[__name__] = _implementation
