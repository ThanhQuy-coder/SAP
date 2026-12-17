"""Integration tests for M3 PySide6 UI, i18n key parity, QSS themes, and QThreadPool workers."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QMessageBox, QPushButton, QWidget
from pytestqt.qtbot import QtBot

from sap.application import (
    AppSettings,
    AuditFinding,
    AuditService,
    AuthService,
    BackupService,
    ClipboardService,
    EntryService,
    SecurityAuditReport,
    SettingsService,
)
from sap.core.exceptions import InvalidCredentialsError
from sap.core.models import CipherAlgorithm, EntryCategory, EntrySummary, VaultEntry
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.os_clipboard import InMemoryClipboardAdapter
from sap.infrastructure.resources import resource_path
from sap.infrastructure.security import (
    CtypesMemoryWiper,
    InMemoryQuickUnlockStore,
    Win32SessionMonitor,
)
from sap.presentation.components import CopyToast, FlowLayout, PasswordField, StrengthMeter
from sap.presentation.i18n import Translator
from sap.presentation.themes import load_stylesheet, themed_icon
from sap.presentation.views import (
    AuditDialog,
    CreateVaultDialog,
    EntryDialog,
    GeneratorDialog,
    MainWindow,
    RecoveryDialog,
    SensitiveAuthDialog,
    SettingsDialog,
)
from sap.presentation.views.category_helpers import resolve_category_input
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

        # Detail password field is masked & zero-reveal, and manual Ctrl+C is blocked
        assert window.vault_view.detail_pw_field.line_edit.echoMode() == QLineEdit.EchoMode.Password
        assert window.vault_view.detail_pw_field.toggle_btn.isVisible() is False
        assert window.vault_view.detail_pw_field.text() != "UltraHiddenUiPassword!99"
        copy_ev = QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_C,
            Qt.KeyboardModifier.ControlModifier,
        )
        assert QApplication.sendEvent(window.vault_view.detail_pw_field.line_edit, copy_ev) is True
        assert clipboard_port.read_text() == ""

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


def test_qss_resolves_icons_and_combobox_popup_contrast(qtbot: QtBot) -> None:
    """Both QSS themes resolve SVG placeholders, style ComboBox popups, and load all icons."""
    _ = qtbot
    import re

    for theme in ("dark", "light"):
        qss = load_stylesheet(theme)
        assert "{{" not in qss
        assert "QComboBox QAbstractItemView" in qss
        assert "QComboBox::down-arrow" in qss
        assert "QSpinBox::up-arrow" in qss
        assert "QSpinBox::down-arrow" in qss
        assert "QPushButton#IconButton" in qss
        assert "QScrollArea" in qss
        assert "QLabel#DetailFieldLabel" in qss
        assert "QFrame#DetailMetaCard" in qss
        assert "QFrame#UndoBanner" in qss
        for url_match in re.findall(r"url\(([^)]+)\)", qss):
            clean_path = url_match.strip().strip("\"'")
            assert Path(clean_path).is_file(), f"Missing QSS asset: {clean_path}"

    icons_dir = resource_path("assets/icons")
    svg_files = sorted(icons_dir.glob("*.svg"))
    assert len(svg_files) >= 20
    for svg_path in svg_files:
        for theme in ("dark", "light"):
            icon = themed_icon(svg_path.stem, theme, size=16)
            assert not icon.isNull()
            assert not icon.pixmap(16, 16).isNull()
            accent_icon = themed_icon(svg_path.stem, theme, on_accent=True, size=16)
            assert not accent_icon.isNull()


def test_password_field_icon_tooltip_and_no_clipped_text(qtbot: QtBot) -> None:
    """PasswordField uses crisp eye/eye_off icons with tooltip and zero label truncation."""
    translator = Translator("vi")
    field = PasswordField(
        translator,
        placeholder_key="unlock.password_placeholder",
        theme_name="dark",
    )
    qtbot.addWidget(field)
    field.resize(340, 42)
    field.show()
    QApplication.processEvents()

    assert field.toggle_btn.text() == ""
    assert not field.toggle_btn.icon().isNull()
    assert field.toggle_btn.width() >= 34
    assert field.toggle_btn.toolTip() == translator.t("app.show_password")

    field.toggle_btn.click()
    assert field.line_edit.echoMode() == QLineEdit.EchoMode.Normal
    assert not field.toggle_btn.icon().isNull()
    assert field.toggle_btn.toolTip() == translator.t("app.hide_password")

    translator.set_language("en")
    assert field.toggle_btn.toolTip() == translator.t("app.hide_password")

    field.set_theme("light")
    assert not field.toggle_btn.icon().isNull()


def test_responsive_flowlayout_wraps_cleanly_without_overlap(qtbot: QtBot) -> None:
    """FlowLayout places buttons in one row when wide and wraps neatly when narrow."""
    host = QWidget()
    host.setMinimumWidth(180)
    flow = FlowLayout(host, margin=4, h_spacing=8, v_spacing=8)
    buttons: list[QPushButton] = []
    for idx in range(5):
        btn = QPushButton(f"Action Button {idx}", host)
        btn.setMinimumHeight(34)
        flow.addWidget(btn)
        buttons.append(btn)

    qtbot.addWidget(host)
    wide_width = max(900, sum(btn.sizeHint().width() for btn in buttons) + 8 * len(buttons) + 24)
    host.resize(wide_width, 140)
    host.show()
    QApplication.processEvents()

    wide_ys = {btn.y() for btn in buttons}
    assert len(wide_ys) == 1

    narrow_width = max(260, max(btn.sizeHint().width() for btn in buttons) + 24)
    host.resize(narrow_width, 260)
    QApplication.processEvents()
    narrow_ys = {btn.y() for btn in buttons}
    assert len(narrow_ys) > 1
    assert flow.heightForWidth(narrow_width) > flow.heightForWidth(wide_width)
    for i, a in enumerate(buttons):
        assert a.width() >= a.minimumSizeHint().width() - 2
        for b in buttons[i + 1 :]:
            assert not a.geometry().intersects(b.geometry())


def test_all_views_have_icons_dropdown_text_and_responsive_geometry(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """All buttons across UnlockView & MainVaultView carry icons and fit compact viewports."""
    vault_path = tmp_path / "responsive.vault"
    repo = SqliteVaultRepository()
    wiper = CtypesMemoryWiper()
    auth = AuthService(repo, wiper=wiper)
    entries_svc = EntryService(repo)
    clipboard_svc = ClipboardService(InMemoryClipboardAdapter())
    backup_svc = BackupService(repo, auth, MsOffCryptoExcelExporter())
    settings_svc = SettingsService(tmp_path / "settings.json")
    translator = Translator("vi")
    session_mon = Win32SessionMonitor()

    master_pw = "Mountain-River-Falcon-2026!"
    created = auth.create_vault(vault_path, master_pw)
    entries_svc.create_entry(
        created.session,
        title="GitHub Enterprise Workspace",
        category=EntryCategory.WORK,
        username="dev@company.example",
        password="VeryStrongEntryPassword#42",
        url="https://github.com/org/sap",
        totp_secret="JBSWY3DPEHPK3PXP",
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
    window.resize(880, 580)
    window.show()
    QApplication.processEvents()

    try:
        # UnlockView buttons all carry non-null SVG icons and non-clipped widths
        uv = window.unlock_view
        for btn in (
            uv.theme_btn,
            uv.browse_btn,
            uv.unlock_btn,
            uv.quick_unlock_btn,
            uv.create_btn,
            uv.import_btn,
            uv.recover_btn,
        ):
            assert not btn.icon().isNull()

        assert uv.card.width() >= 360
        assert uv.unlock_btn.width() >= uv.unlock_btn.minimumSizeHint().width() - 2

        # Unlock and inspect MainVaultView at compact 880x580
        uv.path_edit.setText(str(vault_path))
        uv.pw_field.set_text(master_pw)
        uv.unlock_btn.click()
        qtbot.waitUntil(lambda: window.stack.currentWidget() is window.vault_view, timeout=5000)
        QApplication.processEvents()

        vv = window.vault_view
        for btn in (
            vv.new_btn,
            vv.generator_btn,
            vv.audit_btn,
            vv.settings_btn,
            vv.lock_btn,
            vv.empty_trash_btn,
            vv.copy_pw_btn,
            vv.copy_user_btn,
            vv.copy_notes_btn,
            vv.copy_totp_btn,
            vv.edit_btn,
            vv.trash_btn,
            vv.restore_btn,
            vv.delete_perm_btn,
            vv.undo_btn,
            vv.undo_dismiss_btn,
        ):
            assert not btn.icon().isNull()

        assert len(vv.search_edit.actions()) >= 1
        assert not vv.search_edit.actions()[0].icon().isNull()
        for row in range(vv.sidebar_list.count()):
            item = vv.sidebar_list.item(row)
            assert item.text().strip() != ""
            assert not item.icon().isNull()

        # Table renders clean formatted timestamp without +00:00 and readable columns
        assert vv.search_edit.width() >= 200
        assert vv.table.width() >= 300
        assert vv.detail_card.width() >= 280
        updated_cell = vv.table.item(0, 4)
        assert updated_cell is not None
        assert "+00:00" not in updated_cell.text()

        # Visible toolbar buttons inside FlowLayout never overlap or clip below minimum
        visible_toolbar_btns = [
            b
            for b in (vv.new_btn, vv.generator_btn, vv.audit_btn, vv.settings_btn, vv.lock_btn)
            if b.isVisible()
        ]
        for i, a in enumerate(visible_toolbar_btns):
            assert a.width() >= a.minimumSizeHint().width() - 2
            for b in visible_toolbar_btns[i + 1 :]:
                assert not a.geometry().intersects(b.geometry())

        # Resize up to desktop width cleanly: all toolbar buttons sit on 1 row & refresh icons
        desktop_w = max(1240, sum(b.sizeHint().width() for b in visible_toolbar_btns) + 140)
        window.resize(desktop_w, 740)
        QApplication.processEvents()
        desktop_ys = {
            b.y()
            for b in (vv.new_btn, vv.generator_btn, vv.audit_btn, vv.settings_btn, vv.lock_btn)
            if b.isVisible()
        }
        assert len(desktop_ys) == 1
        window._on_quick_theme("light")
        assert not vv.new_btn.icon().isNull()
        assert not vv.lock_btn.icon().isNull()
        assert not uv.unlock_btn.icon().isNull()
    finally:
        window.close()


def test_all_dialogs_combobox_text_icons_and_retranslation(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Every modal dialog has icons, non-empty ComboBox labels in VI & EN, and retranslates live."""
    vault_path = tmp_path / "dialogs.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    clipboard_svc = ClipboardService(InMemoryClipboardAdapter())
    backup_svc = BackupService(repo, auth, MsOffCryptoExcelExporter())
    settings_svc = SettingsService(tmp_path / "settings.json")
    translator = Translator("vi")

    created = auth.create_vault(vault_path, "Dialog-Strong-Passphrase-2026!")
    session = created.session
    try:
        # 1. EntryDialog category ComboBox non-empty across locales + button icons
        entry_dlg = EntryDialog(
            translator,
            clipboard_svc,
            theme_name="dark",
            existing=VaultEntry(
                entry_id="id-1",
                title="Sample Bank",
                category=EntryCategory.BANKING,
                username="user@bank.vn",
                password="Secret#Password99",
            ),
        )
        qtbot.addWidget(entry_dlg)
        entry_dlg.show()
        QApplication.processEvents()

        assert entry_dlg.category_combo.count() == len(EntryCategory)
        vi_cats = [
            entry_dlg.category_combo.itemText(i) for i in range(entry_dlg.category_combo.count())
        ]
        assert all(text.strip() != "" for text in vi_cats)
        assert "Ngân hàng" in vi_cats
        assert entry_dlg.category_combo.view().model().rowCount() == len(EntryCategory)

        translator.set_language("en")
        en_cats = [
            entry_dlg.category_combo.itemText(i) for i in range(entry_dlg.category_combo.count())
        ]
        assert "Banking" in en_cats
        assert en_cats != vi_cats
        for btn in (entry_dlg.generate_btn, entry_dlg.cancel_btn, entry_dlg.save_btn):
            assert not btn.icon().isNull()

        # Verify StrEnum category survives Qt QVariant serialization on save
        entry_dlg._on_save()
        assert entry_dlg.form_data is not None
        assert entry_dlg.form_data.category is EntryCategory.BANKING

        # 2. GeneratorDialog tabs, separator combo, and button icons
        translator.set_language("vi")
        gen_dlg = GeneratorDialog(translator, clipboard_svc, theme_name="dark")
        qtbot.addWidget(gen_dlg)
        gen_dlg.show()
        QApplication.processEvents()
        assert gen_dlg.sep_combo.count() == 4
        assert gen_dlg.tabs.tabText(0) == translator.t("generator.mode_random")
        for btn in (gen_dlg.regen_btn, gen_dlg.copy_btn, gen_dlg.use_btn, gen_dlg.close_btn):
            assert not btn.icon().isNull()

        # 3. CreateVaultDialog cipher combo (StrEnum round-trip) & button icons
        create_dlg = CreateVaultDialog(translator, auth, clipboard_svc, theme_name="light")
        qtbot.addWidget(create_dlg)
        create_dlg.show()
        QApplication.processEvents()
        assert create_dlg.cipher_combo.count() == 2
        assert all(
            create_dlg.cipher_combo.itemText(i).strip() != ""
            for i in range(create_dlg.cipher_combo.count())
        )
        chacha_idx = create_dlg.cipher_combo.findData(CipherAlgorithm.CHACHA20_POLY1305.value)
        assert chacha_idx >= 0
        create_dlg.cipher_combo.setCurrentIndex(chacha_idx)
        assert (
            CipherAlgorithm.from_str(str(create_dlg.cipher_combo.currentData()))
            is CipherAlgorithm.CHACHA20_POLY1305
        )
        assert " & " not in create_dlg.finish_btn.text()
        for btn in (
            create_dlg.browse_btn,
            create_dlg.cancel_btn,
            create_dlg.submit_btn,
            create_dlg.copy_rec_btn,
            create_dlg.finish_btn,
        ):
            assert not btn.icon().isNull()

        # 4. RecoveryDialog button icons, no mnemonic ampersands & retranslation
        rec_dlg = RecoveryDialog(
            translator,
            auth,
            clipboard_svc,
            initial_vault_path=str(vault_path),
            theme_name="dark",
        )
        qtbot.addWidget(rec_dlg)
        rec_dlg.show()
        QApplication.processEvents()
        assert " & " not in rec_dlg.rotate_dek_chk.text()
        for btn in (rec_dlg.browse_btn, rec_dlg.cancel_btn, rec_dlg.verify_btn, rec_dlg.apply_btn):
            assert not btn.icon().isNull()

        # 5. SettingsDialog ComboBoxes, cipher round-trip, zero Qt mnemonic '&', & icons
        settings_dlg = SettingsDialog(
            translator,
            settings_svc,
            AppSettings(language="vi", theme="dark"),
            auth,
            backup_svc,
            session=session,
        )
        qtbot.addWidget(settings_dlg)
        settings_dlg.show()
        QApplication.processEvents()

        for combo in (settings_dlg.lang_combo, settings_dlg.theme_combo, settings_dlg.cipher_combo):
            assert isinstance(combo, QComboBox)
            assert combo.count() >= 2
            assert all(combo.itemText(i).strip() != "" for i in range(combo.count()))

        assert settings_dlg.cipher_combo.findData(CipherAlgorithm.CHACHA20_POLY1305.value) >= 0
        assert " & " not in settings_dlg.tabs.tabText(0)
        assert " & " not in settings_dlg.tabs.tabText(1)
        assert " & " not in settings_dlg.backup_group.title()
        assert " & " not in settings_dlg.rotate_dek_chk.text()

        translator.set_language("en")
        assert settings_dlg.theme_combo.itemText(0) == "Dark"
        assert settings_dlg.theme_combo.itemText(1) == "Light"

        for btn in (
            settings_dlg.reencrypt_btn,
            settings_dlg.change_pw_btn,
            settings_dlg.export_vault_btn,
            settings_dlg.export_excel_btn,
            settings_dlg.enable_quick_btn,
            settings_dlg.disable_quick_btn,
            settings_dlg.close_btn,
            settings_dlg.save_btn,
        ):
            assert not btn.icon().isNull()
        assert settings_dlg.quick_status_lbl.text().strip() != ""

        # 6. AuditDialog column translations, findings & close icon
        sample_summary = EntrySummary(
            entry_id="e1",
            title="Legacy Account",
            category=EntryCategory.WEB,
            tags=(),
            username="user@site.test",
            url="https://site.test",
            favorite=False,
            created_at="2025-01-01T00:00:00Z",
            updated_at="2025-01-01T00:00:00+00:00",
            password_updated_at="2025-01-01T00:00:00Z",
            deleted_at=None,
            cipher_id=CipherAlgorithm.AES_256_GCM,
        )
        report = SecurityAuditReport(
            total_active=1,
            weak_count=1,
            reused_count=0,
            stale_count=1,
            findings=(
                AuditFinding(
                    summary=sample_summary,
                    score=1,
                    is_weak=True,
                    is_reused=False,
                    is_stale=True,
                ),
            ),
        )
        audit_dlg = AuditDialog(translator, report, theme_name="dark")
        qtbot.addWidget(audit_dlg)
        audit_dlg.show()
        QApplication.processEvents()
        assert not audit_dlg.close_btn.icon().isNull()
        score_hdr = audit_dlg.table.horizontalHeaderItem(2)
        assert score_hdr is not None
        assert score_hdr.text() == "Score"
        translator.set_language("vi")
        assert score_hdr.text() == "Điểm mạnh"
        _ = AuditService()
    finally:
        auth.lock(session)


def test_ui_custom_categories_entry_dialog_sidebar_and_retranslation(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Custom categories appear in EntryDialog & Sidebar, filter cleanly, and survive i18n."""
    vault_path = tmp_path / "ui_custom_cat.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries_svc = EntryService(repo)
    clipboard_svc = ClipboardService(InMemoryClipboardAdapter())
    backup_svc = BackupService(repo, auth, MsOffCryptoExcelExporter())
    settings_svc = SettingsService(tmp_path / "settings.json")
    translator = Translator("vi")
    session_mon = Win32SessionMonitor()

    master_pw = "Cobalt-Horizon-Custom-2026!"
    created = auth.create_vault(vault_path, master_pw)
    entries_svc.create_entry(
        created.session,
        title="MetaMask Vault",
        category="Ví điện tử",
        username="wallet-1",
        password="WalletPassword!99",
    )
    entries_svc.create_entry(
        created.session,
        title="Vietcombank",
        category=EntryCategory.BANKING,
        username="bank-user",
        password="BankPassword!99",
    )
    auth.lock(created.session)

    # Category resolution helper rejects blanks / >40 chars and maps built-ins cleanly
    assert resolve_category_input("   ", translator) is None
    assert resolve_category_input("X" * 41, translator) is None
    assert resolve_category_input("Ngân hàng", translator) is EntryCategory.BANKING
    assert resolve_category_input("  Ví   điện tử ", translator) == "Ví điện tử"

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
        window.unlock_view.path_edit.setText(str(vault_path))
        window.unlock_view.pw_field.set_text(master_pw)
        window.unlock_view.unlock_btn.click()
        qtbot.waitUntil(lambda: window.stack.currentWidget() is window.vault_view, timeout=5000)
        QApplication.processEvents()

        vv = window.vault_view
        assert not vv.add_category_btn.icon().isNull()

        # Sidebar includes built-ins AND persisted custom category "Ví điện tử"
        sidebar_labels = [vv.sidebar_list.item(i).text() for i in range(vv.sidebar_list.count())]
        assert "Ví điện tử" in sidebar_labels
        custom_row = sidebar_labels.index("Ví điện tử")
        assert not vv.sidebar_list.item(custom_row).icon().isNull()

        # Filtering sidebar by custom category shows only the custom-category entry
        vv.sidebar_list.setCurrentRow(custom_row)
        QApplication.processEvents()
        assert vv.table.rowCount() == 1
        cat_cell = vv.table.item(0, 1)
        assert cat_cell is not None
        assert cat_cell.text() == "Ví điện tử"
        assert vv.detail_cat_val.text() == "Ví điện tử"

        # Registering another custom category in session updates sidebar & EntryDialog combo
        assert window._session is not None
        window._session.register_custom_category("Cloud Server")
        vv.refresh_entries()
        assert any(
            vv.sidebar_list.item(i).text() == "Cloud Server" for i in range(vv.sidebar_list.count())
        )

        # Switching to English translates built-ins while preserving custom category verbatim
        window._on_quick_language("en")
        en_labels = [vv.sidebar_list.item(i).text() for i in range(vv.sidebar_list.count())]
        assert "Banking" in en_labels
        assert "Ví điện tử" in en_labels

        # EntryDialog accepts & preserves custom categories seamlessly
        entry_dlg = EntryDialog(
            translator,
            clipboard_svc,
            theme_name="dark",
            categories=entries_svc.list_categories(window._session),
            initial_category="Ví điện tử",
            parent=window,
        )
        qtbot.addWidget(entry_dlg)
        assert not entry_dlg.add_category_btn.icon().isNull()
        assert entry_dlg.category_combo.currentData() == "Ví điện tử"
        entry_dlg.title_edit.setText("Phantom Wallet")
        entry_dlg._on_save()
        assert entry_dlg.form_data is not None
        assert entry_dlg.form_data.category == "Ví điện tử"
    finally:
        window.close()


def test_ui_quick_unlock_2_minute_sensitive_reauth_and_zero_reveal_flow(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Quick Unlock defaults OFF, gates TOTP/Notes/Edit on 2-min re-auth, zero-reveals secrets."""
    vault_path = tmp_path / "ui_quick_reauth.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries_svc = EntryService(repo)
    clipboard_port = InMemoryClipboardAdapter()
    clipboard_svc = ClipboardService(clipboard_port)
    backup_svc = BackupService(repo, auth, MsOffCryptoExcelExporter())
    settings_svc = SettingsService(tmp_path / "settings.json")
    quick_store = InMemoryQuickUnlockStore()
    translator = Translator("vi")
    session_mon = Win32SessionMonitor()

    master_pw = "Emerald-Shield-Quick-2026!"
    created = auth.create_vault(vault_path, master_pw)
    entries_svc.create_entry(
        created.session,
        title="Production Root",
        category=EntryCategory.WORK,
        username="root@prod.local",
        password="TopSecretQuickPw#99",
        notes="Confidential recovery PIN: 9988",
        totp_secret="JBSWY3DPEHPK3PXP",
    )
    auth.enable_quick_unlock(created.session, quick_store, master_pw)
    auth.lock(created.session)

    # Default settings have quick_unlock_enabled=False -> UnlockView MUST hide quick_unlock_btn
    window = MainWindow(
        translator=translator,
        settings_service=settings_svc,
        auth_service=auth,
        entry_service=entries_svc,
        clipboard_service=clipboard_svc,
        backup_service=backup_svc,
        session_monitor=session_mon,
        quick_unlock=quick_store,
    )
    qtbot.addWidget(window)
    window.show()

    def _handle_open_sensitive_dialog(*, accept_with: str | None) -> None:
        for top in QApplication.topLevelWidgets():
            if isinstance(top, SensitiveAuthDialog) and top.isVisible():
                if accept_with is None:
                    top.reject()
                else:
                    top.pw_field.set_text(accept_with)
                    top.verify_btn.click()
                return

    try:
        window.unlock_view.path_edit.setText(str(vault_path))
        QApplication.processEvents()
        assert window.unlock_view.quick_unlock_btn.isVisible() is False

        # Explicitly enable machine-level Quick Unlock setting and verify button appears
        enabled_settings = AppSettings(quick_unlock_enabled=True)
        window.apply_settings(enabled_settings)
        QApplication.processEvents()
        assert window.unlock_view.quick_unlock_btn.isVisible() is True

        window.unlock_view.quick_unlock_btn.click()
        qtbot.waitUntil(lambda: window.stack.currentWidget() is window.vault_view, timeout=5000)
        QApplication.processEvents()

        session = window._session
        assert session is not None
        assert session.unlocked_via_quick_unlock is True
        assert session.sensitive_reauth_ttl_seconds == 120
        assert session.requires_sensitive_reauth() is True

        fake_now = [5000.0]
        session._time_fn = lambda: fake_now[0]

        vv = window.vault_view
        assert vv.detail_reauth_hint_lbl.isVisible() is True
        assert vv.unlock_sensitive_btn.isVisible() is True
        assert vv.detail_pw_field.line_edit.echoMode() == QLineEdit.EchoMode.Password
        assert vv.detail_pw_field.toggle_btn.isVisible() is False
        assert vv.detail_pw_field.text() != "TopSecretQuickPw#99"
        assert vv.detail_totp_val.text() == "••••••"
        assert "9988" not in vv.detail_notes_val.toPlainText()

        # Manual Ctrl+C in table and notes must be blocked
        ev_notes = QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_C,
            Qt.KeyboardModifier.ControlModifier,
        )
        ev_table = QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_C,
            Qt.KeyboardModifier.ControlModifier,
        )
        assert QApplication.sendEvent(vv.detail_notes_val, ev_notes) is True
        assert QApplication.sendEvent(vv.table, ev_table) is True
        assert clipboard_port.read_text() == ""

        # 1. Canceling SensitiveAuthDialog blocks copy & editing
        QTimer.singleShot(50, lambda: _handle_open_sensitive_dialog(accept_with=None))
        vv.copy_pw_btn.click()
        QApplication.processEvents()
        assert clipboard_port.read_text() == ""

        QTimer.singleShot(50, lambda: _handle_open_sensitive_dialog(accept_with=None))
        vv.copy_notes_btn.click()
        QApplication.processEvents()
        assert clipboard_port.read_text() == ""

        QTimer.singleShot(50, lambda: _handle_open_sensitive_dialog(accept_with=None))
        vv._on_edit_clicked()
        QApplication.processEvents()

        # 2. Providing Master Password authorizes TOTP/Notes reveal & opens 2-minute window
        QTimer.singleShot(50, lambda: _handle_open_sensitive_dialog(accept_with=master_pw))
        vv.unlock_sensitive_btn.click()
        qtbot.waitUntil(lambda: not session.requires_sensitive_reauth(), timeout=5000)
        assert vv.unlock_sensitive_btn.isVisible() is False
        assert vv.detail_totp_val.text() != "••••••"
        assert vv.detail_notes_val.toPlainText() == "Confidential recovery PIN: 9988"
        # Saved password stays masked & non-revealable even after re-auth!
        assert vv.detail_pw_field.toggle_btn.isVisible() is False
        assert vv.detail_pw_field.text() != "TopSecretQuickPw#99"

        # 3. Within 2 minutes (e.g. +90s), UI Copy buttons succeed without prompting
        fake_now[0] += 90.0
        vv.copy_pw_btn.click()
        assert clipboard_port.read_text() == "TopSecretQuickPw#99"
        vv.copy_notes_btn.click()
        assert clipboard_port.read_text() == "Confidential recovery PIN: 9988"
        vv.copy_totp_btn.click()
        assert len(clipboard_port.read_text()) == 6

        # 4. At 2 minutes (total +120s elapsed), window expires -> auto re-masks TOTP/Notes
        fake_now[0] += 30.0
        assert session.requires_sensitive_reauth() is True
        window._on_sensitive_window_expired()
        assert vv.detail_totp_val.text() == "••••••"
        assert "9988" not in vv.detail_notes_val.toPlainText()
        assert vv.unlock_sensitive_btn.isVisible() is True

        clipboard_port.clear()
        QTimer.singleShot(50, lambda: _handle_open_sensitive_dialog(accept_with=None))
        vv.copy_pw_btn.click()
        QApplication.processEvents()
        assert clipboard_port.read_text() == ""

        # EntryDialog never populates/reveals previously saved password or TOTP secret
        entry = entries_svc.get_entry(session, vv._summaries[0].entry_id)
        edit_dlg = EntryDialog(
            translator,
            clipboard_svc,
            theme_name="dark",
            existing=entry,
            parent=window,
        )
        qtbot.addWidget(edit_dlg)
        edit_dlg.show()
        QApplication.processEvents()
        assert edit_dlg.password_field.text() == ""
        assert edit_dlg.password_field.toggle_btn.isVisible() is False
        assert edit_dlg.password_field.toggle_btn.isEnabled() is False
        assert edit_dlg.totp_edit.text() == ""

        # Typing a brand-new password allows previewing the newly typed password
        edit_dlg.password_field.set_text("BrandNewPassword!123")
        assert edit_dlg.password_field.toggle_btn.isVisible() is True
        assert edit_dlg.password_field.toggle_btn.isEnabled() is True

        # Clearing back to empty hides reveal toggle and preserves saved password/TOTP on save
        edit_dlg.password_field.clear_secret()
        assert edit_dlg.password_field.toggle_btn.isVisible() is False
        edit_dlg._on_save()
        assert edit_dlg.form_data is not None
        assert edit_dlg.form_data.password == "TopSecretQuickPw#99"
        assert edit_dlg.form_data.totp_secret == "JBSWY3DPEHPK3PXP"

        edit_dlg.password_field.set_text("BrandNewPassword!123")
        edit_dlg._on_save()
        assert edit_dlg.form_data is not None
        assert edit_dlg.form_data.password == "BrandNewPassword!123"

        # 5. Re-entering Master Password unlocks another 2-minute window cleanly
        QTimer.singleShot(50, lambda: _handle_open_sensitive_dialog(accept_with=master_pw))
        vv.copy_pw_btn.click()
        qtbot.waitUntil(
            lambda: clipboard_port.read_text() == "TopSecretQuickPw#99",
            timeout=5000,
        )
        assert session.requires_sensitive_reauth() is False
    finally:
        window.close()


def test_ui_account_details_protected_edit_trash_and_instant_undo(
    qtbot: QtBot,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Account Details displays metadata/chips; secret edit & trash require key; Undo does not."""
    vault_path = tmp_path / "details_and_trash.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries_svc = EntryService(repo)
    clipboard_svc = ClipboardService(InMemoryClipboardAdapter())
    backup_svc = BackupService(repo, auth, MsOffCryptoExcelExporter())
    settings_svc = SettingsService(tmp_path / "settings.json")
    translator = Translator("vi")
    session_mon = Win32SessionMonitor()

    master_pw = "Amber-Fortress-Harbor-2026!"
    created = auth.create_vault(vault_path, master_pw)
    alpha_entry = entries_svc.create_entry(
        created.session,
        title="Alpha Bank",
        category=EntryCategory.BANKING,
        tags=["finance", "vip"],
        username="alice@bank.vn",
        password="BankPass#2026",
        url="https://bank.vn",
        notes="Primary vault account",
        favorite=True,
        totp_secret="JBSWY3DPEHPK3PXP",
    )
    empty_entry = entries_svc.create_entry(
        created.session,
        title="Empty Optional",
        category=EntryCategory.WEB,
        tags=[],
        username="",
        password="",
        url="",
        notes="",
        favorite=False,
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

    def _select_entry_row(entry_id: str) -> None:
        for row in range(window.vault_view.table.rowCount()):
            cell = window.vault_view.table.item(row, 0)
            if cell is not None and str(cell.data(Qt.ItemDataRole.UserRole)) == entry_id:
                window.vault_view.table.selectRow(row)
                QApplication.processEvents()
                return
        raise AssertionError(f"Entry row {entry_id} not found")

    def _select_sidebar_code(code: str) -> None:
        for row in range(window.vault_view.sidebar_list.count()):
            item = window.vault_view.sidebar_list.item(row)
            if item is not None and str(item.data(Qt.ItemDataRole.UserRole)) == code:
                window.vault_view.sidebar_list.setCurrentRow(row)
                QApplication.processEvents()
                return
        raise AssertionError(f"Sidebar item {code} not found")

    seen_prompts: list[str] = []

    def _handle_sensitive_dialog(*, accept_with: str | None) -> None:
        for top in QApplication.topLevelWidgets():
            if isinstance(top, SensitiveAuthDialog) and top.isVisible():
                seen_prompts.append(top.banner_lbl.text())
                if accept_with is None:
                    top.reject()
                else:
                    top.pw_field.set_text(accept_with)
                    top.verify_btn.click()
                return

    try:
        window.unlock_view.path_edit.setText(str(vault_path))
        window.unlock_view.pw_field.set_text(master_pw)
        window.unlock_view.unlock_btn.click()
        qtbot.waitUntil(lambda: window.stack.currentWidget() is window.vault_view, timeout=5000)
        QApplication.processEvents()

        session = window._session
        assert session is not None
        assert session.unlocked_via_quick_unlock is False
        vv = window.vault_view

        # 1. Verify Account Details UI labels, badges, tags, metadata, and empty placeholders
        _select_entry_row(alpha_entry.entry_id)
        assert vv.detail_user_lbl.text() == translator.t("vault.detail_username_label")
        assert vv.detail_pw_lbl.text() == translator.t("vault.detail_password_label")
        assert vv.detail_url_lbl.text() == translator.t("vault.detail_url_label")
        assert vv.detail_notes_lbl.text() == translator.t("vault.detail_notes_label")
        assert vv.detail_actions_lbl.text() == translator.t("vault.detail_actions_label")
        assert vv.detail_cat_val.text() == translator.t("vault.category.banking")
        assert vv.detail_favorite_badge.isVisible() is True
        assert vv.detail_tags_host.isVisible() is True
        assert [chip.text() for chip in vv._detail_tag_chips] == ["#finance", "#vip"]
        assert vv.detail_meta_card.isVisible() is True
        assert vv.detail_meta_cipher_val.text() == "AES-256-GCM"
        assert "+00:00" not in vv.detail_meta_created_val.text()
        assert vv.detail_meta_pw_updated_val.text().strip() != ""

        _select_entry_row(empty_entry.entry_id)
        assert vv.detail_favorite_badge.isVisible() is False
        assert vv.detail_tags_host.isVisible() is False
        assert vv._detail_tag_chips == []
        assert vv.detail_user_val.text() == ""
        assert vv.detail_user_val.placeholderText() == translator.t("vault.empty_value_placeholder")
        assert vv.detail_pw_field.line_edit.placeholderText() == translator.t(
            "vault.empty_value_placeholder"
        )
        assert vv.detail_notes_val.toPlainText() == ""
        assert vv.detail_notes_val.placeholderText() == translator.t(
            "vault.empty_value_placeholder"
        )

        # 2. Editing non-secret fields succeeds without Master Key re-auth
        _select_entry_row(alpha_entry.entry_id)
        loaded_alpha = entries_svc.get_entry(session, alpha_entry.entry_id)
        seen_prompts.clear()
        edit_dlg = EntryDialog(
            translator,
            clipboard_svc,
            theme_name="dark",
            existing=loaded_alpha,
            verify_action_cb=window.verify_protected_action,
            parent=window,
        )
        qtbot.addWidget(edit_dlg)
        edit_dlg.show()
        QApplication.processEvents()
        edit_dlg.title_edit.setText("Alpha Bank NonSecret")
        edit_dlg._on_save()
        assert seen_prompts == []
        assert edit_dlg.form_data is not None
        assert edit_dlg.form_data.title == "Alpha Bank NonSecret"
        assert edit_dlg.form_data.password == "BankPass#2026"

        # 3. Changing Password or TOTP in EntryDialog requires fresh Master Key verification
        pw_edit_dlg = EntryDialog(
            translator,
            clipboard_svc,
            theme_name="dark",
            existing=loaded_alpha,
            verify_action_cb=window.verify_protected_action,
            parent=window,
        )
        qtbot.addWidget(pw_edit_dlg)
        pw_edit_dlg.show()
        QApplication.processEvents()
        pw_edit_dlg.password_field.set_text("UpdatedSecret#2026!")

        seen_prompts.clear()
        QTimer.singleShot(50, lambda: _handle_sensitive_dialog(accept_with=None))
        pw_edit_dlg._on_save()
        QApplication.processEvents()
        assert seen_prompts == [translator.t("sensitive_auth.prompt_edit_secret")]
        assert pw_edit_dlg.form_data is None
        assert pw_edit_dlg.isVisible() is True
        assert pw_edit_dlg.password_field.text() == "UpdatedSecret#2026!"

        QTimer.singleShot(50, lambda: _handle_sensitive_dialog(accept_with=master_pw))
        pw_edit_dlg._on_save()
        qtbot.waitUntil(lambda: pw_edit_dlg.form_data is not None, timeout=5000)
        assert pw_edit_dlg.form_data is not None
        assert pw_edit_dlg.form_data.password == "UpdatedSecret#2026!"

        totp_edit_dlg = EntryDialog(
            translator,
            clipboard_svc,
            theme_name="dark",
            existing=loaded_alpha,
            verify_action_cb=window.verify_protected_action,
            parent=window,
        )
        qtbot.addWidget(totp_edit_dlg)
        totp_edit_dlg.show()
        QApplication.processEvents()
        totp_edit_dlg.totp_edit.setText("KRSXG5CTMVRXEZLU")
        seen_prompts.clear()
        QTimer.singleShot(50, lambda: _handle_sensitive_dialog(accept_with=master_pw))
        totp_edit_dlg._on_save()
        qtbot.waitUntil(lambda: totp_edit_dlg.form_data is not None, timeout=5000)
        assert seen_prompts == [translator.t("sensitive_auth.prompt_edit_secret")]
        assert totp_edit_dlg.form_data is not None
        assert totp_edit_dlg.form_data.totp_secret == "KRSXG5CTMVRXEZLU"

        # 4. Move to Trash requires key re-auth; Instant Undo restores with ZERO re-auth
        _select_entry_row(alpha_entry.entry_id)
        seen_prompts.clear()
        QTimer.singleShot(50, lambda: _handle_sensitive_dialog(accept_with=None))
        vv.trash_btn.click()
        QApplication.processEvents()
        assert seen_prompts == [translator.t("sensitive_auth.prompt_move_trash")]
        assert len(entries_svc.search_entries(session, "")) == 2
        assert vv.undo_banner.isVisible() is False

        seen_prompts.clear()
        QTimer.singleShot(50, lambda: _handle_sensitive_dialog(accept_with=master_pw))
        vv.trash_btn.click()
        qtbot.waitUntil(lambda: len(entries_svc.search_entries(session, "")) == 1, timeout=5000)
        assert seen_prompts == [translator.t("sensitive_auth.prompt_move_trash")]
        assert vv.undo_banner.isVisible() is True
        assert "Alpha Bank" in vv.undo_lbl.text()

        # Clicking Undo must NOT ask for Master Password and must restore & re-select entry
        seen_prompts.clear()
        vv.undo_btn.click()
        QApplication.processEvents()
        assert seen_prompts == []
        assert len(entries_svc.search_entries(session, "")) == 2
        assert vv.undo_banner.isVisible() is False
        assert entries_svc.get_entry(session, alpha_entry.entry_id).deleted_at is None
        assert vv._selected_entry_id == alpha_entry.entry_id

        # 5. Trash Restore needs ZERO re-auth; Delete Permanently & Empty Trash require key
        for target_id in (alpha_entry.entry_id, empty_entry.entry_id):
            _select_entry_row(target_id)
            assert vv._selected_entry_id == target_id
            assert vv.trash_btn.isVisible() is True
            before_count = len(seen_prompts)
            QTimer.singleShot(50, lambda: _handle_sensitive_dialog(accept_with=master_pw))
            vv.trash_btn.click()
            assert len(seen_prompts) == before_count + 1, f"Dialog not seen for {target_id}"
            assert entries_svc.get_entry(session, target_id).deleted_at is not None, (
                f"Not trashed: {target_id}"
            )

        _select_sidebar_code("trash")
        assert vv.table.rowCount() == 2
        assert vv.empty_trash_btn.isEnabled() is True

        seen_prompts.clear()
        _select_entry_row(alpha_entry.entry_id)
        vv.restore_btn.click()
        QApplication.processEvents()
        assert seen_prompts == []
        assert vv.table.rowCount() == 1
        assert entries_svc.get_entry(session, alpha_entry.entry_id).deleted_at is None

        # Trash Alpha Bank again so 2 entries are in Trash for permanent delete + empty trash checks
        _select_sidebar_code("all")
        _select_entry_row(alpha_entry.entry_id)
        QTimer.singleShot(50, lambda: _handle_sensitive_dialog(accept_with=master_pw))
        vv.trash_btn.click()
        qtbot.waitUntil(
            lambda: entries_svc.get_entry(session, alpha_entry.entry_id).deleted_at is not None,
            timeout=5000,
        )
        _select_sidebar_code("trash")
        assert vv.table.rowCount() == 2

        monkeypatch.setattr(
            QMessageBox,
            "question",
            staticmethod(lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes),
        )

        # Cancel Delete Permanently key check -> kept in Trash
        _select_entry_row(alpha_entry.entry_id)
        seen_prompts.clear()
        QTimer.singleShot(50, lambda: _handle_sensitive_dialog(accept_with=None))
        vv.delete_perm_btn.click()
        QApplication.processEvents()
        assert seen_prompts == [translator.t("sensitive_auth.prompt_delete_perm")]
        assert vv.table.rowCount() == 2

        # Confirm Delete Permanently with Master Password -> removed
        seen_prompts.clear()
        QTimer.singleShot(50, lambda: _handle_sensitive_dialog(accept_with=master_pw))
        vv.delete_perm_btn.click()
        qtbot.waitUntil(lambda: vv.table.rowCount() == 1, timeout=5000)
        assert seen_prompts == [translator.t("sensitive_auth.prompt_delete_perm")]

        # Cancel Empty Trash key check -> kept in Trash
        seen_prompts.clear()
        QTimer.singleShot(50, lambda: _handle_sensitive_dialog(accept_with=None))
        vv.empty_trash_btn.click()
        QApplication.processEvents()
        assert seen_prompts == [translator.t("sensitive_auth.prompt_empty_trash")]
        assert vv.table.rowCount() == 1

        # Confirm Empty Trash with Master Password -> Trash emptied & Undo banner hidden
        seen_prompts.clear()
        QTimer.singleShot(50, lambda: _handle_sensitive_dialog(accept_with=master_pw))
        vv.empty_trash_btn.click()
        qtbot.waitUntil(lambda: vv.table.rowCount() == 0, timeout=5000)
        assert seen_prompts == [translator.t("sensitive_auth.prompt_empty_trash")]
        assert vv.empty_trash_btn.isEnabled() is False
        assert vv.undo_banner.isVisible() is False

        # Lock Vault dismisses any active Undo banner cleanly
        vv._show_undo_banner("fake-id", "Fake Title")
        assert vv.undo_banner.isVisible() is True
        window.lock_vault()
        assert vv.undo_banner.isVisible() is False
    finally:
        window.close()
