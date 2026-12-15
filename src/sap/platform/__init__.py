"""Platform infrastructure exports for SAP's Multi-App Shell."""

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
