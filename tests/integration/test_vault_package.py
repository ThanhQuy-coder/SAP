"""Compatibility and cold-start regression tests for the Vault package move."""

import importlib
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "src" / "sap"


def test_legacy_vault_imports_share_implementation() -> None:
    """A second module instance would split class identity and migration state."""
    for layer in ("core", "application", "infrastructure", "presentation/views"):
        for path in (ROOT / "apps/vault" / layer).rglob("*.py"):
            relative = path.relative_to(ROOT / "apps/vault").with_suffix("")
            is_package = path.name == "__init__.py"
            name = ".".join((relative.parent if is_package else relative).parts)
            if name == "application.keyfile_service":
                continue  # New in phase 5.
            legacy = importlib.import_module(f"sap.{name}")
            current = importlib.import_module(f"sap.apps.vault.{name}")
            if is_package:
                for symbol in getattr(current, "__all__", ()):
                    assert getattr(legacy, symbol) is getattr(current, symbol)
            else:
                assert legacy is current, name

    for old, new in (
        ("application.settings_service", "platform.settings_service"),
        ("infrastructure.security.logging_config", "platform.logging_config"),
        ("platform.vault_module", "apps.vault.presentation.vault_module"),
    ):
        assert importlib.import_module(f"sap.{old}") is importlib.import_module(f"sap.{new}")


@pytest.mark.parametrize(
    "first",
    [
        "sap.platform.vault_module",
        "sap.apps.vault.presentation.views.main_window",
        "sap.apps.vault.presentation.vault_module",
    ],
)
def test_vault_import_order_in_fresh_interpreter(first: str) -> None:
    # A warm pytest interpreter could mask cycles through partially initialized packages.
    code = """
import importlib
import sys
sys.path.insert(0, sys.argv[1])
from sap.platform.settings_service import AppSettings
assert "PySide6" not in sys.modules
assert not any(name.startswith("sap.apps.vault") for name in sys.modules)
importlib.import_module(sys.argv[2])
from sap.platform.vault_module import VaultModule
from sap.apps.vault.presentation.vault_module import VaultModule as Current
from sap.application import AppSettings as Previous
assert Current is VaultModule and Previous is AppSettings
"""
    # The interpreter, script and module names are fixed by this test.
    subprocess.run(  # noqa: S603
        [sys.executable, "-c", code, str(ROOT.parent), first], check=True, timeout=30
    )
