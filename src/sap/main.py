"""Composition Root, CLI entrypoint, and Single-Instance IPC bootstrap for SAP."""

from __future__ import annotations

import argparse
import ctypes
import faulthandler
import os
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sap import __version__
from sap.infrastructure.resources import resource_path
from sap.platform.ipc import SingleInstanceBridge
from sap.platform.logging_config import configure_logging, default_log_dir
from sap.platform.settings_service import AppSettings, SettingsService

if TYPE_CHECKING:
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QSplashScreen

    from sap.platform.shell_window import MainShellWindow


def _create_ipc_dispatcher(parent: Any) -> Any:
    """Create a QObject bridge delivering IPC open requests onto the GUI thread."""
    from PySide6.QtCore import QObject, Signal

    class _IpcDispatcher(QObject):
        request_received = Signal(object, object)

    return _IpcDispatcher(parent)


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
    from sap.apps.notepad.presentation import NotepadModule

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


def build_main_window(
    *,
    headless_clipboard: bool = False,
    settings: AppSettings | None = None,
) -> MainShellWindow:
    """Wire all Clean Architecture dependencies and construct MainShellWindow."""
    from sap.apps.notepad.presentation import NotepadModule
    from sap.apps.scheduler.core import ScheduledTask
    from sap.apps.scheduler.presentation import SchedulerModule
    from sap.apps.scratchpad.presentation import ScratchpadModule
    from sap.apps.vault.application import (
        AuthService,
        BackupService,
        ClipboardService,
        EntryService,
    )
    from sap.apps.vault.core.interfaces import ClipboardPort
    from sap.apps.vault.infrastructure.database import SqliteVaultRepository
    from sap.apps.vault.infrastructure.os_clipboard import (
        InMemoryClipboardAdapter,
        PosixClipboardAdapter,
        Win32ClipboardAdapter,
    )
    from sap.apps.vault.infrastructure.security import CtypesMemoryWiper, Win32SessionMonitor
    from sap.apps.vault.presentation.vault_module import VaultModule
    from sap.platform.shell_window import MainShellWindow
    from sap.presentation.i18n import Translator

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

    auth_service = AuthService(repository, wiper=wiper)
    entry_service = EntryService(repository)
    clipboard_service = ClipboardService(clipboard)
    backup_service = BackupService(repository)
    settings_service = SettingsService()
    loaded_settings = settings if settings is not None else settings_service.load()
    translator = Translator(loaded_settings.language)

    shell = MainShellWindow(
        translator=translator,
        settings_service=settings_service,
        settings=loaded_settings,
    )
    notepad_module = NotepadModule(
        translator=translator,
        settings_service=settings_service,
        settings=loaded_settings,
        parent=shell,
    )
    vault_module = VaultModule(
        translator=translator,
        settings_service=settings_service,
        settings=loaded_settings,
        auth_service=auth_service,
        entry_service=entry_service,
        clipboard_service=clipboard_service,
        backup_service=backup_service,
        session_monitor=session_monitor,
        parent=shell,
    )
    scratchpad_module = ScratchpadModule(
        translator=translator,
        settings=loaded_settings,
        parent=shell,
    )

    def _open_note_from_scheduler(path: Path) -> None:
        shell.restore_from_tray()
        shell.activate_module("notepad")
        if path.is_file():
            notepad_module.open_files([path])

    scheduler_module = SchedulerModule(
        translator=translator,
        settings=loaded_settings,
        open_note_cb=_open_note_from_scheduler,
        open_md_paths_cb=notepad_module.open_md_paths,
        parent=shell,
    )

    def _on_scheduler_reminder_due(task_obj: object) -> None:
        if not isinstance(task_obj, ScheduledTask):
            return
        task: ScheduledTask = task_obj

        def _open_reminder() -> None:
            shell.activate_module("scheduler")
            scheduler_module.show_reminder_popup(task)

        body = task.notes or task.due_at
        shell.show_system_notification(
            f"{translator.t('scheduler.reminder_title')}: {task.title}",
            body,
            on_clicked=_open_reminder,
        )
        scheduler_module.show_reminder_popup(task)

    scheduler_module.reminder_due.connect(_on_scheduler_reminder_due)

    shell.register_module(notepad_module)
    shell.register_module(vault_module)
    shell.register_module(scratchpad_module)
    shell.register_module(scheduler_module)
    shell.activate_initial_module()
    return shell


def _run_frozen_smoke_suite() -> int:
    """Verify bundled resources, crypto, Keyfile 2FA, SQLite, Markdown, and GUI initialization."""
    from PySide6.QtWidgets import QApplication

    from sap.apps.notepad.core import EncodingKind, LineEnding
    from sap.apps.notepad.infrastructure import LocalFileStorageAdapter, MarkdownItRenderer
    from sap.apps.scheduler.application import SchedulerService
    from sap.apps.scheduler.core import TaskPriority, TaskRecurrence
    from sap.apps.scheduler.infrastructure import JsonTaskStoreAdapter
    from sap.apps.scratchpad.core import compute_text_diff, decode_jwt_offline
    from sap.apps.vault.application import (
        AuthService,
        BackupService,
        ClipboardService,
        EntryService,
        read_keyfile_bytes,
        write_generated_keyfile,
    )
    from sap.apps.vault.core.models import EntryCategory
    from sap.apps.vault.core.password import generate_password, parse_wordlist
    from sap.apps.vault.infrastructure.database import SqliteVaultRepository
    from sap.apps.vault.infrastructure.os_clipboard import InMemoryClipboardAdapter
    from sap.apps.vault.infrastructure.security import CtypesMemoryWiper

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
        "assets/icons/calendar_clock.svg",
        "assets/icons/bell.svg",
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
        backup = BackupService(repo)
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
        kf_file = write_generated_keyfile(root / "smoke.key")
        kf_bytes = read_keyfile_bytes(kf_file)
        auth.enable_keyfile_2fa(res.session, pw, kf_bytes)
        auth.lock(res.session)
        if not auth.is_keyfile_required_for_path(vault_file):
            raise RuntimeError("Frozen smoke Keyfile 2FA detection check failed")
        kf_session = auth.unlock_with_password(vault_file, pw, keyfile_bytes=kf_bytes)
        auth.disable_keyfile_2fa(kf_session, pw, kf_bytes)
        auth.lock(kf_session)

        # Verify atomic Notepad local storage round-trip in isolated temp dir
        fs = LocalFileStorageAdapter()
        md_file = root / "smoke_note.md"
        fs.write_text_file(md_file, "# Smoke\nOK", EncodingKind.UTF8, LineEnding.LF)
        text_back, _, _, _ = fs.read_text_file(md_file)
        if text_back != "# Smoke\nOK":
            raise RuntimeError("Frozen smoke Notepad atomic storage check failed")

        # Verify offline JWT Decoder, Text Diff, and Work Scheduler JSON persistence
        diff_res = compute_text_diff("a\nb", "a\nc")
        if diff_res.changed_lines != 1:
            raise RuntimeError("Frozen smoke Text Diff check failed")
        jwt_res = decode_jwt_offline(
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
            "eyJzdWIiOiIxMjM0NTY3ODkwIiwiZXhwIjoyMDAwMDAwMDAwfQ.sig"
        )
        if jwt_res.payload.get("sub") != "1234567890":
            raise RuntimeError("Frozen smoke JWT Decoder check failed")
        sched_svc = SchedulerService(JsonTaskStoreAdapter(root / "scheduler"))
        created_task = sched_svc.create_task(
            title="Smoke Task",
            due_at="2099-01-01T09:00:00+00:00",
            priority=TaskPriority.HIGH,
            recurrence=TaskRecurrence.ONCE,
            linked_md_path=str(md_file),
        )
        if not sched_svc.get_task(created_task.task_id):
            raise RuntimeError("Frozen smoke Scheduler check failed")

    app = QApplication([])
    window = build_main_window(headless_clipboard=True)
    window.close()
    app.quit()
    return 0


def _set_windows_app_user_model_id() -> None:
    """Bind a Windows AppUserModelID only in unfrozen dev runs.

    When running a frozen PyInstaller ``SAP.exe`` pinned directly to the taskbar,
    Windows groups the shortcut by the executable path identity; overriding the
    process AUMID causes a second taskbar icon to appear.
    """
    if sys.platform != "win32" or getattr(sys, "frozen", False):
        return
    try:
        shell32 = getattr(ctypes, "windll", None)
        if shell32 is not None:
            shell32.shell32.SetCurrentProcessExplicitAppUserModelID("SAP.WorkPlatform.Desktop")
    except (AttributeError, OSError):
        pass


def _resolve_app_icon() -> QIcon:
    """Return the primary Windows .ico application icon, falling back to SVG shield."""
    from PySide6.QtGui import QIcon

    for rel in ("assets/icons/app_sap.ico", "assets/icons/sap_shield.svg"):
        candidate = resource_path(rel)
        if candidate.is_file():
            icon = QIcon(str(candidate))
            if not icon.isNull():
                return icon
    return QIcon()


def _create_startup_splash(
    app_icon: QIcon,
    theme_name: str,
    language: str = "vi",
) -> QSplashScreen | None:
    """Create a crisp HiDPI splash card for immediate launch feedback."""
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return None
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
    from PySide6.QtWidgets import QApplication, QSplashScreen

    is_dark = theme_name != "light"
    bg = QColor("#111622" if is_dark else "#F8FAFC")
    border = QColor("#2A3447" if is_dark else "#CBD5E1")
    accent = QColor("#3B82F6" if is_dark else "#2563EB")
    title_col = QColor("#F1F5F9" if is_dark else "#0F172A")
    sub_col = QColor("#94A3B8" if is_dark else "#475569")
    status_col = QColor("#64748B")

    width, height = 360, 184
    app_inst = QApplication.instance()
    screen = app_inst.primaryScreen() if isinstance(app_inst, QApplication) else None
    dpr = max(1.0, float(screen.devicePixelRatio())) if screen is not None else 1.0

    pixmap = QPixmap(int(width * dpr), int(height * dpr))
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(bg)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    painter.fillRect(0, 0, width, 4, accent)
    painter.setPen(border)
    painter.drawRect(0, 0, width - 1, height - 1)

    if not app_icon.isNull():
        app_icon.paint(painter, (width - 52) // 2, 24, 52, 52)

    title_font = QFont("Segoe UI", 15, QFont.Weight.Bold)
    painter.setFont(title_font)
    painter.setPen(title_col)
    painter.drawText(
        QRect(0, 86, width, 28),
        Qt.AlignmentFlag.AlignCenter,
        f"SAP v{__version__}",
    )

    sub_font = QFont("Segoe UI", 10, QFont.Weight.Normal)
    painter.setFont(sub_font)
    painter.setPen(sub_col)
    painter.drawText(
        QRect(0, 116, width, 22),
        Qt.AlignmentFlag.AlignCenter,
        "Vault · Notepad · Scratchpad · Scheduler",
    )

    status_font = QFont("Segoe UI", 9, QFont.Weight.Normal)
    painter.setFont(status_font)
    painter.setPen(status_col)
    status_text = "Đang khởi động..." if language == "vi" else "Starting..."
    painter.drawText(QRect(0, 144, width, 20), Qt.AlignmentFlag.AlignCenter, status_text)
    painter.end()

    splash = QSplashScreen(
        pixmap,
        Qt.WindowType.SplashScreen | Qt.WindowType.WindowStaysOnTopHint,
    )
    splash.show()
    return splash


def main(argv: Sequence[str] | None = None) -> int:
    """Launch SAP PySide6 desktop application (supports CLI files, --app, --check, --smoke)."""
    args = list(sys.argv[1:] if argv is None else argv)
    logger = configure_logging()
    logger.info("Starting SAP v%s", __version__)

    crash_log_file = None
    try:
        crash_log_path = default_log_dir() / "crash.log"
        crash_log_path.parent.mkdir(parents=True, exist_ok=True)
        crash_log_file = crash_log_path.open("a", encoding="utf-8")
        faulthandler.enable(file=crash_log_file, all_threads=True)
    except OSError:
        crash_log_file = None

    try:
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
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication

        start_minimized = "--minimized" in args
        qt_args = [sys.argv[0], *[a for a in args if a != "--minimized"]]
        app = QApplication(qt_args)
        app.setStyle("Fusion")
        app.setApplicationName("SAP")
        app.setApplicationVersion(__version__)
        app_icon = _resolve_app_icon()
        if not app_icon.isNull():
            app.setWindowIcon(app_icon)

        splash = (
            None
            if start_minimized
            else _create_startup_splash(app_icon, settings.theme, settings.language)
        )
        if splash is not None:
            app.processEvents()

        window = build_main_window(settings=settings)
        if file_paths or app_id:
            apply_external_open_request(window, app_id, file_paths)

        dispatcher = _create_ipc_dispatcher(window)
        dispatcher.request_received.connect(
            lambda req_app, req_files: apply_external_open_request(window, req_app, req_files),
            Qt.ConnectionType.QueuedConnection,
        )
        if settings.platform.single_instance:
            ipc.start_server(
                lambda req_app, req_files: dispatcher.request_received.emit(req_app, req_files)
            )

        try:
            if start_minimized and window.has_system_tray:
                window.hide()
            elif start_minimized:
                window.showMinimized()
            else:
                window.show()
                window.raise_()
                window.activateWindow()
            if splash is not None:
                splash.finish(window)
            return int(app.exec())
        finally:
            ipc.stop()
    finally:
        if crash_log_file is not None:
            try:
                faulthandler.disable()
                crash_log_file.close()
            except OSError:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
