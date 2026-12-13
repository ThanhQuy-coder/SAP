"""Composition Root and application bootstrap for SAP."""

from __future__ import annotations

import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtWidgets import QApplication

from sap import __version__
from sap.application import (
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
)
from sap.apps.notepad.presentation import NotepadModule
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
from sap.platform import MainShellWindow
from sap.platform.vault_module import VaultModule
from sap.presentation.i18n import Translator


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
    shell.register_module(notepad_module)
    shell.register_module(vault_module)
    shell.activate_initial_module()
    return shell


def _run_frozen_smoke_suite() -> int:
    """Verify bundled resources, crypto, SQLite, Excel, and GUI initialization."""
    for rel in (
        "presentation/i18n/locales/vi.json",
        "presentation/i18n/locales/en.json",
        "presentation/themes/dark.qss",
        "presentation/themes/light.qss",
        "assets/icons/sap_shield.svg",
        "assets/wordlists/diceware_en.txt",
    ):
        if not resource_path(rel).is_file():
            raise FileNotFoundError(f"Missing bundled resource: {rel}")

    parse_wordlist(resource_path("assets/wordlists/diceware_en.txt").read_text("utf-8"))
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

    app = QApplication([])
    window = build_main_window(headless_clipboard=True)
    window.close()
    app.quit()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Launch SAP PySide6 desktop application (supports ``--check`` and ``--smoke``)."""
    args = list(sys.argv[1:] if argv is None else argv)
    logger = configure_logging()
    logger.info("Starting SAP v%s", __version__)

    if "--check" in args:
        return 0
    if "--smoke" in args:
        return _run_frozen_smoke_suite()

    app = QApplication(args)
    app.setStyle("Fusion")
    app.setApplicationName("SAP")
    app.setApplicationVersion(__version__)

    window = build_main_window()
    window.show()
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
