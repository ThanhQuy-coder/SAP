"""Registry tracking all application modules plugged into the SAP Shell."""

from __future__ import annotations

from sap.platform.app_module import AppModulePort


class ModuleRegistry:
    """Maintains deterministic registration order and lookup of app modules."""

    def __init__(self) -> None:
        self._modules: dict[str, AppModulePort] = {}

    def register(self, module: AppModulePort) -> None:
        """Register a module by its unique ``module_id``."""
        mod_id = module.module_id.strip()
        if not mod_id:
            raise ValueError("module_id must not be empty")
        if mod_id in self._modules:
            raise ValueError(f"Duplicate module_id registered: {mod_id}")
        self._modules[mod_id] = module

    def get(self, module_id: str) -> AppModulePort | None:
        """Return registered module by ID, or None if absent."""
        return self._modules.get(module_id)

    def list_modules(self) -> list[AppModulePort]:
        """Return all registered modules in insertion order."""
        return list(self._modules.values())

    def module_ids(self) -> list[str]:
        """Return registered module IDs in insertion order."""
        return list(self._modules.keys())
