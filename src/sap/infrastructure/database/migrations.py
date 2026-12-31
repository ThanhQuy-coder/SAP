"""Legacy alias for sap.apps.vault.infrastructure.database.migrations (1.x)."""

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.apps.vault.infrastructure.database.migrations import *  # noqa: F403
    from sap.apps.vault.infrastructure.database.migrations import (
        _MIGRATION_STEPS as _MIGRATION_STEPS,
    )
else:
    from sap.apps.vault.infrastructure.database import migrations as _implementation

    sys.modules[__name__] = _implementation
