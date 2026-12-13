"""Security tests ensuring zero plaintext leaks in SQLite Blind Storage `.vault` files."""

from __future__ import annotations

from pathlib import Path

from sap.core.crypto import (
    DEFAULT_KDF_PARAMS,
    derive_kek,
    encrypt_entry,
    generate_dek,
    generate_salt,
    wrap_dek,
)
from sap.core.models import (
    CipherAlgorithm,
    EntryCategory,
    KeySlot,
    SlotType,
    VaultEntry,
    VaultMeta,
)
from sap.infrastructure.database.sqlite_repo import SqliteVaultRepository


def test_blind_storage_has_zero_plaintext_for_100_entries_and_after_delete(
    tmp_path: Path,
) -> None:
    """Raw `.vault` bytes must never contain plaintext fields before or after deletion."""
    vault_path = tmp_path / "blind_audit.vault"
    repo = SqliteVaultRepository()
    vault_id = "vault-blind-audit"
    dek = generate_dek()
    salt = generate_salt()
    kek = derive_kek("SuperStrongMasterPassword!2026", salt, DEFAULT_KDF_PARAMS)
    nonce, wrapped = wrap_dek(
        kek,
        dek,
        vault_id=vault_id,
        slot_id="slot-pw",
        slot_type=SlotType.PASSWORD,
        cipher_id=CipherAlgorithm.AES_256_GCM,
    )
    repo.create_vault(
        vault_path,
        VaultMeta(
            format_version=1,
            vault_id=vault_id,
            default_cipher_id=CipherAlgorithm.AES_256_GCM,
            created_at="2026-12-14T00:00:00Z",
            updated_at="2026-12-14T00:00:00Z",
        ),
        [
            KeySlot(
                slot_id="slot-pw",
                slot_type=SlotType.PASSWORD,
                kdf_id="argon2id",
                kdf_params=DEFAULT_KDF_PARAMS,
                salt=salt,
                cipher_id=CipherAlgorithm.AES_256_GCM,
                nonce=nonce,
                wrapped_dek=wrapped,
                created_at="2026-12-14T00:00:00Z",
                updated_at="2026-12-14T00:00:00Z",
            )
        ],
    )

    secrets_markers: list[bytes] = []
    for idx in range(100):
        title = f"SecretServiceTitle_{idx:03d}"
        username = f"alice_account_{idx:03d}@corp.local"
        password = f"UltraSecretPwd_{idx:03d}_!@#"
        url = f"https://portal-{idx:03d}.internal.example"
        notes = f"PrivateNoteMarker_{idx:03d}"
        secrets_markers.extend(
            [
                title.encode("utf-8"),
                username.encode("utf-8"),
                password.encode("utf-8"),
                url.encode("utf-8"),
                notes.encode("utf-8"),
            ]
        )
        entry = VaultEntry(
            entry_id=f"entry-{idx:03d}",
            title=title,
            category=EntryCategory.BANKING if idx % 2 == 0 else EntryCategory.WORK,
            tags=[f"tag_{idx:03d}"],
            username=username,
            password=password,
            url=url,
            notes=notes,
            cipher_id=(
                CipherAlgorithm.AES_256_GCM if idx % 2 == 0 else CipherAlgorithm.CHACHA20_POLY1305
            ),
        )
        repo.upsert_entry(encrypt_entry(dek, vault_id, entry))

    repo.checkpoint()
    repo.close()

    raw_bytes = vault_path.read_bytes()
    for marker in secrets_markers:
        assert marker not in raw_bytes

    # Permanently delete all 100 entries and verify secure_delete=ON overwrites freed pages
    repo.open(vault_path)
    for idx in range(100):
        repo.delete_entry_permanent(f"entry-{idx:03d}")
    repo.checkpoint()
    repo.close()

    after_delete_bytes = vault_path.read_bytes()
    for marker in secrets_markers:
        assert marker not in after_delete_bytes


def test_blind_storage_encrypts_custom_category_names(tmp_path: Path) -> None:
    """Custom category strings must live strictly inside encrypted_blob, never plaintext SQLite."""
    vault_path = tmp_path / "blind_custom_cat.vault"
    repo = SqliteVaultRepository()
    vault_id = "vault-custom-cat"
    dek = generate_dek()
    salt = generate_salt()
    kek = derive_kek("StrongCustomCategoryPass!2026", salt, DEFAULT_KDF_PARAMS)
    nonce, wrapped = wrap_dek(
        kek,
        dek,
        vault_id=vault_id,
        slot_id="slot-pw",
        slot_type=SlotType.PASSWORD,
        cipher_id=CipherAlgorithm.AES_256_GCM,
    )
    repo.create_vault(
        vault_path,
        VaultMeta(
            format_version=1,
            vault_id=vault_id,
            default_cipher_id=CipherAlgorithm.AES_256_GCM,
            created_at="2026-12-14T00:00:00Z",
            updated_at="2026-12-14T00:00:00Z",
        ),
        [
            KeySlot(
                slot_id="slot-pw",
                slot_type=SlotType.PASSWORD,
                kdf_id="argon2id",
                kdf_params=DEFAULT_KDF_PARAMS,
                salt=salt,
                cipher_id=CipherAlgorithm.AES_256_GCM,
                nonce=nonce,
                wrapped_dek=wrapped,
                created_at="2026-12-14T00:00:00Z",
                updated_at="2026-12-14T00:00:00Z",
            )
        ],
    )

    custom_cat = "UltraSecretOffshoreWalletCategory99"
    repo.upsert_entry(
        encrypt_entry(
            dek,
            vault_id,
            VaultEntry(
                entry_id="custom-entry-1",
                title="Hardware Ledger",
                category=custom_cat,
                password="SecretSeedPhrase!2026",
            ),
        )
    )
    repo.checkpoint()
    repo.close()

    assert custom_cat.encode("utf-8") not in vault_path.read_bytes()

    repo.open(vault_path)
    repo.delete_entry_permanent("custom-entry-1")
    repo.checkpoint()
    repo.close()

    assert custom_cat.encode("utf-8") not in vault_path.read_bytes()
