"""End-to-end security audit tests for SAP Vault hardening verification."""

from __future__ import annotations

import ast
import logging
from pathlib import Path

from sap.application import AuthService, BackupService, ClipboardService, EntryService
from sap.core.models import CipherAlgorithm, EntryCategory
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper, configure_logging

_BANNED_CRYPTO_IMPORTS = frozenset(
    {
        "random",
        "openpyxl",
        "msoffcrypto",
        "onnxruntime",
    }
)
_BANNED_HASHLIB_CALLS = frozenset({"md5", "sha1"})
_BANNED_REMOVED_INTERNAL_PREFIXES = (
    "sap.apps.vault.infrastructure.excel",
    "sap.apps.vault.infrastructure.os_security",
    "sap.apps.vault.core.password.totp",
    "sap.infrastructure.excel",
    "sap.infrastructure.os_security",
    "sap.plugins.face_auth",
    "sap.core.password.totp",
)


def test_source_tree_uses_no_banned_random_weak_hashes_or_removed_modules() -> None:
    """Ensure src/sap avoids random, md5/sha1, explicit nonce=, and removed modules."""
    src_root = Path(__file__).resolve().parents[2] / "src" / "sap"
    for py_file in src_root.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in _BANNED_CRYPTO_IMPORTS, (
                        f"Banned import {alias.name} in {py_file}"
                    )
                    assert not alias.name.startswith(_BANNED_REMOVED_INTERNAL_PREFIXES), (
                        f"Removed module imported {alias.name} in {py_file}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in _BANNED_CRYPTO_IMPORTS, (
                    f"Banned import {node.module} in {py_file}"
                )
                assert not node.module.startswith(_BANNED_REMOVED_INTERNAL_PREFIXES), (
                    f"Removed module imported {node.module} in {py_file}"
                )
            elif isinstance(node, ast.Attribute) and node.attr in _BANNED_HASHLIB_CALLS:
                raise AssertionError(f"Banned weak hash attribute {node.attr} in {py_file}")
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "encrypt_aead"
            ):
                for kw in node.keywords:
                    assert kw.arg != "nonce", (
                        f"Production code must not pass explicit nonce= in {py_file}"
                    )


def test_end_to_end_zero_plaintext_leak_across_vault_logs_and_ram(
    tmp_path: Path,
) -> None:
    """Verify full workflow leaves zero plaintext in .vault, backup .vault, logs, and DEK RAM."""
    log_dir = tmp_path / "logs"
    logger = configure_logging(log_dir=log_dir, level=logging.DEBUG)

    vault_path = tmp_path / "audit_e2e.vault"
    backup_path = tmp_path / "audit_backup.vault"

    repo = SqliteVaultRepository()
    wiper = CtypesMemoryWiper()
    auth = AuthService(repo, wiper=wiper)
    entries_svc = EntryService(repo)
    clipboard_svc = ClipboardService(InMemoryClipboardAdapter())
    backup_svc = BackupService(repo)

    master_pw = "Audit-Granite-Horizon-2026!"
    created = auth.create_vault(vault_path, master_pw, cipher_id=CipherAlgorithm.AES_256_GCM)
    session = created.session
    dek_ref = session.require_dek()
    recovery_key = created.recovery_key

    markers: list[str] = [master_pw, recovery_key]
    for idx in range(20):
        title = f"AuditTitle_{idx:02d}"
        user = f"audit_user_{idx:02d}@sap.local"
        secret = f"AuditSecretValue_{idx:02d}_XYZ!"
        url = f"https://audit-{idx:02d}.example"
        notes = f"AuditConfidentialNote_{idx:02d}"
        markers.extend([title, user, secret, url, notes])
        entry = entries_svc.create_entry(
            session,
            title=title,
            category=EntryCategory.WORK,
            tags=[f"audit_{idx:02d}"],
            username=user,
            password=secret,
            url=url,
            notes=notes,
        )
        if idx == 0:
            clipboard_svc.copy_secret(secret)

    logger.info(
        "Audit step completed with password=%s recovery_key=%s",
        master_pw,
        recovery_key,
    )

    backup_svc.export_encrypted_vault(backup_path)

    # Empty trash after deleting all entries
    for entry in session.list_entries():
        entries_svc.soft_delete_entry(session, entry.entry_id)
    assert entries_svc.empty_trash(session) == 20

    assert clipboard_svc.clear_if_matches() is True
    auth.lock(session)

    for handler in list(logger.handlers):
        handler.flush()
        handler.close()
        logger.removeHandler(handler)

    # Verify DEK zeroed in RAM
    assert dek_ref == bytearray(len(dek_ref))

    # Scan .vault, backup .vault, and logs for any leaked plaintext marker
    vault_bytes = vault_path.read_bytes()
    backup_bytes = backup_path.read_bytes()
    log_text = (log_dir / "sap.log").read_text(encoding="utf-8")

    for marker in markers:
        marker_b = marker.encode("utf-8")
        assert marker_b not in vault_bytes
        assert marker_b not in backup_bytes
        assert marker not in log_text
