"""Platform infrastructure exports for SAP's Multi-App Shell."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sap.platform.app_module import AppModulePort, CommandAction, ModuleBadge
    from sap.platform.command_palette import CommandPaletteDialog
    from sap.platform.help_dialog import HelpDialog
    from sap.platform.ipc import SingleInstanceBridge, default_ipc_path
    from sap.platform.module_registry import ModuleRegistry
    from sap.platform.shell_window import MainShellWindow
    from sap.platform.win32_assoc import (
        InMemoryRegistryBackend,
        RegistryBackendPort,
        Win32HkcuRegistryBackend,
        is_open_with_registered,
        register_open_with_sap,
        unregister_open_with_sap,
    )

_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "AppModulePort": ("sap.platform.app_module", "AppModulePort"),
    "CommandAction": ("sap.platform.app_module", "CommandAction"),
    "ModuleBadge": ("sap.platform.app_module", "ModuleBadge"),
    "CommandPaletteDialog": ("sap.platform.command_palette", "CommandPaletteDialog"),
    "HelpDialog": ("sap.platform.help_dialog", "HelpDialog"),
    "SingleInstanceBridge": ("sap.platform.ipc", "SingleInstanceBridge"),
    "default_ipc_path": ("sap.platform.ipc", "default_ipc_path"),
    "ModuleRegistry": ("sap.platform.module_registry", "ModuleRegistry"),
    "MainShellWindow": ("sap.platform.shell_window", "MainShellWindow"),
    "InMemoryRegistryBackend": ("sap.platform.win32_assoc", "InMemoryRegistryBackend"),
    "RegistryBackendPort": ("sap.platform.win32_assoc", "RegistryBackendPort"),
    "Win32HkcuRegistryBackend": ("sap.platform.win32_assoc", "Win32HkcuRegistryBackend"),
    "is_open_with_registered": ("sap.platform.win32_assoc", "is_open_with_registered"),
    "register_open_with_sap": ("sap.platform.win32_assoc", "register_open_with_sap"),
    "unregister_open_with_sap": ("sap.platform.win32_assoc", "unregister_open_with_sap"),
}


def __getattr__(name: str) -> object:
    """Lazily resolve platform exports so headless CLI/IPC paths skip importing PySide6."""
    target = _EXPORT_MAP.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod_name, attr_name = target
    value = getattr(importlib.import_module(mod_name), attr_name)
    globals()[name] = value
    return value


__all__ = [
    "AppModulePort",
    "CommandAction",
    "CommandPaletteDialog",
    "HelpDialog",
    "InMemoryRegistryBackend",
    "MainShellWindow",
    "ModuleBadge",
    "ModuleRegistry",
    "RegistryBackendPort",
    "SingleInstanceBridge",
    "Win32HkcuRegistryBackend",
    "default_ipc_path",
    "is_open_with_registered",
    "register_open_with_sap",
    "unregister_open_with_sap",
]
