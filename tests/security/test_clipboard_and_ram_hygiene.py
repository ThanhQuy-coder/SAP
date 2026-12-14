"""Security tests for ClipboardService Smart Auto-Clear, Win32 flags, and RAM wiping."""

from __future__ import annotations

import ctypes
import hashlib
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import sap.infrastructure.os_clipboard.win32_clipboard as win32_clipboard
from sap.application import ClipboardService
from sap.core.exceptions import ClipboardError
from sap.infrastructure.os_clipboard import (
    InMemoryClipboardAdapter,
    PosixClipboardAdapter,
    Win32ClipboardAdapter,
)
from sap.infrastructure.security import CtypesMemoryWiper, Win32SessionMonitor


def test_clipboard_smart_auto_clear_checks_sha256_hash() -> None:
    """ClipboardService clears only if clipboard hash still matches the copied secret."""
    port = InMemoryClipboardAdapter()
    svc = ClipboardService(port)

    secret = "MyTopSecretPwd!42"
    svc.copy_secret(secret)

    assert port.read_text() == secret
    assert port.last_flags == {
        "ExcludeClipboardContentFromMonitorProcessing": 1,
        "CanIncludeInClipboardHistory": 0,
        "CanUploadToCloudClipboard": 0,
    }
    assert svc.has_pending_secret is True
    # Confirm plaintext secret is not kept on service instance
    assert svc._last_secret_sha256 == hashlib.sha256(secret.encode("utf-8")).digest()

    # If user copies something else before timeout, Smart Auto-Clear preserves new content
    port.set_secret_text("unrelated user text")
    assert svc.clear_if_matches() is False
    assert port.read_text() == "unrelated user text"
    assert svc.has_pending_secret is False

    # If unchanged, Smart Auto-Clear wipes clipboard
    svc.copy_secret(secret)
    assert svc.clear_if_matches() is True
    assert port.read_text() == ""


def test_ctypes_memory_wiper_overwrites_bytearray_in_place() -> None:
    """CtypesMemoryWiper zeroes mutable bytearray memory cleanly."""
    wiper = CtypesMemoryWiper()
    buf = bytearray(b"0123456789ABCDEF0123456789ABCDEF")
    wiper.wipe(buf)
    assert buf == bytearray(32)

    empty = bytearray()
    wiper.wipe(empty)
    assert empty == bytearray()


def test_win32_clipboard_adapter_registers_privacy_formats(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Win32ClipboardAdapter sets exclusion formats alongside CF_UNICODETEXT."""
    mock_user32 = MagicMock()
    mock_kernel32 = MagicMock()
    monkeypatch.setattr(win32_clipboard, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(
        win32_clipboard,
        "ctypes",
        SimpleNamespace(
            c_size_t=ctypes.c_size_t,
            c_uint32=ctypes.c_uint32,
            c_void_p=ctypes.c_void_p,
            windll=SimpleNamespace(user32=mock_user32, kernel32=mock_kernel32),
        ),
    )

    registered: list[str] = []
    set_formats: list[int] = []

    mock_user32.OpenClipboard.return_value = 1
    mock_user32.EmptyClipboard.return_value = 1
    mock_user32.CloseClipboard.return_value = 1

    def _register(name: str) -> int:
        registered.append(name)
        return 0xC000 + len(registered)

    def _set_data(fmt: int, payload: bytes) -> None:
        _ = payload
        set_formats.append(fmt)

    mock_user32.RegisterClipboardFormatW.side_effect = _register
    mock_user32.IsClipboardFormatAvailable.return_value = 0
    adapter = Win32ClipboardAdapter(retry_attempts=2, retry_delay_s=0.0)
    monkeypatch.setattr(adapter, "_set_global_bytes", _set_data)
    adapter.set_secret_text("SecretToken99!")

    assert registered == [
        "ExcludeClipboardContentFromMonitorProcessing",
        "CanIncludeInClipboardHistory",
        "CanUploadToCloudClipboard",
    ]
    assert 13 in set_formats  # CF_UNICODETEXT
    assert mock_user32.CloseClipboard.call_count == 1
    assert adapter.read_text() == ""

    adapter.clear()
    assert mock_user32.EmptyClipboard.call_count == 2

    mock_user32.OpenClipboard.return_value = 0
    with pytest.raises(ClipboardError):
        adapter.clear()


def test_win32_session_monitor_lifecycle_and_callback() -> None:
    """Win32SessionMonitor starts/stops cleanly and invokes callback on lock trigger."""
    triggered: list[str] = []
    monitor = Win32SessionMonitor()
    monitor.start(lambda: triggered.append("locked"))
    try:
        monitor._trigger_lock()
        assert triggered == ["locked"]
    finally:
        monitor.stop()


def test_posix_clipboard_adapter_uses_native_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    """PosixClipboardAdapter dispatches pbcopy/pbpaste or wl-copy/xclip cleanly."""
    adapter = PosixClipboardAdapter()
    monkeypatch.setattr(adapter, "_platform", "linux")
    monkeypatch.setattr("shutil.which", lambda tool: f"/usr/bin/{tool}" if "wl-" in tool else None)

    recorded: list[tuple[list[str], bytes | None]] = []

    def _fake_run(
        cmd: list[str],
        *,
        input: bytes | None = None,
        capture_output: bool = False,
        check: bool = False,
    ) -> MagicMock:
        _ = capture_output, check
        recorded.append((cmd, input))
        proc = MagicMock()
        proc.stdout = b"RestoredSecret"
        return proc

    monkeypatch.setattr("subprocess.run", _fake_run)
    adapter.set_secret_text("PosixSecret")
    assert adapter.read_text() == "RestoredSecret"
    adapter.clear()
    assert recorded[0] == (["wl-copy"], b"PosixSecret")
    assert recorded[1] == (["wl-paste", "-n"], None)
    assert recorded[2] == (["wl-copy"], b"")
