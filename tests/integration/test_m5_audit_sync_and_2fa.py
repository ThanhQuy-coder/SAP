"""Integration tests for M5 Keyfile 2FA, AuditService/AuditDialog, and 5-version Cloud Sync."""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from pytestqt.qtbot import QtBot

from sap.application import (
    AuditService,
    AuthService,
    EntryService,
    SyncService,
    SyncStatus,
    compute_file_sha256,
)
from sap.core.crypto import generate_keyfile_bytes
from sap.core.exceptions import InvalidCredentialsError, VaultCorruptedError
from sap.core.models import EntryCategory
from sap.infrastructure.cloud import (
    DRIVE_FILE_SCOPE,
    GoogleDriveSyncAdapter,
    build_pkce_auth_request,
)
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.security import CtypesMemoryWiper
from sap.presentation.i18n import Translator
from sap.presentation.views import AuditDialog


def test_keyfile_2fa_enforces_two_factors_and_recovery_reset(tmp_path: Path) -> None:
    """Enabling Keyfile 2FA rejects password-only unlock and allows disabling or recovery."""
    vault_path = tmp_path / "two_factor.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries = EntryService(repo)

    master_pw = "Granite-Falcon-Compass-2026!"
    created = auth.create_vault(vault_path, master_pw)
    session = created.session
    recovery_key = created.recovery_key
    entries.create_entry(session, title="TestItem", password="EntryPassword!123")

    keyfile = generate_keyfile_bytes()
    auth.enable_keyfile_2fa(session, master_pw, keyfile)
    assert auth.is_keyfile_enabled() is True
    auth.lock(session)

    # Password alone is rejected
    with pytest.raises(InvalidCredentialsError):
        auth.unlock_with_password(vault_path, master_pw)

    # Wrong keyfile is rejected
    with pytest.raises(InvalidCredentialsError):
        auth.unlock_with_password(vault_path, master_pw, keyfile_bytes=generate_keyfile_bytes())

    # Valid password + valid keyfile unlocks cleanly
    session2 = auth.unlock_with_password(vault_path, master_pw, keyfile_bytes=keyfile)
    assert len(entries.search_entries(session2, "")) == 1

    # Disable keyfile restores standalone Master Password unlock
    auth.disable_keyfile_2fa(session2, master_pw, keyfile)
    assert auth.is_keyfile_enabled() is False
    auth.lock(session2)

    session3 = auth.unlock_with_password(vault_path, master_pw)
    # Re-enable, then recover via Recovery Key to verify emergency recovery clears lost keyfile
    auth.enable_keyfile_2fa(session3, master_pw, keyfile)
    auth.lock(session3)

    rec_session = auth.unlock_with_recovery_key(vault_path, recovery_key)
    new_pw = "Beacon-Orchid-Horizon-2026!"
    auth.reset_password_after_recovery(rec_session, new_pw, rotate_dek=False)
    auth.lock(rec_session)

    final_session = auth.unlock_with_password(vault_path, new_pw)
    assert auth.is_keyfile_enabled() is False
    auth.lock(final_session)


def test_audit_service_and_dialog_detect_weak_reused_and_stale(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """AuditService flags weak, reused, and >365-day-old passwords and renders in AuditDialog."""
    vault_path = tmp_path / "audit.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries = EntryService(repo)

    res = auth.create_vault(vault_path, "Strong-Audit-Master-Key-99!")
    session = res.session
    try:
        entries.create_entry(
            session,
            title="WeakAccount",
            category=EntryCategory.WEB,
            username="u1",
            password="password123",
        )
        entries.create_entry(
            session,
            title="ReusedOne",
            category=EntryCategory.WORK,
            username="u2",
            password="SharedStrong#Password99!",
        )
        reused_two = entries.create_entry(
            session,
            title="ReusedTwo",
            category=EntryCategory.WORK,
            username="u3",
            password="SharedStrong#Password99!",
        )
        # Age one entry's password_updated_at > 365 days
        reused_two.password_updated_at = (
            (datetime.now(tz=UTC) - timedelta(days=400))
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
        session.put_entry(reused_two)

        report = AuditService().audit_session(session)
        assert report.total_active == 3
        assert report.weak_count == 1
        assert report.reused_count == 2
        assert report.stale_count == 1
        assert len(report.findings) == 3

        dlg = AuditDialog(Translator("en"), report)
        qtbot.addWidget(dlg)
        assert dlg.table.rowCount() == 3
        assert "3" in dlg.total_lbl.text()
    finally:
        auth.lock(session)


def test_google_drive_adapter_and_5_version_sync_rotation(tmp_path: Path) -> None:
    """GoogleDriveSyncAdapter rotates at 5 encrypted versions and SyncService detects conflicts."""
    pkce = build_pkce_auth_request("client-id-123", "http://127.0.0.1:8765/callback")
    query_params = parse_qs(urlparse(pkce.authorization_url).query)
    assert query_params["scope"] == [DRIVE_FILE_SCOPE]
    assert len(pkce.code_verifier) >= 43

    # Minimal loopback mock Google Drive server storing uploaded encrypted .vault payloads
    store: dict[str, dict[str, object]] = {}
    order: list[str] = []
    counter = {"seq": 0}

    class _MockDriveHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/files":
                items = [store[fid] for fid in reversed(order) if fid in store]
                payload = json.dumps(
                    {
                        "files": [
                            {
                                "id": item["id"],
                                "name": item["name"],
                                "modifiedTime": item["modifiedTime"],
                                "sha256Checksum": item["sha256Checksum"],
                                "size": item["size"],
                            }
                            for item in items
                        ]
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(payload)
                return

            if parsed.path.startswith("/files/"):
                fid = parsed.path.split("/")[-1]
                item = store.get(fid)
                if item is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                raw_bytes = item["bytes"]
                assert isinstance(raw_bytes, bytes)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(raw_bytes)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length)
            # Extract octet-stream part from multipart payload
            marker = b"Content-Type: application/octet-stream\r\n\r\n"
            start = raw_body.index(marker) + len(marker)
            end = raw_body.rindex(b"\r\n--")
            vault_bytes = raw_body[start:end]

            counter["seq"] += 1
            fid = f"file_{counter['seq']}"
            digest = hashlib.sha256(vault_bytes).hexdigest()
            record = {
                "id": fid,
                "name": "sync_test.vault",
                "modifiedTime": f"2026-12-14T00:0{counter['seq']}:00Z",
                "sha256Checksum": digest,
                "size": len(vault_bytes),
                "bytes": vault_bytes,
            }
            store[fid] = record
            order.append(fid)

            resp = json.dumps(
                {
                    "id": fid,
                    "name": "sync_test.vault",
                    "modifiedTime": record["modifiedTime"],
                    "sha256Checksum": digest,
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(resp)

        def do_DELETE(self) -> None:
            fid = urlparse(self.path).path.split("/")[-1]
            store.pop(fid, None)
            self.send_response(204)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), _MockDriveHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        repo = SqliteVaultRepository()
        auth = AuthService(repo, wiper=CtypesMemoryWiper())
        entries = EntryService(repo)
        vault_path = tmp_path / "sync_test.vault"
        res = auth.create_vault(vault_path, "Cloud-Sync-Master-Pass-2026!")

        adapter = GoogleDriveSyncAdapter(
            "test-oauth-token",
            files_endpoint=f"http://127.0.0.1:{port}/files",
            upload_endpoint=f"http://127.0.0.1:{port}/upload",
        )
        sync_svc = SyncService(repo, adapter, max_versions=5)

        assert sync_svc.inspect_status(vault_path).status is SyncStatus.NO_REMOTE_BACKUP

        # Push 7 distinct versions -> only 5 latest versions retained
        for idx in range(7):
            entries.create_entry(res.session, title=f"SyncEntry_{idx}", password=f"Pwd_{idx}!123")
            sync_svc.push_vault(vault_path)

        versions = adapter.list_remote_versions(vault_path.name)
        assert len(versions) == 5
        assert [v.file_id for v in versions] == ["file_7", "file_6", "file_5", "file_4", "file_3"]

        latest_sha = compute_file_sha256(vault_path)
        assert (
            sync_svc.inspect_status(vault_path, last_synced_sha256=latest_sha).status
            is SyncStatus.UP_TO_DATE
        )

        # Simulate conflict: local modified AND last_synced_sha256 differs from remote
        entries.create_entry(res.session, title="LocalDiverged", password="Diverged!99")
        assert (
            sync_svc.inspect_status(vault_path, last_synced_sha256="old_baseline_sha").status
            is SyncStatus.CONFLICT
        )

        # Pull latest valid encrypted .vault
        pulled = sync_svc.pull_vault("file_7", tmp_path / "pulled.vault")
        assert pulled.is_file()
        assert repo.validate_vault_file(pulled) is True

        # Tampered download fails validation
        store["file_7"]["bytes"] = b"corrupt-non-sqlite"
        with pytest.raises(VaultCorruptedError):
            sync_svc.pull_vault("file_7", tmp_path / "corrupt.vault")

        auth.lock(res.session)
    finally:
        server.shutdown()
        server.server_close()
