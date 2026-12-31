"""Legacy alias for sap.apps.vault.core.password.wordlist (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.core.password.wordlist import *  # noqa: F403
else:
    from sap.apps.vault.core.password import wordlist as _implementation

    sys.modules[__name__] = _implementation
