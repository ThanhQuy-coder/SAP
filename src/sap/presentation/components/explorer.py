"""OS file-manager integration helpers for Explorer, default app launch, and Recycle Bin."""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

_FO_DELETE = 3
_FOF_SILENT = 0x0004
_FOF_NOCONFIRMATION = 0x0010
_FOF_ALLOWUNDO = 0x0040
_FOF_NOERRORUI = 0x0400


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


def open_with_default_app(target_path: Path) -> bool:
    """Open a non-Markdown file with the user's Windows default associated application."""
    try:
        resolved = target_path.resolve()
    except OSError:
        return False
    if not resolved.exists():
        return False

    startfile_fn = getattr(os, "startfile", None)
    if sys.platform == "win32" and callable(startfile_fn):
        try:
            startfile_fn(str(resolved))
            return True
        except OSError:
            return False

    return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(str(resolved))))


def move_to_recycle_bin(target_path: Path) -> None:
    """Move ``target_path`` to Windows Recycle Bin (fallback to permanent delete off-Win32)."""
    resolved = target_path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(str(resolved))

    if sys.platform == "win32":
        from ctypes import wintypes

        class _SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [
                ("hwnd", wintypes.HWND),
                ("wFunc", wintypes.UINT),
                ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR),
                ("fFlags", wintypes.WORD),
                ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p),
                ("lpszProgressTitle", wintypes.LPCWSTR),
            ]

        shell32 = getattr(ctypes, "windll", None)
        if shell32 is not None:
            # Double-null terminated path required by SHFileOperationW
            p_from = ctypes.create_unicode_buffer(str(resolved) + "\0\0")
            op = _SHFILEOPSTRUCTW(
                hwnd=None,
                wFunc=_FO_DELETE,
                pFrom=ctypes.cast(p_from, wintypes.LPCWSTR),
                pTo=None,
                fFlags=_FOF_ALLOWUNDO | _FOF_NOCONFIRMATION | _FOF_NOERRORUI | _FOF_SILENT,
                fAnyOperationsAborted=False,
                hNameMappings=None,
                lpszProgressTitle=None,
            )
            rc = int(shell32.shell32.SHFileOperationW(ctypes.byref(op)))
            if rc != 0 or bool(op.fAnyOperationsAborted):
                raise OSError(f"SHFileOperationW failed with code {rc}")
            return

    if resolved.is_dir():
        shutil.rmtree(resolved)
    else:
        resolved.unlink()
