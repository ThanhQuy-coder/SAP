"""Legacy alias for sap.apps.vault.infrastructure.cloud.gdrive_sync (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.infrastructure.cloud.gdrive_sync import *  # noqa: F403
else:
    from sap.apps.vault.infrastructure.cloud import gdrive_sync as _implementation

    sys.modules[__name__] = _implementation
