"""Legacy alias for sap.apps.vault.core.password.generator (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.core.password.generator import *  # noqa: F403
else:
    from sap.apps.vault.core.password import generator as _implementation

    sys.modules[__name__] = _implementation
