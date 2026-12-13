"""Platform infrastructure exports for SAP's Multi-App Shell."""

from sap.platform.app_module import AppModulePort, CommandAction, ModuleBadge
from sap.platform.command_palette import CommandPaletteDialog
from sap.platform.ipc import SingleInstanceBridge, default_ipc_path
from sap.platform.module_registry import ModuleRegistry
from sap.platform.shell_window import MainShellWindow

__all__ = [
    "AppModulePort",
    "CommandAction",
    "CommandPaletteDialog",
    "MainShellWindow",
    "ModuleBadge",
    "ModuleRegistry",
    "SingleInstanceBridge",
    "default_ipc_path",
]
