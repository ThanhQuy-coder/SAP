"""Integration tests for M3 PySide6 UI, i18n key parity, QSS themes, and QThreadPool workers."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from PySide6.QtWidgets import QLineEdit
from pytestqt.qtbot import QtBot

from sap.application import (
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SettingsService,
)
from sap.core.exceptions import InvalidCredentialsError
from sap.core.models import EntryCategory
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.resources import resource_path
from sap.infrastructure.security import CtypesMemoryWiper, Win32SessionMonitor
from sap.presentation.components import CopyToast, PasswordField, StrengthMeter
from sap.presentation.i18n import Translator
from sap.presentation.themes import load_stylesheet
from sap.presentation.views import GeneratorDialog, MainWindow
from sap.presentation.workers import map_error_to_i18n_key, run_in_background


def _flatten_keys(node: dict[str, object], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for k, v in node.items():
        full = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            flat.update(_flatten_keys(v, full))
        else:
            flat[full] = str(v)
    return flat


def test_i18n_locales_have_exact_key_parity_and_non_empty_values() -> None:
    """vi.json and en.json must expose identical dotted keys and non-empty strings."""
    vi_data = json.loads(resource_path("presentation/i18n/locales/vi.json").read_text("utf-8"))
    en_data = json.loads(resource_path("presentation/i18n/locales/en.json").read_text("utf-8"))

    vi_flat = _flatten_keys(vi_data)
    en_flat = _flatten_keys(en_data)

    assert set(vi_flat.keys()) == set(en_flat.keys())
    assert all(val.strip() != "" for val in vi_flat.values())
    assert all(val.strip() != "" for val in en_flat.values())


def test_themes_load_cleanly_and_no_gpl_widgets() -> None:
    """Dark and light QSS themes load cleanly and project avoids GPLv3 widget deps."""
    assert "QMainWindow" in load_stylesheet("dark")
    assert "QMainWindow" in load_stylesheet("light")

    src_root = Path(__file__).resolve().parents[2] / "src" / "sap"
    for py_file in src_root.rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        assert "qfluentwidgets" not in content.lower()


def test_security_components_and_live_retranslation(qtbot: QtBot) -> None:
    """PasswordField, StrengthMeter, and CopyToast mask secrets and retranslate live."""
    translator = Translator("vi")
    field = PasswordField(translator, placeholder_key="unlock.password_placeholder")
    qtbot.addWidget(field)

    assert field.line_edit.echoMode() == QLineEdit.EchoMode.Password
    field.set_text("SecretValue#123")
    assert field.text() == "SecretValue#123"
    assert field.line_edit.echoMode() == QLineEdit.EchoMode.Password

    field.toggle_btn.click()
    assert field.line_edit.echoMode() == QLineEdit.EchoMode.Normal
    field.clear_secret()
    assert field.text() == ""
    assert field.line_edit.echoMode() == QLineEdit.EchoMode.Password

    meter = StrengthMeter(translator, theme_name="dark")
    qtbot.addWidget(meter)
    meter.update_for_password("Correct-Horse-Battery-99!")
    vi_text = meter.score_label.text()
    translator.set_language("en")
    assert meter.score_label.text() != vi_text

    toast = CopyToast(translator)
    qtbot.addWidget(toast)
    toast.show_countdown(20)
    assert "20" in toast.label.text()
    toast.show_cleared()
    assert toast.label.text() == translator.t("vault.toast_cleared")
    toast.reset()
    assert toast.label.text() == ""


def test_background_worker_runs_off_gui_thread(qtbot: QtBot) -> None:
    """run_in_background executes work on a QThreadPool thread and maps errors safely."""
    main_tid = threading.get_ident()
    results: list[tuple[int, str]] = []
    errors: list[str] = []

    def _work() -> tuple[int, str]:
        return threading.get_ident(), "ok"

    run_in_background(
        _work,
        on_success=lambda res: results.append(res),
    )
    qtbot.waitUntil(lambda: len(results) == 1, timeout=3000)
    assert results[0][0] != main_tid
    assert results[0][1] == "ok"

    def _fail() -> None:
        raise InvalidCredentialsError("do not expose secret")

    run_in_background(
        _fail,
        on_error=lambda exc: errors.append(map_error_to_i18n_key(exc)),
    )
    qtbot.waitUntil(lambda: len(errors) == 1, timeout=3000)
    assert errors == ["errors.invalid_credentials"]


def test_main_window_unlock_search_copy_and_lock_flow(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """End-to-end GUI unlock, table projection safety, search, copy, and lock cleanup."""
    vault_path = tmp_path / "ui_test.vault"
    repo = SqliteVaultRepository()
    wiper = CtypesMemoryWiper()
    auth = AuthService(repo, wiper=wiper)
    entries_svc = EntryService(repo)
    clipboard_port = InMemoryClipboardAdapter()
    clipboard_svc = ClipboardService(clipboard_port)
    backup_svc = BackupService(repo, auth, MsOffCryptoExcelExporter())
    settings_svc = SettingsService(tmp_path / "settings.json")
    translator = Translator("vi")
    session_mon = Win32SessionMonitor()

    master_pw = "Emerald-Garden-Lantern-2026!"
    created = auth.create_vault(vault_path, master_pw)
    entries_svc.create_entry(
        created.session,
        title="Ngân hàng Test",
        category=EntryCategory.BANKING,
        username="ui_user@example.com",
        password="UltraHiddenUiPassword!99",
        url="https://bank.example",
    )
    auth.lock(created.session)

    window = MainWindow(
        translator=translator,
        settings_service=settings_svc,
        auth_service=auth,
        entry_service=entries_svc,
        clipboard_service=clipboard_svc,
        backup_service=backup_svc,
        session_monitor=session_mon,
    )
    qtbot.addWidget(window)
    window.show()

    try:
        assert window.stack.currentWidget() is window.unlock_view

        # Unlock via UnlockView non-blocking worker
        window.unlock_view.path_edit.setText(str(vault_path))
        window.unlock_view.pw_field.set_text(master_pw)
        window.unlock_view.unlock_btn.click()

        qtbot.waitUntil(
            lambda: window.stack.currentWidget() is window.vault_view,
            timeout=5000,
        )
        assert window._session is not None
        dek_ref = window._session.require_dek()

        # Table renders summary only — plaintext password must never appear in table cells
        assert window.vault_view.table.rowCount() == 1
        for col in range(window.vault_view.table.columnCount()):
            cell = window.vault_view.table.item(0, col)
            assert cell is not None
            assert "UltraHiddenUiPassword!99" not in cell.text()

        # Detail password field is masked by default
        assert window.vault_view.detail_pw_field.line_edit.echoMode() == QLineEdit.EchoMode.Password

        # Search filters in-memory
        window.vault_view.search_edit.setText("ngan hang")
        assert window.vault_view.table.rowCount() == 1
        window.vault_view.search_edit.setText("nonexistent")
        assert window.vault_view.table.rowCount() == 0
        window.vault_view.search_edit.clear()
        assert window.vault_view.table.rowCount() == 1

        # Copy password updates clipboard & CopyToast
        window.vault_view.copy_pw_btn.click()
        assert clipboard_port.read_text() == "UltraHiddenUiPassword!99"
        assert window.vault_view.copy_toast.isVisible()

        # Live language & theme switch
        window._on_quick_language("en")
        assert translator.language == "en"
        window._on_quick_theme("light")

        # Generator dialog generates valid password
        gen_dlg = GeneratorDialog(translator, clipboard_svc, theme_name="light", parent=window)
        qtbot.addWidget(gen_dlg)
        assert len(gen_dlg.result_edit.text()) >= 16

        # Lock wipes UI, clipboard, and DEK buffer
        window.lock_vault()
        assert window.stack.currentWidget() is window.unlock_view
        assert window.vault_view.table.rowCount() == 0
        assert window.vault_view.detail_pw_field.text() == ""
        assert clipboard_port.read_text() == ""
        assert dek_ref == bytearray(len(dek_ref))
    finally:
        window.close()
