"""OS file-manager integration helpers for revealing notes and folders in Windows Explorer."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices


def reveal_in_explorer(target_path: Path, *, select_file: bool = True) -> bool:
    """Open Windows Explorer at ``target_path`` (highlighting the file if ``select_file``)."""
    try:
        resolved = target_path.resolve()
    except OSError:
        return False

    is_file = resolved.is_file()
    folder = resolved if resolved.is_dir() else resolved.parent
    if not is_file and not folder.is_dir():
        return False

    if sys.platform == "win32":
        args = (
            ["explorer.exe", f"/select,{resolved}"]
            if select_file and is_file
            else ["explorer.exe", str(folder)]
        )
        try:
            subprocess.Popen(args)  # noqa: S603
            return True
        except OSError:
            return False

    return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))))
