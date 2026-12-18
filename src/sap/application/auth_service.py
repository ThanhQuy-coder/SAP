"""Authentication, vault creation, recovery, Keyfile 2FA, key rotation, and lock use cases."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from sap.application.session_state import UnlockedSession
from sap.core.crypto import (
    DEFAULT_KDF_PARAMS,
    AeadCipher,
    build_aead_cipher,
    combine_password_and_keyfile,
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
from sap.core.exceptions import CryptoError, InvalidCredentialsError
from sap.core.interfaces import (
    FaceQuickUnlockPort,
    LivenessFrame,
    MemoryWiperPort,
    QuickUnlockPort,
    VaultRepository,
)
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
    """Coordinates vault creation, unlock, Keyfile 2FA, recovery, cipher changes, and lock."""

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
        secret: str | bytes | bytearray,
        vault_id: str,
        slot_id: str,
        slot_type: SlotType,
        cipher_id: CipherAlgorithm,
        kdf_params: KdfParams,
        dek: bytearray,
        timestamp: str,
    ) -> KeySlot:
        if (
            kdf_params.memory_cost < DEFAULT_KDF_PARAMS.memory_cost
            or kdf_params.time_cost < DEFAULT_KDF_PARAMS.time_cost
            or kdf_params.parallelism < DEFAULT_KDF_PARAMS.parallelism
        ):
            raise CryptoError("Key slot KDF parameters cannot be weaker than baseline")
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

    def _unlock_from_open_repo(
        self,
        path: Path,
        slot_type: SlotType,
        secret: str | bytes | bytearray,
        *,
        requires_password_reset: bool = False,
        unlocked_via_quick_unlock: bool = False,
    ) -> UnlockedSession:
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
            aead_cache: dict[CipherAlgorithm, AeadCipher] = {}
            try:
                for record in self._repo.list_entries():
                    cipher = aead_cache.get(record.cipher_id)
                    if cipher is None:
                        cipher = build_aead_cipher(record.cipher_id, dek)
                        aead_cache[record.cipher_id] = cipher
                    decrypted = decrypt_entry(dek, meta.vault_id, record, aead=cipher)
                    entries[decrypted.entry_id] = decrypted
            finally:
                aead_cache.clear()

            return UnlockedSession(
                vault_path=path,
                meta=meta,
                dek=dek,
                entries=entries,
                wiper=self._wiper,
                requires_password_reset=requires_password_reset,
                unlocked_via_quick_unlock=unlocked_via_quick_unlock,
            )
        except Exception:
            if dek is not None:
                zero_bytearray(dek, wiper=self._wiper)
            self._repo.close()
            raise

    def is_keyfile_enabled(self) -> bool:
        """Return True if the currently open vault requires Keyfile 2FA."""
        return self._repo.get_key_slot(SlotType.KEYFILE) is not None

    def unlock_with_password(
        self,
        path: Path,
        master_password: str,
        *,
        keyfile_bytes: bytes | None = None,
    ) -> UnlockedSession:
        """Unlock an existing vault using Master Password (and Keyfile if 2FA is active)."""
        self._repo.open(path)
        keyfile_slot = self._repo.get_key_slot(SlotType.KEYFILE)
        if keyfile_slot is not None:
            if keyfile_bytes is None:
                self._repo.close()
                raise InvalidCredentialsError("Keyfile 2FA is required to unlock this vault")
            composite = combine_password_and_keyfile(master_password, keyfile_bytes)
            try:
                return self._unlock_from_open_repo(path, SlotType.KEYFILE, composite)
            finally:
                zero_bytearray(composite, wiper=self._wiper)
        return self._unlock_from_open_repo(path, SlotType.PASSWORD, master_password)

    def unlock_with_recovery_key(self, path: Path, raw_recovery_key: str) -> UnlockedSession:
        """Unlock a vault via Recovery Key and flag mandatory Master Password reset."""
        normalized = normalize_recovery_key(raw_recovery_key)
        self._repo.open(path)
        return self._unlock_from_open_repo(
            path,
            SlotType.RECOVERY,
            normalized,
            requires_password_reset=True,
        )

    def has_quick_unlock_slot(self) -> bool:
        """Return True if the open vault defines a quick_unlock key slot."""
        return self._repo.get_key_slot(SlotType.QUICK_UNLOCK) is not None

    def is_quick_unlock_available(self, path: Path, quick_port: QuickUnlockPort) -> bool:
        """Return True if ``path`` has both a quick_unlock slot and local DPAPI secret."""
        if not quick_port.is_available():
            return False
        info = self._repo.inspect_quick_unlock_meta(path)
        if info is None:
            return False
        vault_id, has_slot = info
        return has_slot and quick_port.has_secret(vault_id)

    def enable_quick_unlock(
        self,
        session: UnlockedSession,
        quick_port: QuickUnlockPort,
        master_password: str,
        *,
        keyfile_bytes: bytes | None = None,
    ) -> None:
        """Verify Master Password, protect random secret via DPAPI, and add QUICK_UNLOCK slot."""
        dek = session.require_dek()
        if not quick_port.is_available():
            raise InvalidCredentialsError("Quick Unlock is not available on this OS")
        if not self.verify_master_password(master_password, keyfile_bytes=keyfile_bytes):
            raise InvalidCredentialsError("Master Password verification failed")

        now = utc_now_iso()
        old_slot = self._repo.get_key_slot(SlotType.QUICK_UNLOCK)
        slot_id = old_slot.slot_id if old_slot is not None else str(uuid.uuid4())
        quick_secret = bytearray(secrets.token_bytes(32))
        try:
            slot = self._build_wrapped_slot(
                secret=quick_secret,
                vault_id=session.vault_id,
                slot_id=slot_id,
                slot_type=SlotType.QUICK_UNLOCK,
                cipher_id=session.meta.default_cipher_id,
                kdf_params=DEFAULT_KDF_PARAMS,
                dek=dek,
                timestamp=now,
            )
            self._repo.upsert_key_slot(slot)
            self._repo.checkpoint()
            try:
                quick_port.protect_secret(session.vault_id, quick_secret)
            except Exception:
                self._repo.delete_key_slot(SlotType.QUICK_UNLOCK)
                self._repo.checkpoint()
                raise
        finally:
            zero_bytearray(quick_secret, wiper=self._wiper)

    def disable_quick_unlock(
        self,
        session: UnlockedSession,
        quick_port: QuickUnlockPort,
    ) -> None:
        """Remove QUICK_UNLOCK slot from the vault and delete local DPAPI blob."""
        session.require_dek()
        self._repo.delete_key_slot(SlotType.QUICK_UNLOCK)
        self._repo.checkpoint()
        quick_port.delete_secret(session.vault_id)

    def unlock_with_quick_unlock(
        self,
        path: Path,
        quick_port: QuickUnlockPort,
        *,
        face_gate: tuple[FaceQuickUnlockPort, Sequence[float], Sequence[LivenessFrame]]
        | None = None,
    ) -> UnlockedSession:
        """Unlock a vault using DPAPI Quick Unlock (optionally gated by Face Liveness)."""
        if face_gate is not None:
            face_plugin, enrolled_embedding, frames = face_gate
            result = face_plugin.verify_frames(enrolled_embedding, frames)
            if not (result.liveness_passed and result.matched):
                raise InvalidCredentialsError(f"Face verification failed: {result.reason}")

        self._repo.open(path)
        quick_secret: bytearray | None = None
        try:
            meta = self._repo.load_vault_meta()
            quick_secret = quick_port.unprotect_secret(meta.vault_id)
            return self._unlock_from_open_repo(
                path,
                SlotType.QUICK_UNLOCK,
                quick_secret,
                unlocked_via_quick_unlock=True,
            )
        except Exception:
            self._repo.close()
            raise
        finally:
            if quick_secret is not None:
                zero_bytearray(quick_secret, wiper=self._wiper)

    def verify_master_password(
        self,
        master_password: str,
        *,
        keyfile_bytes: bytes | None = None,
    ) -> bool:
        """Re-authenticate Master Password (and Keyfile if enabled) on the active vault."""
        meta = self._repo.load_vault_meta()
        keyfile_slot = self._repo.get_key_slot(SlotType.KEYFILE)
        if keyfile_slot is not None:
            if keyfile_bytes is None:
                return False
            slot = keyfile_slot
            secret_buf: str | bytearray = combine_password_and_keyfile(
                master_password,
                keyfile_bytes,
            )
        else:
            pw_slot = self._repo.get_key_slot(SlotType.PASSWORD)
            if pw_slot is None:
                return False
            slot = pw_slot
            secret_buf = master_password

        kek: bytearray | None = None
        test_dek: bytearray | None = None
        try:
            kek = derive_kek(secret_buf, slot.salt, slot.kdf_params, wiper=self._wiper)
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
            if isinstance(secret_buf, bytearray):
                zero_bytearray(secret_buf, wiper=self._wiper)
            if kek is not None:
                zero_bytearray(kek, wiper=self._wiper)
            if test_dek is not None:
                zero_bytearray(test_dek, wiper=self._wiper)

    def reauthenticate_sensitive_session(
        self,
        session: UnlockedSession,
        master_password: str,
        *,
        keyfile_bytes: bytes | None = None,
    ) -> None:
        """Verify Master Password (and Keyfile if enabled) and grant the 2-minute access window."""
        session.require_dek()
        if not self.verify_master_password(master_password, keyfile_bytes=keyfile_bytes):
            raise InvalidCredentialsError("Master Password verification failed")
        session.mark_sensitive_reauthenticated()

    def require_master_password(
        self,
        session: UnlockedSession,
        master_password: str,
        *,
        keyfile_bytes: bytes | None = None,
    ) -> None:
        """Verify Master Password (and Keyfile if enabled) for a one-shot protected action."""
        session.require_dek()
        if not self.verify_master_password(master_password, keyfile_bytes=keyfile_bytes):
            raise InvalidCredentialsError("Master Password verification failed")

    def enable_keyfile_2fa(
        self,
        session: UnlockedSession,
        master_password: str,
        keyfile_bytes: bytes,
    ) -> None:
        """Enable cryptographic Keyfile 2FA by binding DEK to password + SHA-256(keyfile)."""
        dek = session.require_dek()
        if self.is_keyfile_enabled():
            raise InvalidCredentialsError("Keyfile 2FA is already enabled")
        if not self.verify_master_password(master_password):
            raise InvalidCredentialsError("Current master password is incorrect")

        now = utc_now_iso()
        old_pw_slot = self._repo.get_key_slot(SlotType.PASSWORD)
        pw_slot_id = old_pw_slot.slot_id if old_pw_slot is not None else str(uuid.uuid4())
        kdf_params = old_pw_slot.kdf_params if old_pw_slot is not None else DEFAULT_KDF_PARAMS
        cipher_id = session.meta.default_cipher_id

        composite = combine_password_and_keyfile(master_password, keyfile_bytes)
        dummy_secret = bytearray(secrets.token_bytes(32))
        dummy_dek = bytearray(secrets.token_bytes(32))
        try:
            kf_slot = self._build_wrapped_slot(
                secret=composite,
                vault_id=session.vault_id,
                slot_id=str(uuid.uuid4()),
                slot_type=SlotType.KEYFILE,
                cipher_id=cipher_id,
                kdf_params=kdf_params,
                dek=dek,
                timestamp=now,
            )
            # Invalidate password-only unwrapping while keeping schema valid
            sentinel_pw_slot = self._build_wrapped_slot(
                secret=dummy_secret,
                vault_id=session.vault_id,
                slot_id=pw_slot_id,
                slot_type=SlotType.PASSWORD,
                cipher_id=cipher_id,
                kdf_params=kdf_params,
                dek=dummy_dek,
                timestamp=now,
            )
        finally:
            zero_bytearray(composite, wiper=self._wiper)
            zero_bytearray(dummy_secret, wiper=self._wiper)
            zero_bytearray(dummy_dek, wiper=self._wiper)

        self._repo.upsert_key_slot(sentinel_pw_slot)
        self._repo.upsert_key_slot(kf_slot)
        self._repo.checkpoint()

    def disable_keyfile_2fa(
        self,
        session: UnlockedSession,
        master_password: str,
        keyfile_bytes: bytes,
    ) -> None:
        """Verify Keyfile 2FA and restore standalone Master Password unwrapping."""
        dek = session.require_dek()
        if not self.is_keyfile_enabled():
            return
        if not self.verify_master_password(master_password, keyfile_bytes=keyfile_bytes):
            raise InvalidCredentialsError("Master password or keyfile verification failed")

        now = utc_now_iso()
        old_pw_slot = self._repo.get_key_slot(SlotType.PASSWORD)
        pw_slot_id = old_pw_slot.slot_id if old_pw_slot is not None else str(uuid.uuid4())
        kdf_params = old_pw_slot.kdf_params if old_pw_slot is not None else DEFAULT_KDF_PARAMS
        cipher_id = session.meta.default_cipher_id

        pw_slot = self._build_wrapped_slot(
            secret=master_password,
            vault_id=session.vault_id,
            slot_id=pw_slot_id,
            slot_type=SlotType.PASSWORD,
            cipher_id=cipher_id,
            kdf_params=kdf_params,
            dek=dek,
            timestamp=now,
        )
        self._repo.upsert_key_slot(pw_slot)
        self._repo.delete_key_slot(SlotType.KEYFILE)
        self._repo.checkpoint()

    def _apply_password_update(
        self,
        session: UnlockedSession,
        new_password: str,
        *,
        allow_score_2: bool,
        rotate_dek: bool,
        keyfile_bytes: bytes | None = None,
        clear_keyfile_on_recovery: bool = False,
        quick_port: QuickUnlockPort | None = None,
    ) -> str | None:
        validate_master_password_policy(new_password, allow_score_2=allow_score_2)
        now = utc_now_iso()
        old_pw_slot = self._repo.get_key_slot(SlotType.PASSWORD)
        pw_slot_id = old_pw_slot.slot_id if old_pw_slot is not None else str(uuid.uuid4())
        kdf_params = old_pw_slot.kdf_params if old_pw_slot is not None else DEFAULT_KDF_PARAMS
        cipher_id = session.meta.default_cipher_id

        keyfile_active = self.is_keyfile_enabled() and not clear_keyfile_on_recovery
        if keyfile_active and keyfile_bytes is None:
            raise InvalidCredentialsError("Keyfile 2FA is active; keyfile bytes are required")

        if not rotate_dek:
            dek = session.require_dek()
            if keyfile_active and keyfile_bytes is not None:
                old_kf = self._repo.get_key_slot(SlotType.KEYFILE)
                kf_slot_id = old_kf.slot_id if old_kf is not None else str(uuid.uuid4())
                composite = combine_password_and_keyfile(new_password, keyfile_bytes)
                try:
                    updated_slot = self._build_wrapped_slot(
                        secret=composite,
                        vault_id=session.vault_id,
                        slot_id=kf_slot_id,
                        slot_type=SlotType.KEYFILE,
                        cipher_id=cipher_id,
                        kdf_params=kdf_params,
                        dek=dek,
                        timestamp=now,
                    )
                finally:
                    zero_bytearray(composite, wiper=self._wiper)
                self._repo.upsert_key_slot(updated_slot)
            else:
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
            if clear_keyfile_on_recovery:
                if self.is_keyfile_enabled():
                    self._repo.delete_key_slot(SlotType.KEYFILE)
                if self.has_quick_unlock_slot():
                    self._repo.delete_key_slot(SlotType.QUICK_UNLOCK)
                if quick_port is not None:
                    quick_port.delete_secret(session.vault_id)
            self._repo.checkpoint()
            session.requires_password_reset = False
            session.invalidate_sensitive_reauth()
            return None

        old_rec_slot = self._repo.get_key_slot(SlotType.RECOVERY)
        rec_slot_id = old_rec_slot.slot_id if old_rec_slot is not None else str(uuid.uuid4())
        new_recovery_key = generate_recovery_key()
        normalized_recovery = normalize_recovery_key(new_recovery_key)
        new_dek = generate_dek()

        try:
            slots_to_save: list[KeySlot] = []
            if keyfile_active and keyfile_bytes is not None:
                old_kf = self._repo.get_key_slot(SlotType.KEYFILE)
                kf_slot_id = old_kf.slot_id if old_kf is not None else str(uuid.uuid4())
                composite = combine_password_and_keyfile(new_password, keyfile_bytes)
                dummy_secret = bytearray(secrets.token_bytes(32))
                dummy_dek = bytearray(secrets.token_bytes(32))
                try:
                    slots_to_save.append(
                        self._build_wrapped_slot(
                            secret=dummy_secret,
                            vault_id=session.vault_id,
                            slot_id=pw_slot_id,
                            slot_type=SlotType.PASSWORD,
                            cipher_id=cipher_id,
                            kdf_params=kdf_params,
                            dek=dummy_dek,
                            timestamp=now,
                        )
                    )
                    slots_to_save.append(
                        self._build_wrapped_slot(
                            secret=composite,
                            vault_id=session.vault_id,
                            slot_id=kf_slot_id,
                            slot_type=SlotType.KEYFILE,
                            cipher_id=cipher_id,
                            kdf_params=kdf_params,
                            dek=new_dek,
                            timestamp=now,
                        )
                    )
                finally:
                    zero_bytearray(composite, wiper=self._wiper)
                    zero_bytearray(dummy_secret, wiper=self._wiper)
                    zero_bytearray(dummy_dek, wiper=self._wiper)
            else:
                slots_to_save.append(
                    self._build_wrapped_slot(
                        secret=new_password,
                        vault_id=session.vault_id,
                        slot_id=pw_slot_id,
                        slot_type=SlotType.PASSWORD,
                        cipher_id=cipher_id,
                        kdf_params=kdf_params,
                        dek=new_dek,
                        timestamp=now,
                    )
                )

            slots_to_save.append(
                self._build_wrapped_slot(
                    secret=normalized_recovery,
                    vault_id=session.vault_id,
                    slot_id=rec_slot_id,
                    slot_type=SlotType.RECOVERY,
                    cipher_id=cipher_id,
                    kdf_params=kdf_params,
                    dek=new_dek,
                    timestamp=now,
                )
            )

            reencrypted_records = []
            updated_entries: list[VaultEntry] = []
            batch_aead = build_aead_cipher(cipher_id, new_dek)
            for entry in session.list_entries():
                cloned = replace(
                    entry,
                    record_version=entry.record_version + 1,
                    cipher_id=cipher_id,
                    updated_at=now,
                )
                reencrypted_records.append(
                    encrypt_entry(
                        new_dek,
                        session.vault_id,
                        cloned,
                        cipher_id=cipher_id,
                        aead=batch_aead,
                    )
                )
                updated_entries.append(cloned)

            slots_to_delete: list[SlotType] = []
            if clear_keyfile_on_recovery and self.is_keyfile_enabled():
                slots_to_delete.append(SlotType.KEYFILE)
            if self.has_quick_unlock_slot():
                slots_to_delete.append(SlotType.QUICK_UNLOCK)

            self._repo.replace_all_crypto(
                cipher_id,
                now,
                slots_to_save,
                reencrypted_records,
                delete_slot_types=slots_to_delete,
            )
            if quick_port is not None:
                quick_port.delete_secret(session.vault_id)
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
        session.invalidate_sensitive_reauth()
        return new_recovery_key

    def change_master_password(
        self,
        session: UnlockedSession,
        current_password: str,
        new_password: str,
        *,
        allow_score_2: bool = False,
        rotate_dek: bool = False,
        keyfile_bytes: bytes | None = None,
        quick_port: QuickUnlockPort | None = None,
    ) -> str | None:
        """Verify current credentials and update Master Password."""
        session.require_dek()
        if not self.verify_master_password(current_password, keyfile_bytes=keyfile_bytes):
            raise InvalidCredentialsError("Current master password is incorrect")
        return self._apply_password_update(
            session,
            new_password,
            allow_score_2=allow_score_2,
            rotate_dek=rotate_dek,
            keyfile_bytes=keyfile_bytes,
            quick_port=quick_port,
        )

    def reset_password_after_recovery(
        self,
        session: UnlockedSession,
        new_password: str,
        *,
        allow_score_2: bool = False,
        rotate_dek: bool = False,
        quick_port: QuickUnlockPort | None = None,
    ) -> str | None:
        """Set a new Master Password after unlocking with a Recovery Key."""
        session.require_dek()
        return self._apply_password_update(
            session,
            new_password,
            allow_score_2=allow_score_2,
            rotate_dek=rotate_dek,
            clear_keyfile_on_recovery=True,
            quick_port=quick_port,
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
        batch_aead = build_aead_cipher(new_cipher, dek)
        for entry in session.list_entries():
            cloned = replace(
                entry,
                record_version=entry.record_version + 1,
                cipher_id=new_cipher,
                updated_at=now,
            )
            reencrypted_records.append(
                encrypt_entry(dek, session.vault_id, cloned, cipher_id=new_cipher, aead=batch_aead)
            )
            updated_entries.append(cloned)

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
