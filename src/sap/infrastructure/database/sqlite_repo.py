"""Legacy alias for sap.apps.vault.infrastructure.database.sqlite_repo (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.infrastructure.database.sqlite_repo import *  # noqa: F403
else:
    from sap.apps.vault.infrastructure.database import sqlite_repo as _implementation

    sys.modules[__name__] = _implementation
