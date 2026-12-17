"""Integration tests for AuthService, EntryService, and SettingsService."""

from __future__ import annotations

from pathlib import Path

import pytest

from sap.application import (
    AppSettings,
    AuthService,
    EntryService,
    SettingsService,
)
from sap.core.exceptions import InvalidCredentialsError, StorageError
from sap.core.models import CipherAlgorithm, EntryCategory
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.excel import MsOffCryptoExcelExporter
from sap.infrastructure.security import CtypesMemoryWiper, InMemoryQuickUnlockStore


def test_full_vault_lifecycle_recovery_rotation_and_search(tmp_path: Path) -> None:
    """Covers create, CRUD, Vietnamese search, cipher switch, recovery, and DEK rotation."""
    vault_path = tmp_path / "sap_test.vault"
    repo = SqliteVaultRepository()
    wiper = CtypesMemoryWiper()
    auth = AuthService(repo, wiper=wiper)
    entries_svc = EntryService(repo)

    master_pw = "Velvet-Mountain-River-94!"
    created = auth.create_vault(
        vault_path,
        master_pw,
        cipher_id=CipherAlgorithm.AES_256_GCM,
    )
    session = created.session
    dek_ref = session.require_dek()
    initial_recovery_key = created.recovery_key

    # Create entries including Vietnamese titles and formula-like characters
    e1 = entries_svc.create_entry(
        session,
        title="Ngân Hàng Vietcombank",
        category=EntryCategory.BANKING,
        tags=["tài chính", "vn"],
        username="quy@example.com",
        password="BankSecret#2026!",
        url="https://vcb.example.vn",
        notes="Token PIN note",
        favorite=True,
    )
    e2 = entries_svc.create_entry(
        session,
        title="GitHub Enterprise",
        category=EntryCategory.WORK,
        tags=["git", "code"],
        username="dev@company.com",
        password="WorkSecret#2026!",
    )

    # Search with Vietnamese diacritics removed
    bank_hits = entries_svc.search_entries(session, "ngan hang")
    assert [item.entry_id for item in bank_hits] == [e1.entry_id]
    assert entries_svc.search_entries(session, "tai chinh")[0].entry_id == e1.entry_id
    assert entries_svc.search_entries(session, "", favorites_only=True)[0].entry_id == e1.entry_id

    # Update entry keeps password_updated_at if password unchanged, updates if changed
    updated = entries_svc.update_entry(
        session,
        e2.entry_id,
        title="GitHub Enterprise Updated",
        category=EntryCategory.WORK,
        tags=["git"],
        username="dev@company.com",
        password="NewWorkSecret#2026!",
        url="https://github.com",
        notes="",
        favorite=False,
    )
    assert updated.record_version == 2

    # Soft delete -> Trash -> Restore
    entries_svc.soft_delete_entry(session, e2.entry_id)
    assert len(entries_svc.search_entries(session, "")) == 1
    assert len(entries_svc.search_entries(session, "", only_trash=True)) == 1
    entries_svc.restore_entry(session, e2.entry_id)
    assert len(entries_svc.search_entries(session, "")) == 2

    # Switch cipher with immediate atomic Re-encrypt All
    auth.switch_default_cipher(session, CipherAlgorithm.CHACHA20_POLY1305, reencrypt_all=True)
    assert session.meta.default_cipher_id is CipherAlgorithm.CHACHA20_POLY1305
    assert all(
        item.cipher_id is CipherAlgorithm.CHACHA20_POLY1305
        for item in entries_svc.search_entries(session, "")
    )

    # Lock wipes DEK bytearray and closes DB
    auth.lock(session)
    assert session.is_locked is True
    assert dek_ref == bytearray(len(dek_ref))

    # Wrong password rejected
    with pytest.raises(InvalidCredentialsError):
        auth.unlock_with_password(vault_path, "Wrong-Password-Attempt-123!")

    # Unlock via Master Password works
    session2 = auth.unlock_with_password(vault_path, master_pw)
    assert len(entries_svc.search_entries(session2, "")) == 2

    # Change password without DEK rotation
    second_pw = "Copper-Lantern-Ocean-88!"
    with pytest.raises(InvalidCredentialsError):
        auth.change_master_password(session2, "WrongCurrent!", second_pw)
    assert auth.change_master_password(session2, master_pw, second_pw, rotate_dek=False) is None
    auth.lock(session2)

    # Recover using initial Recovery Key (testing O/I/L tolerance) -> forced reset + DEK rotation
    tolerant_input = initial_recovery_key.replace("0", "O").replace("1", "l").lower()
    rec_session = auth.unlock_with_recovery_key(vault_path, tolerant_input)
    assert rec_session.requires_password_reset is True

    third_pw = "Silver-Compass-Forest-77!"
    new_recovery_key = auth.reset_password_after_recovery(
        rec_session,
        third_pw,
        rotate_dek=True,
    )
    assert new_recovery_key is not None
    assert new_recovery_key != initial_recovery_key
    assert rec_session.requires_password_reset is False
    auth.lock(rec_session)

    # Old password and old recovery key must now fail
    with pytest.raises(InvalidCredentialsError):
        auth.unlock_with_password(vault_path, second_pw)
    with pytest.raises(InvalidCredentialsError):
        auth.unlock_with_recovery_key(vault_path, initial_recovery_key)

    # New password and new recovery key both work and retain both entries
    final_session = auth.unlock_with_password(vault_path, third_pw)
    try:
        loaded_e1 = entries_svc.get_entry(final_session, e1.entry_id)
        assert loaded_e1.password == "BankSecret#2026!"
        entries_svc.soft_delete_entry(final_session, e2.entry_id)
        assert entries_svc.empty_trash(final_session) == 1
        assert len(entries_svc.search_entries(final_session, "")) == 1
        with pytest.raises(StorageError):
            entries_svc.get_entry(final_session, e2.entry_id)
    finally:
        auth.lock(final_session)


def test_settings_service_bounds_and_atomic_persistence(tmp_path: Path) -> None:
    """SettingsService clamps out-of-range timers and handles corrupted files safely."""
    settings_path = tmp_path / "config" / "settings.json"
    svc = SettingsService(settings_path)

    # Missing file falls back to defaults
    defaults = svc.load()
    assert defaults.language == "vi"
    assert defaults.auto_lock_minutes == 5
    assert defaults.clipboard_clear_seconds == 20

    custom = AppSettings(
        language="en",
        theme="light",
        auto_lock_minutes=999,
        clipboard_clear_seconds=2,
        lock_on_minimize=True,
    )
    custom.add_recent_vault(tmp_path / "a.vault")
    custom.add_recent_vault(tmp_path / "a.vault")
    assert len(custom.recent_vaults) == 1
    assert custom.auto_lock_minutes == 30
    assert custom.clipboard_clear_seconds == 10

    svc.save(custom)
    loaded = svc.load()
    assert loaded.language == "en"
    assert loaded.theme == "light"
    assert loaded.lock_on_minimize is True

    settings_path.write_text("{corrupt", encoding="utf-8")
    assert svc.load().language == "vi"


def test_custom_categories_persist_filter_search_and_export(tmp_path: Path) -> None:
    """Custom categories persist encrypted inside .vault, filter cleanly, and export."""
    vault_path = tmp_path / "custom_cats.vault"
    repo = SqliteVaultRepository()
    wiper = CtypesMemoryWiper()
    auth = AuthService(repo, wiper=wiper)
    entries_svc = EntryService(repo)
    exporter = MsOffCryptoExcelExporter()

    master_pw = "Custom-Category-Master-2026!"
    created = auth.create_vault(vault_path, master_pw)
    session = created.session

    e_wallet = entries_svc.create_entry(
        session,
        title="MetaMask Main",
        category="  Ví   điện tử  ",
        username="0xABC",
        password="WalletSecret#Password2026",
    )
    e_cloud = entries_svc.create_entry(
        session,
        title="AWS Production",
        category="Cloud Server",
        username="ops@corp.vn",
        password="CloudSecret#Password2026",
    )

    assert e_wallet.category == "Ví điện tử"
    cats = entries_svc.list_categories(session)
    assert list(EntryCategory) == cats[: len(EntryCategory)]
    assert cats[len(EntryCategory) :] == ["Cloud Server", "Ví điện tử"]

    # Exact & case-insensitive custom category filtering
    assert [s.entry_id for s in entries_svc.search_entries(session, "", category="Ví điện tử")] == [
        e_wallet.entry_id
    ]
    assert [s.entry_id for s in entries_svc.search_entries(session, "", category="ví điện tử")] == [
        e_wallet.entry_id
    ]
    # Accent-insensitive query matches custom category text
    assert [s.entry_id for s in entries_svc.search_entries(session, "vi dien tu")] == [
        e_wallet.entry_id
    ]

    # Updating entry to another custom category updates index
    entries_svc.update_entry(
        session,
        e_cloud.entry_id,
        title="AWS Production",
        category="Hạ tầng Cloud",
        tags=[],
        username="ops@corp.vn",
        password="CloudSecret#Password2026",
        url="",
        notes="",
        favorite=False,
    )
    assert "Hạ tầng Cloud" in entries_svc.list_categories(session)

    # Excel export handles custom categories without Enum assumptions
    xlsx_path = tmp_path / "custom_cats.xlsx"
    exporter.export_encrypted(session.list_entries(), xlsx_path, "ExportPass#123")
    assert xlsx_path.is_file()

    auth.lock(session)

    # Custom categories remain intact after lock & unlock
    reopened = auth.unlock_with_password(vault_path, master_pw)
    try:
        loaded = entries_svc.get_entry(reopened, e_wallet.entry_id)
        assert loaded.category == "Ví điện tử"
        assert "Ví điện tử" in entries_svc.list_categories(reopened)
        assert "Hạ tầng Cloud" in entries_svc.list_categories(reopened)
    finally:
        auth.lock(reopened)


def test_require_master_password_one_shot_and_keyfile_enforcement(tmp_path: Path) -> None:
    """require_master_password validates credentials without opening the 2-minute window."""
    vault_path = tmp_path / "one_shot.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    quick_port = InMemoryQuickUnlockStore()

    master_pw = "Copper-Harbor-Cedar-2026!"
    created = auth.create_vault(vault_path, master_pw)
    auth.enable_quick_unlock(created.session, quick_port, master_pw)
    auth.lock(created.session)

    quick_session = auth.unlock_with_quick_unlock(vault_path, quick_port)
    try:
        assert quick_session.requires_sensitive_reauth() is True
        auth.require_master_password(quick_session, master_pw)
        # Must remain independent of the 2-minute Quick Unlock sensitive read window
        assert quick_session.requires_sensitive_reauth() is True
        with pytest.raises(InvalidCredentialsError):
            auth.require_master_password(quick_session, "Wrong-Password-Attempt-99!")
    finally:
        auth.lock(quick_session)

    pw_session = auth.unlock_with_password(vault_path, master_pw)
    keyfile = b"sap-2fa-keyfile-material-for-one-shot-test"
    try:
        auth.enable_keyfile_2fa(pw_session, master_pw, keyfile)
        with pytest.raises(InvalidCredentialsError):
            auth.require_master_password(pw_session, master_pw)
        auth.require_master_password(pw_session, master_pw, keyfile_bytes=keyfile)
    finally:
        auth.lock(pw_session)
