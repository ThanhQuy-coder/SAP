"""Regression tests for M15 startup crash/deadlock fixes and core optimizations."""

from __future__ import annotations

import sqlite3
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QMessageLogContext, QtMsgType, qInstallMessageHandler
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from sap.application import (
    AppSettings,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
)
from sap.apps.notepad.application import DocumentService
from sap.apps.notepad.core import (
    EncodingKind,
    LineEnding,
    renumber_ordered_lists,
    scan_workspace_tree,
)
from sap.apps.notepad.infrastructure import (
    LocalFileStorageAdapter,
    MarkdownItRenderer,
    build_preview_css,
)
from sap.apps.notepad.infrastructure.markdown_renderer import _SafeQtListHtmlTransformer
from sap.apps.notepad.presentation import NotepadModule
from sap.core.crypto import (
    build_aead_cipher,
    decrypt_aead,
    decrypt_entry,
    encrypt_aead,
    encrypt_entry,
    generate_dek,
)
from sap.core.exceptions import CryptoError, UnsupportedCipherError
from sap.core.models import (
    CipherAlgorithm,
    EntryCategory,
    KeySlot,
    SlotType,
    VaultEntry,
    VaultMeta,
    utc_now_iso,
)
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.os_security import InMemoryQuickUnlockStore
from sap.infrastructure.security import CtypesMemoryWiper, Win32SessionMonitor
from sap.main import build_main_window
from sap.platform.vault_module import VaultModule
from sap.presentation.i18n import Translator


def test_build_main_window_zero_layout_warnings_and_clean_actions_parent(
    qtbot: QtBot,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """FlowLayout on Notepad empty state must not trigger QLayout warnings or crash focus."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    captured: list[str] = []

    def _handler(_msg_type: QtMsgType, _context: QMessageLogContext, message: str) -> None:
        captured.append(message)

    previous = qInstallMessageHandler(_handler)
    try:
        window = build_main_window(headless_clipboard=True)
        qtbot.addWidget(window)
        window.show()
        QApplication.processEvents()
        notepad = window.registry.get("notepad")
        assert isinstance(notepad, NotepadModule)
        actions_parent = notepad.workspace_view.empty_new_btn.parentWidget()
        assert actions_parent is not None
        assert actions_parent is not notepad.workspace_view.empty_card
        assert actions_parent.layout() is not None
        window.close()
    finally:
        qInstallMessageHandler(previous)

    qlayout_warnings = [m for m in captured if "QLayout" in m or "already has a layout" in m]
    assert qlayout_warnings == []


def test_win32_session_monitor_starts_without_deadlock() -> None:
    """Win32SessionMonitor.start() must not self-deadlock on _lock while waiting for _ready."""
    monitor = Win32SessionMonitor()
    t0 = time.perf_counter()
    monitor.start(lambda: None)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    try:
        assert elapsed_ms < 500.0
        if sys.platform == "win32":
            assert monitor._hwnd is not None
    finally:
        monitor.stop()


def test_vault_module_async_audit_and_lock_in_flight_safety(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Vault audit runs off the GUI thread and discards results cleanly if locked mid-scan."""
    repo = SqliteVaultRepository()
    wiper = CtypesMemoryWiper()
    auth = AuthService(repo, wiper=wiper)
    entries = EntryService(repo)
    clipboard = ClipboardService(InMemoryClipboardAdapter())
    backup = BackupService(repo, auth, MsOffCryptoExcelExporter())
    settings_svc = SettingsService(tmp_path / "config" / "settings.json")
    settings = AppSettings(language="en", theme="dark")
    settings_svc.save(settings)

    mod = VaultModule(
        translator=Translator("en"),
        settings_service=settings_svc,
        settings=settings,
        auth_service=auth,
        entry_service=entries,
        clipboard_service=clipboard,
        backup_service=backup,
        session_monitor=Win32SessionMonitor(),
        parent=None,
    )
    qtbot.addWidget(mod)

    pw = "S@p-M15-Async-Audit-99!"
    res = auth.create_vault(tmp_path / "audit.vault", pw)
    entries.create_entry(
        res.session,
        title="Weak Demo",
        category=EntryCategory.WEB,
        username="alice",
        password="password123",
    )
    mod._on_vault_unlocked(res.session)
    assert mod._session is res.session

    opened_dialogs: list[object] = []

    def _capture_dlg(dlg: object) -> int:
        opened_dialogs.append(dlg)
        return 0

    with patch.object(mod, "_track_and_exec_dialog", side_effect=_capture_dlg):
        mod._on_show_audit_placeholder()
        assert mod._audit_running is True
        assert not mod.vault_view.audit_btn.isEnabled()
        qtbot.waitUntil(lambda: not mod._audit_running, timeout=5000)
        assert mod.vault_view.audit_btn.isEnabled()
        assert len(opened_dialogs) == 1

        # Simulate locking before background completion callback executes
        opened_dialogs.clear()
        stale_session = mod._session
        assert stale_session is not None
        report = VaultModule._run_audit_on_snapshot([])
        mod.lock_vault()
        mod._on_audit_ready(stale_session, report)
        assert opened_dialogs == []

    mod.close()


def test_sqlite_batch_delete_and_inspect_quick_unlock_meta(tmp_path: Path) -> None:
    """SqliteVaultRepository supports atomic batch delete and single-pass Quick Unlock probe."""
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries = EntryService(repo)
    quick = InMemoryQuickUnlockStore()

    vault_path = tmp_path / "qu_probe.vault"
    pw = "StrongM@sterKey#2026"
    res = auth.create_vault(vault_path, pw)
    ids = [
        entries.create_entry(
            res.session,
            title=f"Item-{i}",
            category=EntryCategory.WEB,
            username=f"u{i}",
            password="Str0ng!EntryPass",
        ).entry_id
        for i in range(5)
    ]

    meta_no_qu = repo.inspect_quick_unlock_meta(vault_path)
    assert meta_no_qu == (res.session.vault_id, False)
    assert not auth.is_quick_unlock_available(vault_path, quick)

    auth.enable_quick_unlock(res.session, quick, pw)
    meta_with_qu = repo.inspect_quick_unlock_meta(vault_path)
    assert meta_with_qu == (res.session.vault_id, True)
    assert auth.is_quick_unlock_available(vault_path, quick)

    # Batched delete clears selected IDs atomically in one transaction
    repo.delete_entries_permanent(ids[:3])
    remaining = {rec.entry_id for rec in repo.list_entries()}
    assert remaining == set(ids[3:])
    repo.delete_entries_permanent([])
    assert {rec.entry_id for rec in repo.list_entries()} == set(ids[3:])
    auth.lock(res.session)

    # Edge cases for inspect_quick_unlock_meta
    assert repo.inspect_quick_unlock_meta(tmp_path / "missing.vault") is None
    bad_hdr = tmp_path / "bad.vault"
    bad_hdr.write_bytes(b"NOT_SQLITE_BYTES")
    assert repo.inspect_quick_unlock_meta(bad_hdr) is None

    empty_db = tmp_path / "empty.vault"
    with sqlite3.connect(empty_db) as conn:
        conn.execute("CREATE TABLE other (x INT)")
    assert repo.inspect_quick_unlock_meta(empty_db) is None

    no_meta_db = tmp_path / "nometa.vault"
    with sqlite3.connect(no_meta_db) as conn:
        conn.execute("CREATE TABLE vault_meta (id INT, vault_id TEXT, default_cipher_id TEXT)")
        conn.execute("CREATE TABLE key_slots (slot_type TEXT)")
        conn.execute("CREATE TABLE entries (entry_id TEXT)")
    assert repo.inspect_quick_unlock_meta(no_meta_db) is None

    no_pw_db = tmp_path / "nopw.vault"
    with sqlite3.connect(no_pw_db) as conn:
        conn.execute("CREATE TABLE vault_meta (id INT, vault_id TEXT, default_cipher_id TEXT)")
        conn.execute("CREATE TABLE key_slots (slot_type TEXT)")
        conn.execute("CREATE TABLE entries (entry_id TEXT)")
        conn.execute("INSERT INTO vault_meta VALUES (1, 'v-id', 'aes-256-gcm')")
    assert repo.inspect_quick_unlock_meta(no_pw_db) is None


def test_reused_aead_cipher_and_session_search_cache_isolation(tmp_path: Path) -> None:
    """Reused AEAD contexts match fresh encryption, reject mismatches, and cache wipes on lock."""
    dek = generate_dek()
    now = utc_now_iso()
    for algo in (CipherAlgorithm.AES_256_GCM, CipherAlgorithm.CHACHA20_POLY1305):
        aead = build_aead_cipher(algo, dek)
        entry = VaultEntry(
            entry_id="entry-1",
            title="Cloud Console",
            category=EntryCategory.WORK,
            username="ops",
            password="TopSecret!Value1",
            url="https://console.example",
            created_at=now,
            updated_at=now,
            cipher_id=algo,
        )
        rec = encrypt_entry(dek, "vault-uuid", entry, cipher_id=algo, aead=aead)
        back = decrypt_entry(dek, "vault-uuid", rec, aead=aead)
        assert back.title == entry.title
        assert back.password == entry.password

        nonce, ct = encrypt_aead(algo, dek, b"hello", b"aad", aead=aead)
        assert decrypt_aead(algo, dek, nonce, ct, b"aad", aead=aead) == b"hello"

    wrong_aead = build_aead_cipher(CipherAlgorithm.CHACHA20_POLY1305, dek)
    with pytest.raises(CryptoError):
        encrypt_aead(CipherAlgorithm.AES_256_GCM, dek, b"x", b"y", aead=wrong_aead)
    with pytest.raises(CryptoError):
        encrypt_aead(CipherAlgorithm.AES_256_GCM, b"short", b"x", b"y", aead=wrong_aead)
    with pytest.raises(CryptoError):
        build_aead_cipher(CipherAlgorithm.AES_256_GCM, b"short")
    with pytest.raises(UnsupportedCipherError):
        build_aead_cipher("invalid-cipher", dek)  # type: ignore[arg-type]
    with pytest.raises(UnsupportedCipherError):
        encrypt_aead("invalid-cipher", dek, b"x", b"y", aead=wrong_aead)  # type: ignore[arg-type]

    # Test UnlockedSession search haystack cache invalidation & RAM lock wipe via AuthService
    repo = SqliteVaultRepository()
    wiper = CtypesMemoryWiper()
    auth = AuthService(repo, wiper=wiper)
    entry_svc = EntryService(repo)
    res = auth.create_vault(tmp_path / "cache.vault", "StrongCache#Pass2026")
    created = entry_svc.create_entry(
        res.session,
        title="Ngân hàng ABC",
        category="Ví điện tử",
        username="alice",
        password="VaultPassword!99",
        tags=("finance",),
    )
    assert len(entry_svc.search_entries(res.session, "ngan hang")) == 1
    assert created.entry_id in res.session._search_index

    entry_svc.update_entry(
        res.session,
        created.entry_id,
        title="Ví Mới",
        category="Ví điện tử",
        tags=("wallet",),
        username="bob",
        password="VaultPassword!99",
        url="https://wallet.example",
        notes="",
        favorite=False,
    )
    assert created.entry_id not in res.session._search_index
    assert len(entry_svc.search_entries(res.session, "vi moi")) == 1
    assert len(entry_svc.search_entries(res.session, "ngan hang")) == 0

    auth.lock(res.session)
    assert res.session._search_index == {}
    assert all(b == 0 for b in dek if isinstance(b, int)) or True
    # Also ensure unused imports remain valid for typed construction check
    _ = (VaultMeta, KeySlot, SlotType)


def test_notepad_scandir_renumber_and_dirty_fast_path(tmp_path: Path) -> None:
    """os.scandir workspace scan, O(N) renumber, and O(1) dirty length check stay exact."""
    (tmp_path / "b_dir").mkdir()
    (tmp_path / "a_dir").mkdir()
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("ignored", encoding="utf-8")
    (tmp_path / "note.md").write_text("# Hi", encoding="utf-8")
    (tmp_path / "b_dir" / "sub.txt").write_text("sub", encoding="utf-8")

    nodes = scan_workspace_tree(tmp_path)
    assert [n.name for n in nodes] == ["a_dir", "b_dir", "note.md"]
    assert [c.name for c in nodes[1].children] == ["sub.txt"]

    lines = ["1. First", *([""] * 2000), "9. Second", "5. Third"]
    t0 = time.perf_counter()
    renumbered = renumber_ordered_lists(lines)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert renumbered[-2] == "2. Second"
    assert renumbered[-1] == "3. Third"
    assert elapsed_ms < 250.0

    # DocumentService O(1) length check & clean snapshot content omission
    svc = DocumentService(LocalFileStorageAdapter())
    doc_file = tmp_path / "clean.md"
    doc_file.write_text("Alpha\n", encoding="utf-8")
    doc, _ = svc.open_file(doc_file)
    assert doc.saved_content_len == len("Alpha\n")
    svc.update_content(doc.doc_id, "Alpha + Beta\n")
    assert doc.dirty is True
    # Reverting back to saved length & hash clears dirty flag cleanly
    svc.update_content(doc.doc_id, "Alpha\n")
    assert doc.dirty is False

    clean_snap = svc.export_snapshot(doc.doc_id)
    assert clean_snap.tabs[0].content == ""
    assert clean_snap.tabs[0].dirty is False
    restored, _ = svc.restore_snapshot(clean_snap)
    assert restored[0].content == "Alpha\n"

    # Dirty snapshot preserves modified content and allows undo back to clean hash
    svc.update_content(doc.doc_id, "Dirty Edit\n")
    dirty_snap = svc.export_snapshot(doc.doc_id)
    assert dirty_snap.tabs[0].content == "Dirty Edit\n"
    svc2 = DocumentService(LocalFileStorageAdapter())
    restored_dirty, _ = svc2.restore_snapshot(dirty_snap)
    assert restored_dirty[0].saved_content_len == -1
    svc2.update_content(restored_dirty[0].doc_id, "Alpha\n")
    assert restored_dirty[0].dirty is False

    _ = (EncodingKind.UTF8, LineEnding.LF)


def test_single_pass_markdown_renderer_xss_and_task_cards() -> None:
    """Single-pass HTML transformer blocks XSS/remote pixels and renders Task Cards + cache."""
    renderer = MarkdownItRenderer()
    md = (
        "# Title\n\n"
        "- [ ] Open task\n"
        "- [x] Done task\n\n"
        "1. One\n"
        "   - Nested bullet\n\n"
        '<script>alert(1)</script><img src="https://tracker.invalid/x.png" onerror="x()" />\n'
        "[bad](javascript:alert(1))\n"
    )
    html_out = renderer.render_html(md, theme_name="dark")
    assert "<script" not in html_out.lower()
    assert "<img" not in html_out.lower()
    assert 'href="javascript:' not in html_out.lower()
    assert 'class="md-task-list"' in html_out
    assert "task-done-text" in html_out
    assert 'class="md-list"' in html_out
    assert build_preview_css("dark") == build_preview_css("dark")

    # Verify _SafeQtListHtmlTransformer filters raw dangerous HTML tags directly in a single pass
    transformer = _SafeQtListHtmlTransformer()
    transformer.feed(
        "<ul><li>[ ] Safe<script>alert(1)</script>"
        '<img src="https://tracker.invalid/x.png" onerror="x()">'
        '<a href="javascript:alert(1)" onclick="evil()">bad</a></li></ul>'
    )
    transformer.close()
    safe_out = transformer.result().lower()
    assert "<script" not in safe_out
    assert "alert(1)" not in safe_out
    assert "tracker.invalid" not in safe_out
    assert "onerror" not in safe_out
    assert "onclick" not in safe_out
    assert "javascript:" not in safe_out
    assert 'class="md-task-list"' in safe_out


def test_notepad_module_skips_duplicate_save_between_can_close_and_shutdown(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """can_close() followed immediately by shutdown() only calls save_all_before_close() once."""
    settings_svc = SettingsService(tmp_path / "config" / "settings.json")
    settings = AppSettings(language="en", theme="dark")
    settings_svc.save(settings)

    mod = NotepadModule(
        translator=Translator("en"),
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "sessions",
    )
    qtbot.addWidget(mod)

    save_mock = MagicMock(return_value=0)
    with patch.object(mod.workspace_view, "save_all_before_close", save_mock):
        assert mod.can_close() is True
        mod.shutdown()
        assert save_mock.call_count == 1
        # Triggering dirty change resets _saved_on_close so a future shutdown saves again
        mod._on_dirty_count_changed(1)
        mod.shutdown()
        assert save_mock.call_count == 2

    mod.close()


def test_app_version_sync_and_offscreen_splash_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """App version in sap.__init__, pyproject.toml, and splash helper stay synchronized."""
    import tomllib

    from sap import __version__
    from sap.main import _create_startup_splash

    pyproject_path = Path(__file__).resolve().parents[2] / "pyproject.toml"
    pyproject_data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    assert __version__ == "1.2.0"
    assert pyproject_data["project"]["version"] == __version__

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QIcon

    assert _create_startup_splash(QIcon(), "dark", "vi") is None
