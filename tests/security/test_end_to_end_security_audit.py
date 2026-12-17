"""End-to-end security audit tests for M4 hardening verification."""

from __future__ import annotations

import ast
import logging
import tempfile
from pathlib import Path

from sap.application import AuthService, BackupService, ClipboardService, EntryService
from sap.core.models import CipherAlgorithm, EntryCategory
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper, configure_logging

_BANNED_CRYPTO_IMPORTS = frozenset({"random"})
_BANNED_HASHLIB_CALLS = frozenset({"md5", "sha1"})


def test_source_tree_uses_no_banned_random_or_weak_hashes() -> None:
    """Ensure src/sap never imports random or calls hashlib.md5 / hashlib.sha1."""
    src_root = Path(__file__).resolve().parents[2] / "src" / "sap"
    for py_file in src_root.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in _BANNED_CRYPTO_IMPORTS, (
                        f"Banned import {alias.name} in {py_file}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in _BANNED_CRYPTO_IMPORTS, (
                    f"Banned import {node.module} in {py_file}"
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


def test_end_to_end_zero_plaintext_leak_across_vault_logs_temp_and_ram(
    tmp_path: Path,
) -> None:
    """Verify full workflow leaves zero plaintext in .vault, logs, %TEMP%, and DEK RAM."""
    log_dir = tmp_path / "logs"
    logger = configure_logging(log_dir=log_dir, level=logging.DEBUG)

    vault_path = tmp_path / "audit_e2e.vault"
    backup_path = tmp_path / "audit_backup.vault"
    xlsx_path = tmp_path / "audit_export.xlsx"

    repo = SqliteVaultRepository()
    wiper = CtypesMemoryWiper()
    auth = AuthService(repo, wiper=wiper)
    entries_svc = EntryService(repo)
    clipboard_svc = ClipboardService(InMemoryClipboardAdapter())
    backup_svc = BackupService(repo, auth, MsOffCryptoExcelExporter())

    master_pw = "Audit-Granite-Horizon-2026!"
    export_pw = "Export-Sapphire-Shield-99!"
    created = auth.create_vault(vault_path, master_pw, cipher_id=CipherAlgorithm.AES_256_GCM)
    session = created.session
    dek_ref = session.require_dek()
    recovery_key = created.recovery_key

    markers: list[str] = [master_pw, export_pw, recovery_key]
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

    temp_dir = Path(tempfile.gettempdir())
    before_xlsx = set(temp_dir.glob("*.xlsx"))

    backup_svc.export_encrypted_vault(backup_path)
    backup_svc.export_protected_excel(session, master_pw, export_pw, xlsx_path)

    after_xlsx = set(temp_dir.glob("*.xlsx"))
    assert after_xlsx == before_xlsx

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

    # Scan .vault, backup .vault, .xlsx, and logs for any leaked plaintext marker
    vault_bytes = vault_path.read_bytes()
    backup_bytes = backup_path.read_bytes()
    xlsx_bytes = xlsx_path.read_bytes()
    log_text = (log_dir / "sap.log").read_text(encoding="utf-8")

    for marker in markers:
        marker_b = marker.encode("utf-8")
        assert marker_b not in vault_bytes
        assert marker_b not in xlsx_bytes
        assert marker not in log_text

    # Note: backup_bytes was created before trash emptying; it must also contain zero plaintext!
    for marker in markers:
        assert marker.encode("utf-8") not in backup_bytes
