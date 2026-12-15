"""Composition Root, CLI entrypoint, and Single-Instance IPC bootstrap for SAP."""

from __future__ import annotations

import argparse
import ctypes
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from sap import __version__
from sap.application import (
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
)
from sap.apps.notepad.core import EncodingKind, LineEnding
from sap.apps.notepad.infrastructure import LocalFileStorageAdapter, MarkdownItRenderer
from sap.apps.notepad.presentation import NotepadModule
from sap.apps.scratchpad.presentation import ScratchpadModule
from sap.core.interfaces import ClipboardPort
from sap.core.models import EntryCategory
from sap.core.password import generate_password, parse_wordlist
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.os_clipboard import (
    InMemoryClipboardAdapter,
    PosixClipboardAdapter,
    Win32ClipboardAdapter,
)
from sap.infrastructure.resources import resource_path
from sap.infrastructure.security import (
    CtypesMemoryWiper,
    Win32DpapiQuickUnlockStore,
    Win32SessionMonitor,
    configure_logging,
)
from sap.platform import MainShellWindow, SingleInstanceBridge
from sap.platform.vault_module import VaultModule
from sap.presentation.i18n import Translator


class _IpcDispatcher(QObject):
    """Bridges background SingleInstanceBridge notifications onto the Qt GUI thread."""

    request_received = Signal(object, object)


def parse_cli_args(args: Sequence[str]) -> tuple[bool, bool, str | None, list[Path]]:
    """Parse SAP CLI arguments while tolerating unknown Qt flags."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--app", dest="app_id", default=None)
    parser.add_argument("files", nargs="*")
    parsed, _unknown = parser.parse_known_args(list(args))

    file_paths = [Path(raw) for raw in parsed.files if str(raw).strip()]
    app_id = str(parsed.app_id).strip().lower() if parsed.app_id else None
    return bool(parsed.check), bool(parsed.smoke), app_id, file_paths


def apply_external_open_request(
    shell: MainShellWindow,
    app_id: str | None,
    file_paths: Sequence[Path],
) -> None:
    """Open forwarded files in Notepad or switch module cleanly without disturbing Vault."""
    if file_paths:
        shell.activate_module("notepad")
        notepad = shell.registry.get("notepad")
        if isinstance(notepad, NotepadModule):
            existing = [Path(p) for p in file_paths if Path(p).is_file()]
            if existing:
                notepad.open_files(existing)
    elif app_id:
        shell.activate_module(app_id)

    if shell.isMinimized():
        shell.showNormal()
    shell.show()
    shell.raise_()
    shell.activateWindow()


def build_main_window(*, headless_clipboard: bool = False) -> MainShellWindow:
    """Wire all Clean Architecture dependencies and construct MainShellWindow."""
    repository = SqliteVaultRepository()
    wiper = CtypesMemoryWiper()
    clipboard: ClipboardPort
    if headless_clipboard:
        clipboard = InMemoryClipboardAdapter()
    elif sys.platform == "win32":
        clipboard = Win32ClipboardAdapter()
    else:
        clipboard = PosixClipboardAdapter()
    session_monitor = Win32SessionMonitor()
    quick_unlock = Win32DpapiQuickUnlockStore()
    excel_exporter = MsOffCryptoExcelExporter()

    auth_service = AuthService(repository, wiper=wiper)
    entry_service = EntryService(repository)
    clipboard_service = ClipboardService(clipboard)
    backup_service = BackupService(repository, auth_service, excel_exporter)
    settings_service = SettingsService()
    settings = settings_service.load()
    translator = Translator(settings.language)

    shell = MainShellWindow(
        translator=translator,
        settings_service=settings_service,
        settings=settings,
    )
    notepad_module = NotepadModule(
        translator=translator,
        settings_service=settings_service,
        settings=settings,
        parent=shell,
    )
    vault_module = VaultModule(
        translator=translator,
        settings_service=settings_service,
        settings=settings,
        auth_service=auth_service,
        entry_service=entry_service,
        clipboard_service=clipboard_service,
        backup_service=backup_service,
        session_monitor=session_monitor,
        quick_unlock=quick_unlock,
        parent=shell,
    )
    scratchpad_module = ScratchpadModule(
        translator=translator,
        settings=settings,
        parent=shell,
    )
    shell.register_module(notepad_module)
    shell.register_module(vault_module)
    shell.register_module(scratchpad_module)
    shell.activate_initial_module()
    return shell


def _run_frozen_smoke_suite() -> int:
    """Verify bundled resources, crypto, SQLite, Excel, Markdown, and GUI initialization."""
    for rel in (
        "presentation/i18n/locales/vi.json",
        "presentation/i18n/locales/en.json",
        "presentation/themes/dark.qss",
        "presentation/themes/light.qss",
        "assets/icons/sap_shield.svg",
        "assets/icons/app_sap.ico",
        "assets/icons/file_text.svg",
        "assets/icons/command.svg",
        "assets/icons/wrench.svg",
        "assets/wordlists/diceware_en.txt",
    ):
        if not resource_path(rel).is_file():
            raise FileNotFoundError(f"Missing bundled resource: {rel}")

    parse_wordlist(resource_path("assets/wordlists/diceware_en.txt").read_text("utf-8"))
    rendered = MarkdownItRenderer().render_html("# Smoke\n\n- [x] Ready", theme_name="dark")
    if "<h1>Smoke</h1>" not in rendered:
        raise RuntimeError("Frozen smoke Markdown renderer check failed")

    with tempfile.TemporaryDirectory(prefix="sap_smoke_") as tmp:
        root = Path(tmp)
        repo = SqliteVaultRepository()
        wiper = CtypesMemoryWiper()
        auth = AuthService(repo, wiper=wiper)
        entries = EntryService(repo)
        backup = BackupService(repo, auth, MsOffCryptoExcelExporter())
        clipboard = ClipboardService(InMemoryClipboardAdapter())

        pw = generate_password()
        vault_file = root / "smoke.vault"
        res = auth.create_vault(vault_file, pw)
        entry = entries.create_entry(
            res.session,
            title="SmokeEntry",
            category=EntryCategory.WEB,
            username="smoke",
            password=generate_password(),
        )
        clipboard.copy_secret(entry.password)
        if not clipboard.clear_if_matches():
            raise RuntimeError("Frozen smoke clipboard check failed")
        backup.export_encrypted_vault(root / "smoke_bak.vault")
        backup.export_protected_excel(
            res.session,
            pw,
            generate_password(),
            root / "smoke.xlsx",
        )
        auth.lock(res.session)

        # Verify atomic Notepad local storage round-trip in isolated temp dir
        fs = LocalFileStorageAdapter()
        md_file = root / "smoke_note.md"
        fs.write_text_file(md_file, "# Smoke\nOK", EncodingKind.UTF8, LineEnding.LF)
        text_back, _, _, _ = fs.read_text_file(md_file)
        if text_back != "# Smoke\nOK":
            raise RuntimeError("Frozen smoke Notepad atomic storage check failed")

    app = QApplication([])
    window = build_main_window(headless_clipboard=True)
    window.close()
    app.quit()
    return 0


def _set_windows_app_user_model_id() -> None:
    """Bind a dedicated Windows Taskbar AppUserModelID so the SAP icon displays reliably."""
    if sys.platform != "win32":
        return
    try:
        shell32 = getattr(ctypes, "windll", None)
        if shell32 is not None:
            shell32.shell32.SetCurrentProcessExplicitAppUserModelID("SAP.WorkPlatform.Desktop")
    except (AttributeError, OSError):
        pass


def _resolve_app_icon() -> QIcon:
    """Return the primary Windows .ico application icon, falling back to SVG shield."""
    for rel in ("assets/icons/app_sap.ico", "assets/icons/sap_shield.svg"):
        candidate = resource_path(rel)
        if candidate.is_file():
            icon = QIcon(str(candidate))
            if not icon.isNull():
                return icon
    return QIcon()


def main(argv: Sequence[str] | None = None) -> int:
    """Launch SAP PySide6 desktop application (supports CLI files, --app, --check, --smoke)."""
    args = list(sys.argv[1:] if argv is None else argv)
    logger = configure_logging()
    logger.info("Starting SAP v%s", __version__)

    is_check, is_smoke, app_id, file_paths = parse_cli_args(args)
    if is_check:
        return 0
    if is_smoke:
        return _run_frozen_smoke_suite()

    settings = SettingsService().load()
    ipc = SingleInstanceBridge()
    if settings.platform.single_instance and ipc.try_send_to_existing(
        app_id=app_id,
        file_paths=file_paths,
    ):
        logger.info("Forwarded CLI open request to running SAP instance.")
        return 0

    _set_windows_app_user_model_id()
    app = QApplication(args)
    app.setStyle("Fusion")
    app.setApplicationName("SAP")
    app.setApplicationVersion(__version__)
    app_icon = _resolve_app_icon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    window = build_main_window()
    if file_paths or app_id:
        apply_external_open_request(window, app_id, file_paths)

    dispatcher = _IpcDispatcher(window)
    dispatcher.request_received.connect(
        lambda req_app, req_files: apply_external_open_request(window, req_app, req_files),
        Qt.ConnectionType.QueuedConnection,
    )
    if settings.platform.single_instance:
        ipc.start_server(
            lambda req_app, req_files: dispatcher.request_received.emit(req_app, req_files)
        )

    try:
        window.show()
        return int(app.exec())
    finally:
        ipc.stop()


if __name__ == "__main__":
    raise SystemExit(main())
