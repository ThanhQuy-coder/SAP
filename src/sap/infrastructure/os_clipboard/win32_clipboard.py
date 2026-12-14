"""Win32 clipboard adapter preventing Windows Clipboard History and Cloud Sync capture."""

from __future__ import annotations

import ctypes
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from typing import Any

from sap.core.exceptions import ClipboardError

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

FORMAT_EXCLUDE_MONITOR = "ExcludeClipboardContentFromMonitorProcessing"
FORMAT_CAN_INCLUDE_HISTORY = "CanIncludeInClipboardHistory"
FORMAT_CAN_UPLOAD_CLOUD = "CanUploadToCloudClipboard"


class Win32ClipboardAdapter:
    """Windows ctypes clipboard implementation with Win+V and Cloud exclusions."""

    _user32: Any
    _kernel32: Any
    _retry_attempts: int
    _retry_delay_s: float

    def __init__(self, *, retry_attempts: int = 5, retry_delay_s: float = 0.01) -> None:
        if sys.platform != "win32":  # pragma: no cover
            raise ClipboardError("Win32ClipboardAdapter is only supported on Windows")
        self._retry_attempts = retry_attempts
        self._retry_delay_s = retry_delay_s
        self._user32 = ctypes.windll.user32
        self._kernel32 = ctypes.windll.kernel32
        self._configure_prototypes()

    def _configure_prototypes(self) -> None:
        self._user32.OpenClipboard.argtypes = [wintypes.HWND]
        self._user32.OpenClipboard.restype = wintypes.BOOL
        self._user32.CloseClipboard.argtypes = []
        self._user32.CloseClipboard.restype = wintypes.BOOL
        self._user32.EmptyClipboard.argtypes = []
        self._user32.EmptyClipboard.restype = wintypes.BOOL
        self._user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
        self._user32.RegisterClipboardFormatW.restype = wintypes.UINT
        self._user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        self._user32.SetClipboardData.restype = wintypes.HANDLE
        self._user32.GetClipboardData.argtypes = [wintypes.UINT]
        self._user32.GetClipboardData.restype = wintypes.HANDLE
        self._user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
        self._user32.IsClipboardFormatAvailable.restype = wintypes.BOOL

        self._kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        self._kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        self._kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        self._kernel32.GlobalLock.restype = ctypes.c_void_p
        self._kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        self._kernel32.GlobalUnlock.restype = wintypes.BOOL
        self._kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
        self._kernel32.GlobalFree.restype = wintypes.HGLOBAL

    @contextmanager
    def _open_clipboard(self) -> Iterator[None]:
        opened = False
        for attempt in range(self._retry_attempts):
            if self._user32.OpenClipboard(None):
                opened = True
                break
            if attempt < self._retry_attempts - 1:
                time.sleep(self._retry_delay_s)
        if not opened:
            raise ClipboardError("Unable to open Windows clipboard")
        try:
            yield
        finally:
            self._user32.CloseClipboard()

    def _set_global_bytes(self, fmt: int, payload: bytes) -> None:
        hmem = self._kernel32.GlobalAlloc(GMEM_MOVEABLE, len(payload))
        if not hmem:
            raise ClipboardError("GlobalAlloc failed for clipboard payload")
        ptr = self._kernel32.GlobalLock(hmem)
        if not ptr:
            self._kernel32.GlobalFree(hmem)
            raise ClipboardError("GlobalLock failed for clipboard payload")
        try:
            ctypes.memmove(ptr, payload, len(payload))
        finally:
            self._kernel32.GlobalUnlock(hmem)
        if not self._user32.SetClipboardData(fmt, hmem):
            self._kernel32.GlobalFree(hmem)
            raise ClipboardError("SetClipboardData failed")

    def _set_dword_format(self, format_name: str, value: int) -> None:
        fmt = int(self._user32.RegisterClipboardFormatW(format_name))
        if fmt == 0:
            raise ClipboardError(f"RegisterClipboardFormatW failed for {format_name}")
        dword_bytes = ctypes.c_uint32(value)
        self._set_global_bytes(fmt, bytes(dword_bytes))

    def set_secret_text(self, text: str) -> None:
        """Write Unicode secret text and mark clipboard flags to exclude history/cloud."""
        encoded = (text + "\x00").encode("utf-16-le")
        with self._open_clipboard():
            if not self._user32.EmptyClipboard():
                raise ClipboardError("EmptyClipboard failed")
            self._set_dword_format(FORMAT_EXCLUDE_MONITOR, 1)
            self._set_dword_format(FORMAT_CAN_INCLUDE_HISTORY, 0)
            self._set_dword_format(FORMAT_CAN_UPLOAD_CLOUD, 0)
            self._set_global_bytes(CF_UNICODETEXT, encoded)

    def read_text(self) -> str:
        """Read current Unicode text from Windows clipboard, or empty string if absent."""
        with self._open_clipboard():
            if not self._user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
                return ""
            handle = self._user32.GetClipboardData(CF_UNICODETEXT)
            if not handle:
                return ""
            ptr = self._kernel32.GlobalLock(handle)
            if not ptr:
                return ""
            try:
                return ctypes.wstring_at(ptr)
            finally:
                self._kernel32.GlobalUnlock(handle)

    def clear(self) -> None:
        """Empty the Windows clipboard."""
        with self._open_clipboard():
            if not self._user32.EmptyClipboard():
                raise ClipboardError("EmptyClipboard failed")
