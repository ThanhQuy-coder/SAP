"""Opt-in per-user Windows 'Open with SAP' Explorer integration (HKCU only, no Admin needed)."""

from __future__ import annotations

import contextlib
import ctypes
import sys
from pathlib import Path
from typing import Protocol, runtime_checkable

SUPPORTED_OPEN_WITH_EXTENSIONS = (".md", ".markdown", ".txt")
WINDOWS_RUN_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WINDOWS_RUN_VALUE_NAME = "SAPWorkPlatform"


@runtime_checkable
class RegistryBackendPort(Protocol):
    """Abstracts HKCU Windows Registry key writes for safe unit testing."""

    def set_default_value(self, subkey: str, value: str) -> None:
        """Write default REG_SZ value for ``subkey`` under HKCU."""
        ...

    def get_default_value(self, subkey: str) -> str | None:
        """Read default REG_SZ value for ``subkey``, or None if absent."""
        ...

    def set_named_value(self, subkey: str, name: str, value: str) -> None:
        """Write named REG_SZ value for ``subkey`` under HKCU."""
        ...

    def get_named_value(self, subkey: str, name: str) -> str | None:
        """Read named REG_SZ value for ``subkey``, or None if absent."""
        ...

    def delete_named_value(self, subkey: str, name: str) -> None:
        """Delete a single named value under ``subkey`` if present."""
        ...

    def delete_tree(self, subkey: str) -> None:
        """Delete ``subkey`` and all child keys under HKCU if present."""
        ...


class InMemoryRegistryBackend:
    """In-memory HKCU double for unit and non-Windows testing."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.named_values: dict[tuple[str, str], str] = {}

    def set_default_value(self, subkey: str, value: str) -> None:
        self.values[subkey] = value

    def get_default_value(self, subkey: str) -> str | None:
        return self.values.get(subkey)

    def set_named_value(self, subkey: str, name: str, value: str) -> None:
        self.named_values[(subkey, name)] = value

    def get_named_value(self, subkey: str, name: str) -> str | None:
        return self.named_values.get((subkey, name))

    def delete_named_value(self, subkey: str, name: str) -> None:
        self.named_values.pop((subkey, name), None)

    def delete_tree(self, subkey: str) -> None:
        prefix = subkey.rstrip("\\") + "\\"
        for key in [k for k in self.values if k == subkey or k.startswith(prefix)]:
            del self.values[key]
        for pair in [p for p in self.named_values if p[0] == subkey or p[0].startswith(prefix)]:
            del self.named_values[pair]


class Win32HkcuRegistryBackend:
    """Per-user Windows HKCU registry adapter (requires zero elevation)."""

    def set_default_value(self, subkey: str, value: str) -> None:
        self.set_named_value(subkey, "", value)

    def get_default_value(self, subkey: str) -> str | None:
        return self.get_named_value(subkey, "")

    def set_named_value(self, subkey: str, name: str, value: str) -> None:
        if sys.platform != "win32":
            return
        import winreg

        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_WRITE) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    def get_named_value(self, subkey: str, name: str) -> str | None:
        if sys.platform != "win32":
            return None
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_READ) as key:
                val, _kind = winreg.QueryValueEx(key, name)
                return str(val)
        except OSError:
            return None

    def delete_named_value(self, subkey: str, name: str) -> None:
        if sys.platform != "win32":
            return
        import winreg

        with (
            contextlib.suppress(OSError),
            winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                subkey,
                0,
                winreg.KEY_SET_VALUE,
            ) as key,
        ):
            winreg.DeleteValue(key, name)

    def delete_tree(self, subkey: str) -> None:
        if sys.platform != "win32":
            return
        import winreg

        def _delete_rec(root_path: str) -> None:
            with contextlib.suppress(OSError):
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    root_path,
                    0,
                    winreg.KEY_READ | winreg.KEY_WRITE,
                ) as key:
                    sub_names: list[str] = []
                    idx = 0
                    while True:
                        try:
                            sub_names.append(winreg.EnumKey(key, idx))
                            idx += 1
                        except OSError:
                            break
                for sub in sub_names:
                    _delete_rec(f"{root_path}\\{sub}")
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, root_path)

        _delete_rec(subkey)


def _shell_subkey(ext: str) -> str:
    return rf"Software\Classes\SystemFileAssociations\{ext}\shell\SAPNotepad"


def resolve_sap_launch_command() -> str:
    """Return command string for launching SAP from Windows Explorer context menu."""
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}" "%1"'
    return f'"{Path(sys.executable).resolve()}" -m sap.main "%1"'


def resolve_sap_icon_location() -> str:
    """Return icon path/resource string referencing ``app_sap.ico`` or embedded EXE icon."""
    if getattr(sys, "frozen", False):
        return f"{Path(sys.executable).resolve()},0"
    dev_icon = Path(__file__).resolve().parent.parent / "assets" / "icons" / "app_sap.ico"
    if dev_icon.is_file():
        return str(dev_icon)
    return f"{Path(sys.executable).resolve()},0"


def _notify_shell_assoc_changed() -> None:
    if sys.platform != "win32":
        return
    with contextlib.suppress(Exception):
        shell32 = getattr(ctypes, "windll", None)
        if shell32 is not None:
            shell32.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)


def is_open_with_registered(backend: RegistryBackendPort | None = None) -> bool:
    """Return True if HKCU 'Open with SAP' entries exist for all supported text extensions."""
    reg = backend or Win32HkcuRegistryBackend()
    return all(
        reg.get_default_value(rf"{_shell_subkey(ext)}\command") is not None
        for ext in SUPPORTED_OPEN_WITH_EXTENSIONS
    )


def register_open_with_sap(
    *,
    label: str = "Open with SAP Notepad",
    launch_command: str | None = None,
    icon_location: str | None = None,
    backend: RegistryBackendPort | None = None,
) -> None:
    """Register opt-in per-user Windows Explorer context menu entries for `.md` & `.txt`."""
    reg = backend or Win32HkcuRegistryBackend()
    cmd = launch_command or resolve_sap_launch_command()
    icon = icon_location or resolve_sap_icon_location()
    for ext in SUPPORTED_OPEN_WITH_EXTENSIONS:
        base = _shell_subkey(ext)
        reg.set_default_value(base, label)
        reg.set_named_value(base, "Icon", icon)
        reg.set_default_value(rf"{base}\command", cmd)
    if backend is None:
        _notify_shell_assoc_changed()


def unregister_open_with_sap(backend: RegistryBackendPort | None = None) -> None:
    """Remove per-user Windows Explorer context menu entries for SAP Notepad cleanly."""
    reg = backend or Win32HkcuRegistryBackend()
    for ext in SUPPORTED_OPEN_WITH_EXTENSIONS:
        reg.delete_tree(_shell_subkey(ext))
    if backend is None:
        _notify_shell_assoc_changed()


def resolve_sap_autostart_command() -> str:
    """Return command string for launching SAP minimized on Windows user logon."""
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}" --minimized'
    return f'"{Path(sys.executable).resolve()}" -m sap.main --minimized'


def is_windows_autostart_enabled(backend: RegistryBackendPort | None = None) -> bool:
    """Return True if HKCU Run autostart entry for SAP Work Platform exists."""
    reg = backend or Win32HkcuRegistryBackend()
    return reg.get_named_value(WINDOWS_RUN_SUBKEY, WINDOWS_RUN_VALUE_NAME) is not None


def register_windows_autostart(
    *,
    launch_command: str | None = None,
    backend: RegistryBackendPort | None = None,
) -> None:
    """Register opt-in per-user Windows HKCU Run entry (no Admin rights needed)."""
    reg = backend or Win32HkcuRegistryBackend()
    cmd = launch_command or resolve_sap_autostart_command()
    reg.set_named_value(WINDOWS_RUN_SUBKEY, WINDOWS_RUN_VALUE_NAME, cmd)


def unregister_windows_autostart(backend: RegistryBackendPort | None = None) -> None:
    """Remove only SAPWorkPlatform from HKCU Run without disturbing other startup entries."""
    reg = backend or Win32HkcuRegistryBackend()
    reg.delete_named_value(WINDOWS_RUN_SUBKEY, WINDOWS_RUN_VALUE_NAME)
