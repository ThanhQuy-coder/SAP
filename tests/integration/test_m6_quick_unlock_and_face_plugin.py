"""Integration & security tests for M6 DPAPI Quick Unlock and optional Face Auth plugin."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

from sap.application import AuthService, EntryService
from sap.core.exceptions import InvalidCredentialsError
from sap.core.interfaces import LivenessFrame
from sap.infrastructure.database import SqliteVaultRepository
from sap.infrastructure.security import (
    CtypesMemoryWiper,
    InMemoryQuickUnlockStore,
    Win32DpapiQuickUnlockStore,
)
from sap.plugins.face_auth import FaceQuickUnlockPlugin


def test_win32_dpapi_quick_unlock_store_roundtrip_and_domain_separation(
    tmp_path: Path,
) -> None:
    """Windows DPAPI protects quick-unlock secrets bound to vault_id entropy."""
    store = Win32DpapiQuickUnlockStore(store_dir=tmp_path / "dpapi")
    if sys.platform != "win32":
        assert store.is_available() is False
        return

    assert store.is_available() is True
    secret = bytearray(b"0123456789ABCDEF0123456789ABCDEF")
    store.protect_secret("vault-alpha", secret)
    assert store.has_secret("vault-alpha") is True

    raw_blob = (tmp_path / "dpapi" / "vault-alpha.dpapi").read_bytes()
    assert bytes(secret) not in raw_blob

    restored = store.unprotect_secret("vault-alpha")
    assert restored == secret

    # Copying DPAPI blob to a different vault_id fails entropy verification
    (tmp_path / "dpapi" / "vault-beta.dpapi").write_bytes(raw_blob)
    with pytest.raises(InvalidCredentialsError):
        store.unprotect_secret("vault-beta")

    store.delete_secret("vault-alpha")
    assert store.has_secret("vault-alpha") is False


def test_quick_unlock_and_face_liveness_gate_end_to_end(tmp_path: Path) -> None:
    """Quick Unlock integrates DPAPI + optional Face Liveness anti-spoofing gate."""
    vault_path = tmp_path / "quick.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    entries = EntryService(repo)
    quick_port = (
        Win32DpapiQuickUnlockStore(store_dir=tmp_path / "dpapi_store")
        if sys.platform == "win32"
        else InMemoryQuickUnlockStore()
    )

    master_pw = "Horizon-Sapphire-Vault-2026!"
    created = auth.create_vault(vault_path, master_pw)
    entries.create_entry(created.session, title="DPAPI Item", password="QuickSecret#2026")
    with pytest.raises(InvalidCredentialsError):
        auth.enable_quick_unlock(created.session, quick_port, "WrongMasterPassword!")
    auth.enable_quick_unlock(created.session, quick_port, master_pw)
    auth.lock(created.session)

    assert auth.is_quick_unlock_available(vault_path, quick_port) is True

    enrolled = (0.8, 0.4, 0.2, 0.4)
    face_plugin = FaceQuickUnlockPlugin(similarity_threshold=0.85)

    # 1. Static photo spoof (identical embedding, NO blink/head motion) -> REJECTED
    static_photo_frames = [
        LivenessFrame(
            left_ear=0.30, right_ear=0.30, yaw_deg=0.0, pitch_deg=0.0, embedding=enrolled
        ),
        LivenessFrame(
            left_ear=0.30, right_ear=0.30, yaw_deg=0.0, pitch_deg=0.0, embedding=enrolled
        ),
        LivenessFrame(
            left_ear=0.30, right_ear=0.30, yaw_deg=0.0, pitch_deg=0.0, embedding=enrolled
        ),
    ]
    with pytest.raises(InvalidCredentialsError):
        auth.unlock_with_quick_unlock(
            vault_path,
            quick_port,
            face_gate=(face_plugin, enrolled, static_photo_frames),
        )

    # 2. Genuine blink + head motion, but wrong person embedding -> REJECTED
    impostor_embedding = (-0.8, 0.2, -0.5, 0.1)
    impostor_frames = [
        LivenessFrame(
            left_ear=0.30, right_ear=0.30, yaw_deg=0.0, pitch_deg=0.0, embedding=impostor_embedding
        ),
        LivenessFrame(
            left_ear=0.12, right_ear=0.11, yaw_deg=5.0, pitch_deg=1.0, embedding=impostor_embedding
        ),
        LivenessFrame(
            left_ear=0.29, right_ear=0.28, yaw_deg=9.0, pitch_deg=2.0, embedding=impostor_embedding
        ),
    ]
    with pytest.raises(InvalidCredentialsError):
        auth.unlock_with_quick_unlock(
            vault_path,
            quick_port,
            face_gate=(face_plugin, enrolled, impostor_frames),
        )

    # 3. Genuine blink + head motion + matching face embedding -> UNLOCKS
    live_user_frames = [
        LivenessFrame(
            left_ear=0.30, right_ear=0.30, yaw_deg=0.0, pitch_deg=0.0, embedding=enrolled
        ),
        LivenessFrame(
            left_ear=0.10, right_ear=0.11, yaw_deg=4.5, pitch_deg=1.5, embedding=enrolled
        ),
        LivenessFrame(
            left_ear=0.29, right_ear=0.30, yaw_deg=8.0, pitch_deg=2.0, embedding=enrolled
        ),
    ]
    quick_session = auth.unlock_with_quick_unlock(
        vault_path,
        quick_port,
        face_gate=(face_plugin, enrolled, live_user_frames),
    )
    assert len(entries.search_entries(quick_session, "")) == 1

    # Disabling Quick Unlock removes both DB slot and local DPAPI secret
    auth.disable_quick_unlock(quick_session, quick_port)
    auth.lock(quick_session)
    assert auth.is_quick_unlock_available(vault_path, quick_port) is False
    with pytest.raises(InvalidCredentialsError):
        auth.unlock_with_quick_unlock(vault_path, quick_port)


def test_face_auth_plugin_remains_isolated_from_core_bundle() -> None:
    """Core, application, and main modules must never hard-import optional face_auth plugin."""
    src_root = Path(__file__).resolve().parents[2] / "src" / "sap"
    for py_file in src_root.rglob("*.py"):
        if "plugins" in py_file.parts:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "plugins" not in alias.name
                    assert "onnxruntime" not in alias.name
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert "plugins" not in node.module
                assert "onnxruntime" not in node.module


def test_quick_unlock_requires_master_password_reauth_with_2_minute_ttl(tmp_path: Path) -> None:
    """Quick Unlock forces Master Password verification on first secret access and after 120s."""
    vault_path = tmp_path / "quick_ttl.vault"
    repo = SqliteVaultRepository()
    auth = AuthService(repo, wiper=CtypesMemoryWiper())
    quick_port = InMemoryQuickUnlockStore()

    master_pw = "Orchid-Lantern-Compass-2026!"
    created = auth.create_vault(vault_path, master_pw)
    auth.enable_quick_unlock(created.session, quick_port, master_pw)
    auth.lock(created.session)

    # Normal Master Password unlock does not trigger extra sensitive re-auth prompt
    pw_session = auth.unlock_with_password(vault_path, master_pw)
    assert pw_session.unlocked_via_quick_unlock is False
    assert pw_session.requires_sensitive_reauth() is False
    auth.lock(pw_session)

    # Quick Unlock starts with re-auth required and 120s (2-minute) grace TTL
    fake_now = [1000.0]
    quick_session = auth.unlock_with_quick_unlock(vault_path, quick_port)
    try:
        assert quick_session.unlocked_via_quick_unlock is True
        assert quick_session.sensitive_reauth_ttl_seconds == 120
        assert quick_session.requires_sensitive_reauth() is True
        assert quick_session.remaining_sensitive_auth_seconds() == 0

        # Inject deterministic clock to test exact 2-minute expiration cleanly
        quick_session._time_fn = lambda: fake_now[0]

        with pytest.raises(InvalidCredentialsError):
            auth.reauthenticate_sensitive_session(quick_session, "WrongMasterPassword!")
        assert quick_session.requires_sensitive_reauth() is True

        # Verify Master Password -> grants 120 seconds
        auth.reauthenticate_sensitive_session(quick_session, master_pw)
        assert quick_session.requires_sensitive_reauth() is False
        assert quick_session.remaining_sensitive_auth_seconds() == 120

        # Still valid at 1m59s (119s elapsed)
        fake_now[0] += 119.0
        assert quick_session.requires_sensitive_reauth() is False
        assert quick_session.remaining_sensitive_auth_seconds() == 1

        # Expires cleanly at 2m00s (120s elapsed) -> must re-enter Master Password
        fake_now[0] += 1.0
        assert quick_session.requires_sensitive_reauth() is True
        assert quick_session.remaining_sensitive_auth_seconds() == 0

        # Keyfile 2FA + Quick Unlock enforces keyfile during re-authentication too
        keyfile_bytes = b"keyfile-entropy-block-2026-32bytes"
        auth.enable_keyfile_2fa(quick_session, master_pw, keyfile_bytes)
        with pytest.raises(InvalidCredentialsError):
            auth.reauthenticate_sensitive_session(quick_session, master_pw, keyfile_bytes=None)
        auth.reauthenticate_sensitive_session(
            quick_session,
            master_pw,
            keyfile_bytes=keyfile_bytes,
        )
        assert quick_session.requires_sensitive_reauth() is False
    finally:
        auth.lock(quick_session)
    assert quick_session.requires_sensitive_reauth() is True

    # Recovery Key reset revokes both DB QUICK_UNLOCK slot and local DPAPI secret
    rec_session = auth.unlock_with_recovery_key(vault_path, created.recovery_key)
    auth.reset_password_after_recovery(
        rec_session,
        "Reset-Master-Horizon-2026!",
        rotate_dek=False,
        quick_port=quick_port,
    )
    auth.lock(rec_session)
    assert auth.is_quick_unlock_available(vault_path, quick_port) is False
    assert quick_port.has_secret(created.meta.vault_id) is False
