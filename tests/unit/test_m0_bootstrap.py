"""Milestone M0 tests: bootstrap, resource_path, safe logging, and layer isolation."""

from __future__ import annotations

import ast
import logging
import sys
from pathlib import Path

import pytest

from sap.core.exceptions import (
    ClipboardError,
    CryptoError,
    InvalidCredentialsError,
    SapError,
    StorageError,
    UnsupportedCipherError,
    VaultAlreadyExistsError,
    VaultCorruptedError,
    WeakPasswordPolicyError,
)
from sap.infrastructure.resources import resource_path
from sap.infrastructure.security.logging_config import (
    SecretRedactionFilter,
    configure_logging,
    redact_text,
)
from sap.main import main

FORBIDDEN_CORE_IMPORTS: frozenset[str] = frozenset(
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


def test_exception_hierarchy() -> None:
    """All domain and infrastructure errors inherit from SapError."""
    subclasses = (
        CryptoError,
        InvalidCredentialsError,
        VaultCorruptedError,
        UnsupportedCipherError,
        VaultAlreadyExistsError,
        WeakPasswordPolicyError,
        StorageError,
        ClipboardError,
    )
    for exc_cls in subclasses:
        assert issubclass(exc_cls, SapError)


def test_resource_path_dev_mode() -> None:
    """resource_path resolves existing i18n and theme files in development mode."""
    vi_path = resource_path("presentation/i18n/locales/vi.json")
    en_path = resource_path("presentation/i18n/locales/en.json")
    dark_qss = resource_path("presentation/themes/dark.qss")
    light_qss = resource_path("presentation/themes/light.qss")

    assert vi_path.is_file()
    assert en_path.is_file()
    assert dark_qss.is_file()
    assert light_qss.is_file()


def test_resource_path_frozen_mode(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """resource_path resolves paths relative to sys._MEIPASS/sap when frozen."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

    resolved = resource_path("presentation/themes/dark.qss")
    assert resolved == tmp_path / "sap" / "presentation/themes/dark.qss"


def test_secret_redaction_in_logs(tmp_path: Path) -> None:
    """Sensitive values must never reach log files in plaintext."""
    assert redact_text("password=SuperSecret123!") == "password=[REDACTED]"
    assert redact_text('{"recovery_key": "ABCD-EFGH"}') == '{"recovery_key": [REDACTED]}'

    logger = configure_logging(log_dir=tmp_path, level=logging.INFO)
    try:
        logger.info("Attempted unlock with master_password=MySecretValue99")
        logger.info("User context", extra={"dek": "deadbeef", "vault_id": "v-123"})
        for handler in logger.handlers:
            handler.flush()
    finally:
        for handler in list(logger.handlers):
            handler.close()
            logger.removeHandler(handler)

    content = (tmp_path / "sap.log").read_text(encoding="utf-8")
    assert "MySecretValue99" not in content
    assert "[REDACTED]" in content


def test_secret_redaction_filter_args() -> None:
    """SecretRedactionFilter redacts dict and tuple arguments safely."""
    flt = SecretRedactionFilter()
    record = logging.LogRecord(
        name="sap",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Unlock failed for %(slot)s secret=%(password)s",
        args={"slot": "pw", "password": "PlainTextPassword!"},
        exc_info=None,
    )
    assert flt.filter(record) is True
    assert isinstance(record.args, dict)
    assert record.args["password"] == "[REDACTED]"
    assert record.args["slot"] == "pw"


def test_core_layer_has_no_forbidden_imports() -> None:
    """src/sap/apps/vault/core must stay pure Python and decoupled from UI/DB/OS/outer layers."""
    core_dir = Path(__file__).resolve().parents[2] / "src" / "sap" / "apps" / "vault" / "core"
    py_files = list(core_dir.rglob("*.py"))
    assert py_files, "Expected Python modules in src/sap/apps/vault/core"

    for file_path in py_files:
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top_pkg = alias.name.split(".")[0]
                    assert top_pkg not in FORBIDDEN_CORE_IMPORTS, (
                        f"Forbidden import {alias.name} in {file_path}"
                    )
                    assert not alias.name.startswith(
                        (
                            "sap.presentation",
                            "sap.infrastructure",
                            "sap.application",
                            "sap.platform",
                            "sap.apps.vault.presentation",
                            "sap.apps.vault.infrastructure",
                            "sap.apps.vault.application",
                        )
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                top_pkg = node.module.split(".")[0]
                assert top_pkg not in FORBIDDEN_CORE_IMPORTS, (
                    f"Forbidden import {node.module} in {file_path}"
                )
                assert not node.module.startswith(
                    (
                        "sap.presentation",
                        "sap.infrastructure",
                        "sap.application",
                        "sap.platform",
                        "sap.apps.vault.presentation",
                        "sap.apps.vault.infrastructure",
                        "sap.apps.vault.application",
                    )
                )


def test_application_layer_has_no_ui_or_sqlite_imports() -> None:
    """src/sap/apps/vault/application must never import QtWidgets or sqlite3 directly."""
    app_dir = Path(__file__).resolve().parents[2] / "src" / "sap" / "apps" / "vault" / "application"
    py_files = list(app_dir.rglob("*.py"))
    assert py_files

    for file_path in py_files:
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(("PySide6", "sqlite3"))
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(("PySide6", "sqlite3"))


def test_main_bootstrap(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """main(['--check']) initializes logging and returns 0 cleanly."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    exit_code = main(["--check"])
    assert exit_code == 0
    assert (tmp_path / "SAP" / "logs" / "sap.log").is_file()
