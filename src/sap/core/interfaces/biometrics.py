"""Port protocols for Phase 3 (v2.0) DPAPI Quick Unlock and optional Face Auth plugin."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


class QuickUnlockPort(Protocol):
    """Protects and unprotects a local random quick-unlock secret via OS keychain/DPAPI."""

    def is_available(self) -> bool:
        """Return True if the OS quick-unlock backend is supported on this host."""
        ...

    def has_secret(self, vault_id: str) -> bool:
        """Return True if a protected quick-unlock secret exists for ``vault_id``."""
        ...

    def protect_secret(self, vault_id: str, secret: bytes | bytearray) -> None:
        """Encrypt and persist ``secret`` scoped to ``vault_id`` and current OS user."""
        ...

    def unprotect_secret(self, vault_id: str) -> bytearray:
        """Decrypt and return the quick-unlock secret in a mutable bytearray."""
        ...

    def delete_secret(self, vault_id: str) -> None:
        """Remove any locally stored quick-unlock secret for ``vault_id``."""
        ...


@dataclass(frozen=True, slots=True)
class LivenessFrame:
    """Extracted facial liveness metrics and optional embedding for one video frame."""

    left_ear: float
    right_ear: float
    yaw_deg: float
    pitch_deg: float
    embedding: tuple[float, ...] = ()


@dataclass(frozen=True, slots=True)
class FaceVerificationResult:
    """Outcome of liveness + embedding verification for optional Face Quick Unlock."""

    liveness_passed: bool
    matched: bool
    similarity: float
    reason: str


class FaceQuickUnlockPort(Protocol):
    """Optional biometric verification gate preceding DPAPI Quick Unlock."""

    def is_runtime_available(self) -> bool:
        """Return True when the optional ``onnxruntime`` plugin backend is installed."""
        ...

    def verify_frames(
        self,
        enrolled_embedding: Sequence[float],
        frames: Sequence[LivenessFrame],
    ) -> FaceVerificationResult:
        """Evaluate anti-spoofing liveness and face similarity over captured frames."""
        ...
