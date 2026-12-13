"""Resource path resolution compatible with dev runs and PyInstaller bundles."""

from __future__ import annotations

import sys
from pathlib import Path


def resource_path(relative_path: str) -> Path:
    """Resolve an asset path under ``sap`` in both dev and frozen PyInstaller modes.

    Args:
        relative_path: Path relative to the ``sap`` package root
            (e.g. ``"presentation/themes/dark.qss"``).

    Returns:
        Absolute resolved ``Path`` to the requested resource.
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and isinstance(meipass, str):
        base = Path(meipass) / "sap"
    else:
        base = Path(__file__).resolve().parent.parent
    return base / relative_path
