"""Integration tests for M9 Smart Markdown, Split Preview, CLI/IPC, and Offline Safety."""

from __future__ import annotations

import json
import socket
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from sap.application import (
    AppSettings,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    NotepadSettings,
    SettingsService,
)
from sap.apps.notepad.core import ViewMode
from sap.apps.notepad.presentation import NotepadModule
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.security import CtypesMemoryWiper, Win32SessionMonitor
from sap.main import apply_external_open_request, parse_cli_args
from sap.platform import MainShellWindow, SingleInstanceBridge
from sap.platform.vault_module import VaultModule
from sap.presentation.i18n import Translator


def test_markdown_split_preview_toolbar_links_and_async_large_file(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Notepad renders Split Live Preview, blocks remote resources, and opens local .md links."""
    settings_svc = SettingsService(tmp_path / "config" / "settings.json")
    settings = AppSettings(
        language="en",
        theme="dark",
        notepad=NotepadSettings(large_file_preview_limit_bytes=65_536),
    )
    translator = Translator("en")

    linked_md = tmp_path / "linked.md"
    linked_md.write_text("# Linked Target\nFrom anchor click.", encoding="utf-8")
    main_md = tmp_path / "main.md"
    main_md.write_text("# Main Doc\n\nSee [linked](linked.md).", encoding="utf-8")
    plain_txt = tmp_path / "notes.txt"
    plain_txt.write_text("Plain text only", encoding="utf-8")

    mod = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "sessions",
    )
    qtbot.addWidget(mod)
    # The compact layout intentionally switches split panes to edit mode.
    mod.resize(1200, 720)
    mod.show()
    QApplication.processEvents()

    try:
        view = mod.workspace_view
        view.open_files([main_md, plain_txt])
        assert view.tabs.count() == 2

        # .txt hides Markdown toolbar and defaults to EDIT mode
        assert view.md_toolbar_host.isVisible() is False
        txt_pane = view.current_pane()
        assert txt_pane is not None
        assert txt_pane.view_mode is ViewMode.EDIT

        # Switch to main.md: SPLIT mode active & preview rendered
        view.tabs.setCurrentIndex(0)
        QApplication.processEvents()
        assert view.md_toolbar_host.isVisible() is True
        md_pane = view.current_pane()
        assert md_pane is not None
        assert md_pane.view_mode is ViewMode.SPLIT
        assert "Main Doc" in md_pane.preview.toPlainText()

        original = md_pane.editor.toPlainText()
        view.paper_action.trigger()
        assert md_pane.paper_mode and "Georgia" in md_pane.preview.toHtml()
        view.tabs.setCurrentIndex(1)
        assert not view.paper_action.isVisible() and not txt_pane.paper_mode
        view.tabs.setCurrentIndex(0)
        assert view.paper_action.isChecked()
        view.paper_action.trigger()
        assert not md_pane.paper_mode and md_pane.editor.toPlainText() == original

        # Cycle mode Split -> Preview -> Edit
        assert view.cycle_active_view_mode() is ViewMode.PREVIEW
        assert md_pane.editor.isVisible() is False
        assert md_pane.preview.isVisible() is True
        assert view.cycle_active_view_mode() is ViewMode.EDIT
        assert md_pane.editor.isVisible() is True
        assert md_pane.preview.isVisible() is False
        assert view.cycle_active_view_mode() is ViewMode.SPLIT

        # Offline safety: remote HTTP/HTTPS resources are strictly blocked
        assert md_pane.preview.loadResource(0, QUrl("https://evil.example/tracker.png")) is None
        assert md_pane.preview.loadResource(0, QUrl("http://127.0.0.1:9/leak")) is None

        # Clicking relative .md anchor opens linked.md in a new tab
        md_pane.preview._on_anchor_clicked(QUrl("linked.md"))
        QApplication.processEvents()
        assert view.tabs.count() == 3
        cur = view.current_document()
        assert cur is not None
        assert cur.file_path == linked_md.resolve()

        # Background QThreadPool rendering works for files exceeding large_file_preview_limit_bytes
        big_text = "# Big Heading\n\n" + ("word " * 15_000)
        assert len(big_text.encode("utf-8")) > 65_536
        big_pane = view.current_pane()
        assert big_pane is not None
        big_pane.editor.setPlainText(big_text)
        big_pane.refresh_preview_now()
        qtbot.waitUntil(lambda: "Big Heading" in big_pane.preview.toPlainText(), timeout=5000)
    finally:
        mod.close()


def test_single_instance_ipc_and_cli_open_files_without_disturbing_vault(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """SingleInstanceBridge validates HMAC token and opens CLI files in Notepad cleanly."""
    is_check, is_smoke, app_id, files = parse_cli_args(
        ["--app", "notepad", str(tmp_path / "cli_note.md")]
    )
    assert is_check is False
    assert is_smoke is False
    assert app_id == "notepad"
    assert len(files) == 1

    note_path = tmp_path / "cli_note.md"
    note_path.write_text("# CLI Note\nOpened via IPC", encoding="utf-8")

    ipc_file = tmp_path / "run" / "ipc.json"
    server = SingleInstanceBridge(ipc_path=ipc_file)
    received: list[tuple[str | None, list[Path]]] = []
    port = server.start_server(lambda req_app, req_files: received.append((req_app, req_files)))

    try:
        # Wrong HMAC token is rejected cleanly
        with socket.create_connection(("127.0.0.1", port), timeout=1.0) as sock:
            sock.sendall(
                json.dumps({"token": "wrong-token", "app": "vault", "files": []}).encode("utf-8")
                + b"\n"
            )
            assert sock.recv(16) == b""
        assert received == []

        # Valid client forwards CLI file path
        client = SingleInstanceBridge(ipc_path=ipc_file)
        assert client.try_send_to_existing(app_id="notepad", file_paths=[note_path]) is True
        qtbot.waitUntil(lambda: len(received) == 1, timeout=3000)
        assert received[0][0] == "notepad"
        assert received[0][1] == [note_path.resolve()]
    finally:
        server.stop()

    # Verify apply_external_open_request opens file in Notepad without disturbing Vault
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    vault_path = tmp_path / "ipc_vault.vault"
    created = auth.create_vault(vault_path, "Cascade-Harbor-Bridge-2026!")
    auth.lock(created.session)

    settings_svc = SettingsService(tmp_path / "config" / "settings.json")
    settings = AppSettings(language="en", theme="dark")
    translator = Translator("en")

    shell = MainShellWindow(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
    )
    qtbot.addWidget(shell)
    notepad_mod = NotepadModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        session_dir=tmp_path / "np_sessions",
        parent=shell,
    )
    vault_mod = VaultModule(
        translator=translator,
        settings_service=settings_svc,
        settings=settings,
        auth_service=auth,
        entry_service=EntryService(repo),
        clipboard_service=ClipboardService(InMemoryClipboardAdapter()),
        backup_service=BackupService(repo),
        session_monitor=Win32SessionMonitor(),
        parent=shell,
    )
    shell.register_module(notepad_mod)
    shell.register_module(vault_mod)
    shell.activate_module("vault")
    shell.show()

    try:
        apply_external_open_request(shell, None, [note_path])
        assert shell.active_module_id == "notepad"
        cur_doc = notepad_mod.workspace_view.current_document()
        assert cur_doc is not None
        assert cur_doc.file_path == note_path.resolve()
        assert "Opened via IPC" in cur_doc.content
    finally:
        shell.close()
