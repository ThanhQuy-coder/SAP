"""Legacy alias for sap.platform.logging_config (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.platform.logging_config import *  # noqa: F403
else:
    from sap.platform import logging_config as _implementation

    sys.modules[__name__] = _implementation
