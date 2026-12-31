"""Windows session lock and power suspend monitor using Win32 message-only window."""

from __future__ import annotations

import ctypes
import sys
import threading
from collections.abc import Callable

WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_POWERBROADCAST = 0x0218
PBT_APMSUSPEND = 0x0004
WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_LOCK = 0x7
NOTIFY_FOR_THIS_SESSION = 0


class Win32SessionMonitor:
    """Listens for Windows Lock (Win+L) and Sleep events on a background thread."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._hwnd: int | None = None
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._on_lock_requested: Callable[[], None] | None = None

    def start(self, on_lock_requested: Callable[[], None]) -> None:
        """Start monitoring session lock/suspend events."""
        ready_event: threading.Event | None = None
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                self._on_lock_requested = on_lock_requested
                return
            self._on_lock_requested = on_lock_requested
            if sys.platform != "win32":
                return
            self._ready.clear()
            ready_event = self._ready
            self._thread = threading.Thread(
                target=self._run_message_loop,
                name="sap-win32-session-monitor",
                daemon=True,
            )
            self._thread.start()
        if ready_event is not None:
            ready_event.wait(timeout=2.0)

    def stop(self) -> None:
        """Stop monitoring and close the hidden message-only window."""
        with self._lock:
            hwnd = self._hwnd
            thread = self._thread
            self._on_lock_requested = None
        if sys.platform == "win32" and hwnd:
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            user32.PostMessageW.argtypes = [
                wintypes.HWND,
                wintypes.UINT,
                wintypes.WPARAM,
                wintypes.LPARAM,
            ]
            user32.PostMessageW.restype = wintypes.BOOL
            user32.PostMessageW(wintypes.HWND(hwnd), WM_CLOSE, 0, 0)
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        with self._lock:
            self._hwnd = None
            self._thread = None

    def _trigger_lock(self) -> None:
        cb = self._on_lock_requested
        if cb is not None:
            cb()

    def _run_message_loop(self) -> None:  # pragma: no cover - OS native message loop
        if sys.platform != "win32":
            self._ready.set()
            return

        from ctypes import wintypes

        hwnd_message = wintypes.HWND(-3)
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        wtsapi32 = ctypes.windll.wtsapi32

        lresult = ctypes.c_ssize_t
        wndproc_type = ctypes.WINFUNCTYPE(
            lresult,
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )

        class WNDCLASSEXW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("style", wintypes.UINT),
                ("lpfnWndProc", wndproc_type),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HANDLE),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HANDLE),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
                ("hIconSm", wintypes.HANDLE),
            ]

        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE

        user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
        user32.RegisterClassExW.restype = wintypes.ATOM

        user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
        user32.UnregisterClassW.restype = wintypes.BOOL

        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HWND,
            wintypes.HMENU,
            wintypes.HINSTANCE,
            wintypes.LPVOID,
        ]
        user32.CreateWindowExW.restype = wintypes.HWND

        user32.DestroyWindow.argtypes = [wintypes.HWND]
        user32.DestroyWindow.restype = wintypes.BOOL

        user32.PostQuitMessage.argtypes = [ctypes.c_int]
        user32.PostQuitMessage.restype = None

        user32.DefWindowProcW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.DefWindowProcW.restype = lresult

        user32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
        ]
        user32.GetMessageW.restype = wintypes.BOOL

        user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.TranslateMessage.restype = wintypes.BOOL

        user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.DispatchMessageW.restype = lresult

        wtsapi32.WTSRegisterSessionNotification.argtypes = [wintypes.HWND, wintypes.DWORD]
        wtsapi32.WTSRegisterSessionNotification.restype = wintypes.BOOL
        wtsapi32.WTSUnRegisterSessionNotification.argtypes = [wintypes.HWND]
        wtsapi32.WTSUnRegisterSessionNotification.restype = wintypes.BOOL

        def _wnd_proc(
            hwnd: int | None,
            msg: int,
            wparam: int,
            lparam: int,
        ) -> int:
            if msg == WM_WTSSESSION_CHANGE and wparam == WTS_SESSION_LOCK:
                self._trigger_lock()
                return 0
            if msg == WM_POWERBROADCAST and wparam == PBT_APMSUSPEND:
                self._trigger_lock()
                return 1
            if msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return int(user32.DefWindowProcW(hwnd, msg, wparam, lparam))

        proc_ref = wndproc_type(_wnd_proc)
        hinstance = kernel32.GetModuleHandleW(None)
        class_name = f"SAPSessionMonitor_{threading.get_ident()}"

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = proc_ref
        wc.hInstance = hinstance
        wc.lpszClassName = class_name

        hwnd = None
        registered = False
        try:
            atom = user32.RegisterClassExW(ctypes.byref(wc))
            if not atom:
                return
            registered = True

            hwnd = user32.CreateWindowExW(
                0,
                class_name,
                "SAPSessionMonitor",
                0,
                0,
                0,
                0,
                0,
                hwnd_message,
                None,
                hinstance,
                None,
            )
            if not hwnd:
                return

            with self._lock:
                self._hwnd = int(hwnd)

            wtsapi32.WTSRegisterSessionNotification(hwnd, NOTIFY_FOR_THIS_SESSION)
        finally:
            self._ready.set()

        if not hwnd:
            if registered:
                user32.UnregisterClassW(class_name, hinstance)
            return

        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            wtsapi32.WTSUnRegisterSessionNotification(hwnd)
            user32.UnregisterClassW(class_name, hinstance)
