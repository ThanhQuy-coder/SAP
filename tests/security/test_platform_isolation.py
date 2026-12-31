"""Security & architecture isolation tests for SAP's Multi-App Platform."""

from __future__ import annotations

import ast
from pathlib import Path

FORBIDDEN_NOTEPAD_CORE_IMPORTS = frozenset(
    {
        "PySide6",
        "sqlite3",
        "ctypes",
        "openpyxl",
        "msoffcrypto",
        "win32clipboard",
        "win32api",
        "win32con",
    }
)

FORBIDDEN_VAULT_BRIDGE_PREFIXES = (
    "sap.apps.vault",
    "sap.application",
    "sap.presentation.views",
    "sap.core.crypto",
    "sap.core.password",
    "sap.core.models",
    "sap.application.auth_service",
    "sap.application.entry_service",
    "sap.application.session_state",
    "sap.application.backup_service",
    "sap.application.clipboard_service",
    "sap.infrastructure.database",
    "sap.infrastructure.os_clipboard",
    "sap.infrastructure.os_security",
    "sap.infrastructure.excel",
    "sap.infrastructure.cloud",
)


def _iter_imports(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def test_notepad_core_and_application_layer_purity() -> None:
    """apps/notepad/core and application obey strict Clean Architecture boundaries."""
    notepad_root = Path(__file__).resolve().parents[2] / "src" / "sap" / "apps" / "notepad"
    core_files = list((notepad_root / "core").rglob("*.py"))
    app_files = list((notepad_root / "application").rglob("*.py"))
    assert core_files and app_files

    for py_file in core_files:
        for mod in _iter_imports(py_file):
            top = mod.split(".")[0]
            assert top not in FORBIDDEN_NOTEPAD_CORE_IMPORTS, f"{mod} in {py_file}"
            assert not mod.startswith(
                (
                    "sap.apps.notepad.application",
                    "sap.apps.notepad.infrastructure",
                    "sap.apps.notepad.presentation",
                )
            ), f"Outward dependency {mod} in {py_file}"

    for py_file in app_files:
        for mod in _iter_imports(py_file):
            assert not mod.startswith(("PySide6", "sqlite3")), f"{mod} in {py_file}"


def test_scheduler_core_and_application_layer_purity() -> None:
    """apps/scheduler/core and application obey strict Clean Architecture boundaries."""
    sched_root = Path(__file__).resolve().parents[2] / "src" / "sap" / "apps" / "scheduler"
    core_files = list((sched_root / "core").rglob("*.py"))
    app_files = list((sched_root / "application").rglob("*.py"))
    assert core_files and app_files

    for py_file in core_files:
        for mod in _iter_imports(py_file):
            top = mod.split(".")[0]
            assert top not in FORBIDDEN_NOTEPAD_CORE_IMPORTS, f"{mod} in {py_file}"
            assert not mod.startswith(
                (
                    "sap.apps.scheduler.application",
                    "sap.apps.scheduler.infrastructure",
                    "sap.apps.scheduler.presentation",
                )
            ), f"Outward dependency {mod} in {py_file}"

    for py_file in app_files:
        for mod in _iter_imports(py_file):
            assert not mod.startswith(("PySide6", "sqlite3")), f"{mod} in {py_file}"


def test_strict_zero_bridge_between_notepad_and_vault() -> None:
    """Apps under apps/ must never import Vault crypto, keys, sessions, DB, or clipboard."""
    src_root = Path(__file__).resolve().parents[2] / "src" / "sap"
    app_roots = [
        src_root / "apps" / "notepad",
        src_root / "apps" / "scratchpad",
        src_root / "apps" / "scheduler",
    ]
    app_files = [py_file for root in app_roots for py_file in root.rglob("*.py")]
    assert app_files

    for py_file in app_files:
        for mod in _iter_imports(py_file):
            assert not mod.startswith(FORBIDDEN_VAULT_BRIDGE_PREFIXES), (
                f"Zero-Bridge violation: {mod} imported in {py_file}"
            )
            assert not mod.startswith("sap.platform.vault_module"), (
                f"Zero-Bridge violation: {mod} imported in {py_file}"
            )

    # Pure core layer in scratchpad must also obey Clean Architecture boundaries
    scratchpad_core = list((src_root / "apps" / "scratchpad" / "core").rglob("*.py"))
    assert scratchpad_core
    for py_file in scratchpad_core:
        for mod in _iter_imports(py_file):
            top = mod.split(".")[0]
            assert top not in FORBIDDEN_NOTEPAD_CORE_IMPORTS, f"{mod} in {py_file}"

    # Pure platform modules (excluding VaultModule adapter) must never import Vault crypto/DB
    platform_root = src_root / "platform"
    for py_file in platform_root.rglob("*.py"):
        if py_file.name == "vault_module.py":
            continue
        for mod in _iter_imports(py_file):
            assert not mod.startswith(FORBIDDEN_VAULT_BRIDGE_PREFIXES), (
                f"Platform purity violation: {mod} imported in {py_file}"
            )

    # Include the new implementation and legacy import paths in reverse-bridge checks.
    vault_dirs = (
        src_root / "apps" / "vault",
        src_root / "core",
        src_root / "application",
        src_root / "infrastructure",
        src_root / "presentation",
    )
    for vault_dir in vault_dirs:
        for py_file in vault_dir.rglob("*.py"):
            for mod in _iter_imports(py_file):
                assert not mod.startswith("sap.apps.") or mod.startswith("sap.apps.vault."), (
                    f"Reverse bridge violation: {mod} imported in {py_file}"
                )
