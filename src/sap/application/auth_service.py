"""Authentication, vault creation, recovery, key rotation, and lock use cases."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

from sap.application.session_state import UnlockedSession
from sap.core.crypto import (
    DEFAULT_KDF_PARAMS,
    decrypt_entry,
    derive_kek,
    encrypt_entry,
    generate_dek,
    generate_recovery_key,
    generate_salt,
    normalize_recovery_key,
    unwrap_dek,
    wrap_dek,
    zero_bytearray,
)
from sap.core.exceptions import InvalidCredentialsError
from sap.core.interfaces import MemoryWiperPort, VaultRepository
from sap.core.models import (
    CipherAlgorithm,
    KdfParams,
    KeySlot,
    SlotType,
    VaultEntry,
    VaultMeta,
    utc_now_iso,
)
from sap.core.password import validate_master_password_policy


@dataclass(frozen=True, slots=True)
class CreateVaultResult:
    """Result returned after creating a new SAP vault."""

    meta: VaultMeta
    recovery_key: str
    session: UnlockedSession


class AuthService:
    """Coordinates vault creation, unlock, recovery, cipher changes, and lock."""

    def __init__(
        self,
        repository: VaultRepository,
        wiper: MemoryWiperPort | None = None,
    ) -> None:
        self._repo = repository
        self._wiper = wiper

    def _build_wrapped_slot(
        self,
        *,
        secret: str,
        vault_id: str,
        slot_id: str,
        slot_type: SlotType,
        cipher_id: CipherAlgorithm,
        kdf_params: KdfParams,
        dek: bytearray,
        timestamp: str,
    ) -> KeySlot:
        salt = generate_salt()
        kek = derive_kek(secret, salt, kdf_params, wiper=self._wiper)
        try:
            nonce, wrapped_dek = wrap_dek(
                kek,
                dek,
                vault_id=vault_id,
                slot_id=slot_id,
                slot_type=slot_type,
                cipher_id=cipher_id,
            )
        finally:
            zero_bytearray(kek, wiper=self._wiper)
        return KeySlot(
            slot_id=slot_id,
            slot_type=slot_type,
            kdf_id="argon2id",
            kdf_params=kdf_params,
            salt=salt,
            cipher_id=cipher_id,
            nonce=nonce,
            wrapped_dek=wrapped_dek,
            created_at=timestamp,
            updated_at=timestamp,
        )

    def create_vault(
        self,
        path: Path,
        master_password: str,
        *,
        cipher_id: CipherAlgorithm = CipherAlgorithm.AES_256_GCM,
        allow_score_2: bool = False,
        kdf_params: KdfParams = DEFAULT_KDF_PARAMS,
    ) -> CreateVaultResult:
        """Create a new encrypted vault with Master Password and Recovery Key slots."""
        validate_master_password_policy(master_password, allow_score_2=allow_score_2)

        now = utc_now_iso()
        vault_id = str(uuid.uuid4())
        recovery_key = generate_recovery_key()
        normalized_recovery = normalize_recovery_key(recovery_key)
        dek = generate_dek()

        try:
            pw_slot = self._build_wrapped_slot(
                secret=master_password,
                vault_id=vault_id,
                slot_id=str(uuid.uuid4()),
                slot_type=SlotType.PASSWORD,
                cipher_id=cipher_id,
                kdf_params=kdf_params,
                dek=dek,
                timestamp=now,
            )
            rec_slot = self._build_wrapped_slot(
                secret=normalized_recovery,
                vault_id=vault_id,
                slot_id=str(uuid.uuid4()),
                slot_type=SlotType.RECOVERY,
                cipher_id=cipher_id,
                kdf_params=kdf_params,
                dek=dek,
                timestamp=now,
            )
            meta = VaultMeta(
                format_version=1,
                vault_id=vault_id,
                default_cipher_id=cipher_id,
                created_at=now,
                updated_at=now,
            )
            self._repo.create_vault(path, meta, [pw_slot, rec_slot])
        except Exception:
            zero_bytearray(dek, wiper=self._wiper)
            raise

        session = UnlockedSession(
            vault_path=path,
            meta=meta,
            dek=dek,
            entries={},
            wiper=self._wiper,
        )
        return CreateVaultResult(meta=meta, recovery_key=recovery_key, session=session)

    def _unlock_via_slot(
        self,
        path: Path,
        slot_type: SlotType,
        secret: str,
        *,
        requires_password_reset: bool = False,
    ) -> UnlockedSession:
        self._repo.open(path)
        dek: bytearray | None = None
        try:
            meta = self._repo.load_vault_meta()
            slot = self._repo.get_key_slot(slot_type)
            if slot is None:
                raise InvalidCredentialsError(f"Key slot {slot_type.value} not configured")

            kek = derive_kek(secret, slot.salt, slot.kdf_params, wiper=self._wiper)
            try:
                dek = unwrap_dek(
                    kek,
                    nonce=slot.nonce,
                    wrapped_dek=slot.wrapped_dek,
                    vault_id=meta.vault_id,
                    slot_id=slot.slot_id,
                    slot_type=slot.slot_type,
                    cipher_id=slot.cipher_id,
                )
            finally:
                zero_bytearray(kek, wiper=self._wiper)

            entries: dict[str, VaultEntry] = {}
            for record in self._repo.list_entries():
                decrypted = decrypt_entry(dek, meta.vault_id, record)
                entries[decrypted.entry_id] = decrypted

            return UnlockedSession(
                vault_path=path,
                meta=meta,
                dek=dek,
                entries=entries,
                wiper=self._wiper,
                requires_password_reset=requires_password_reset,
            )
        except Exception:
            if dek is not None:
                zero_bytearray(dek, wiper=self._wiper)
            self._repo.close()
            raise

    def unlock_with_password(self, path: Path, master_password: str) -> UnlockedSession:
        """Unlock an existing vault using its Master Password."""
        return self._unlock_via_slot(path, SlotType.PASSWORD, master_password)

    def unlock_with_recovery_key(self, path: Path, raw_recovery_key: str) -> UnlockedSession:
        """Unlock a vault via Recovery Key and flag mandatory Master Password reset."""
        normalized = normalize_recovery_key(raw_recovery_key)
        return self._unlock_via_slot(
            path,
            SlotType.RECOVERY,
            normalized,
            requires_password_reset=True,
        )

    def verify_master_password(self, master_password: str) -> bool:
        """Re-authenticate the Master Password against the active vault's password slot."""
        meta = self._repo.load_vault_meta()
        slot = self._repo.get_key_slot(SlotType.PASSWORD)
        if slot is None:
            return False
        kek = derive_kek(master_password, slot.salt, slot.kdf_params, wiper=self._wiper)
        test_dek: bytearray | None = None
        try:
            test_dek = unwrap_dek(
                kek,
                nonce=slot.nonce,
                wrapped_dek=slot.wrapped_dek,
                vault_id=meta.vault_id,
                slot_id=slot.slot_id,
                slot_type=slot.slot_type,
                cipher_id=slot.cipher_id,
            )
            return True
        except InvalidCredentialsError:
            return False
        finally:
            zero_bytearray(kek, wiper=self._wiper)
            if test_dek is not None:
                zero_bytearray(test_dek, wiper=self._wiper)

    def _apply_password_update(
        self,
        session: UnlockedSession,
        new_password: str,
        *,
        allow_score_2: bool,
        rotate_dek: bool,
    ) -> str | None:
        validate_master_password_policy(new_password, allow_score_2=allow_score_2)
        now = utc_now_iso()
        old_pw_slot = self._repo.get_key_slot(SlotType.PASSWORD)
        pw_slot_id = old_pw_slot.slot_id if old_pw_slot is not None else str(uuid.uuid4())
        kdf_params = old_pw_slot.kdf_params if old_pw_slot is not None else DEFAULT_KDF_PARAMS
        cipher_id = session.meta.default_cipher_id

        if not rotate_dek:
            dek = session.require_dek()
            new_pw_slot = self._build_wrapped_slot(
                secret=new_password,
                vault_id=session.vault_id,
                slot_id=pw_slot_id,
                slot_type=SlotType.PASSWORD,
                cipher_id=cipher_id,
                kdf_params=kdf_params,
                dek=dek,
                timestamp=now,
            )
            self._repo.upsert_key_slot(new_pw_slot)
            self._repo.checkpoint()
            session.requires_password_reset = False
            return None

        old_rec_slot = self._repo.get_key_slot(SlotType.RECOVERY)
        rec_slot_id = old_rec_slot.slot_id if old_rec_slot is not None else str(uuid.uuid4())
        new_recovery_key = generate_recovery_key()
        normalized_recovery = normalize_recovery_key(new_recovery_key)
        new_dek = generate_dek()

        try:
            new_pw_slot = self._build_wrapped_slot(
                secret=new_password,
                vault_id=session.vault_id,
                slot_id=pw_slot_id,
                slot_type=SlotType.PASSWORD,
                cipher_id=cipher_id,
                kdf_params=kdf_params,
                dek=new_dek,
                timestamp=now,
            )
            new_rec_slot = self._build_wrapped_slot(
                secret=normalized_recovery,
                vault_id=session.vault_id,
                slot_id=rec_slot_id,
                slot_type=SlotType.RECOVERY,
                cipher_id=cipher_id,
                kdf_params=kdf_params,
                dek=new_dek,
                timestamp=now,
            )

            reencrypted_records = []
            updated_entries: list[VaultEntry] = []
            for entry in session.list_entries():
                entry.record_version += 1
                entry.cipher_id = cipher_id
                entry.updated_at = now
                reencrypted_records.append(
                    encrypt_entry(new_dek, session.vault_id, entry, cipher_id=cipher_id)
                )
                updated_entries.append(entry)

            self._repo.replace_all_crypto(
                cipher_id,
                now,
                [new_pw_slot, new_rec_slot],
                reencrypted_records,
            )
        except Exception:
            zero_bytearray(new_dek, wiper=self._wiper)
            raise

        session.replace_dek(new_dek)
        for entry in updated_entries:
            session.put_entry(entry)
        session.meta = VaultMeta(
            format_version=session.meta.format_version,
            vault_id=session.vault_id,
            default_cipher_id=cipher_id,
            created_at=session.meta.created_at,
            updated_at=now,
        )
        session.requires_password_reset = False
        return new_recovery_key

    def change_master_password(
        self,
        session: UnlockedSession,
        current_password: str,
        new_password: str,
        *,
        allow_score_2: bool = False,
        rotate_dek: bool = False,
    ) -> str | None:
        """Verify current password and update Master Password (optionally rotating DEK)."""
        session.require_dek()
        if not self.verify_master_password(current_password):
            raise InvalidCredentialsError("Current master password is incorrect")
        return self._apply_password_update(
            session,
            new_password,
            allow_score_2=allow_score_2,
            rotate_dek=rotate_dek,
        )

    def reset_password_after_recovery(
        self,
        session: UnlockedSession,
        new_password: str,
        *,
        allow_score_2: bool = False,
        rotate_dek: bool = False,
    ) -> str | None:
        """Set a new Master Password after unlocking with a Recovery Key."""
        session.require_dek()
        return self._apply_password_update(
            session,
            new_password,
            allow_score_2=allow_score_2,
            rotate_dek=rotate_dek,
        )

    def switch_default_cipher(
        self,
        session: UnlockedSession,
        new_cipher: CipherAlgorithm,
        *,
        reencrypt_all: bool = False,
    ) -> None:
        """Switch vault default cipher (lazy migration or immediate atomic re-encrypt)."""
        dek = session.require_dek()
        now = utc_now_iso()
        if not reencrypt_all:
            self._repo.update_default_cipher(new_cipher, now)
            session.meta = VaultMeta(
                format_version=session.meta.format_version,
                vault_id=session.vault_id,
                default_cipher_id=new_cipher,
                created_at=session.meta.created_at,
                updated_at=now,
            )
            return

        reencrypted_records = []
        updated_entries: list[VaultEntry] = []
        for entry in session.list_entries():
            entry.record_version += 1
            entry.cipher_id = new_cipher
            entry.updated_at = now
            reencrypted_records.append(
                encrypt_entry(dek, session.vault_id, entry, cipher_id=new_cipher)
            )
            updated_entries.append(entry)

        self._repo.replace_all_crypto(
            new_cipher,
            now,
            self._repo.list_key_slots(),
            reencrypted_records,
        )
        for entry in updated_entries:
            session.put_entry(entry)
        session.meta = VaultMeta(
            format_version=session.meta.format_version,
            vault_id=session.vault_id,
            default_cipher_id=new_cipher,
            created_at=session.meta.created_at,
            updated_at=now,
        )

    def lock(self, session: UnlockedSession) -> None:
        """Wipe session DEK/entries from RAM, checkpoint WAL, and close DB."""
        session.lock()
        self._repo.close()
