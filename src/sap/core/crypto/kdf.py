"""Legacy alias for sap.apps.vault.core.crypto.kdf (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.core.crypto.kdf import *  # noqa: F403
else:
    from sap.apps.vault.core.crypto import kdf as _implementation

    sys.modules[__name__] = _implementation
