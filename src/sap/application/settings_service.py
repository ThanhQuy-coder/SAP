"""Legacy alias for sap.platform.settings_service (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.platform.settings_service import *  # noqa: F403
else:
    from sap.platform import settings_service as _implementation

    sys.modules[__name__] = _implementation
