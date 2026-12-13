"""Platform infrastructure exports for SAP's Multi-App Shell."""

from sap.platform.app_module import AppModulePort, CommandAction, ModuleBadge
from sap.platform.command_palette import CommandPaletteDialog
from sap.platform.module_registry import ModuleRegistry
from sap.platform.shell_window import MainShellWindow
from sap.platform.vault_module import VaultModule

__all__ = [
    "AppModulePort",
    "CommandAction",
    "CommandPaletteDialog",
    "MainShellWindow",
    "ModuleBadge",
    "ModuleRegistry",
    "VaultModule",
]
