"""Legacy alias for sap.apps.vault.application.backup_service (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.application.backup_service import *  # noqa: F403
else:
    from sap.apps.vault.application import backup_service as _implementation

    sys.modules[__name__] = _implementation
