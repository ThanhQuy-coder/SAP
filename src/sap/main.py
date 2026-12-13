"""Composition Root and application bootstrap for SAP."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from PySide6.QtWidgets import QApplication

from sap import __version__
from sap.application import (
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
)
from sap.core.interfaces import ClipboardPort
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter, Win32ClipboardAdapter
from sap.infrastructure.security import (
    CtypesMemoryWiper,
    Win32SessionMonitor,
    configure_logging,
)
from sap.presentation.i18n import Translator
from sap.presentation.views import MainWindow


def build_main_window(*, headless_clipboard: bool = False) -> MainWindow:
    """Wire all Clean Architecture dependencies and construct MainWindow."""
    repository = SqliteVaultRepository()
    wiper = CtypesMemoryWiper()
    clipboard: ClipboardPort = (
        Win32ClipboardAdapter()
        if sys.platform == "win32" and not headless_clipboard
        else InMemoryClipboardAdapter()
    )
    session_monitor = Win32SessionMonitor()
    excel_exporter = MsOffCryptoExcelExporter()

    auth_service = AuthService(repository, wiper=wiper)
    entry_service = EntryService(repository)
    clipboard_service = ClipboardService(clipboard)
    backup_service = BackupService(repository, auth_service, excel_exporter)
    settings_service = SettingsService()
    translator = Translator(settings_service.load().language)

    return MainWindow(
        translator=translator,
        settings_service=settings_service,
        auth_service=auth_service,
        entry_service=entry_service,
        clipboard_service=clipboard_service,
        backup_service=backup_service,
        session_monitor=session_monitor,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Launch SAP PySide6 desktop application (supports ``--check`` smoke mode)."""
    args = list(sys.argv[1:] if argv is None else argv)
    logger = configure_logging()
    logger.info("Starting SAP v%s", __version__)

    if "--check" in args:
        return 0

    app = QApplication(args)
    app.setApplicationName("SAP")
    app.setApplicationVersion(__version__)

    window = build_main_window()
    window.show()
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
