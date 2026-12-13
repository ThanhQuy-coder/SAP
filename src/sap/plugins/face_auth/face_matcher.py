"""Optional Face Quick Unlock plugin isolated from the <60MB core PyInstaller bundle."""

from __future__ import annotations

import importlib.util
import math
from collections.abc import Sequence

from sap.core.interfaces import FaceVerificationResult, LivenessFrame
from sap.plugins.face_auth.liveness import evaluate_liveness

DEFAULT_SIMILARITY_THRESHOLD = 0.80


def is_onnxruntime_available() -> bool:
    """Return True if optional ``onnxruntime`` dependency is installed."""
    return importlib.util.find_spec("onnxruntime") is not None


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity between two face embedding vectors."""
    if not vec_a or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class FaceQuickUnlockPlugin:
    """Optional biometric gate verifying liveness + embedding similarity before DPAPI unlock."""

    def __init__(self, *, similarity_threshold: float = DEFAULT_SIMILARITY_THRESHOLD) -> None:
        self._threshold = similarity_threshold

    def is_runtime_available(self) -> bool:
        """Return True when ``onnxruntime`` optional dependency is installed."""
        return is_onnxruntime_available()

    def verify_frames(
        self,
        enrolled_embedding: Sequence[float],
        frames: Sequence[LivenessFrame],
    ) -> FaceVerificationResult:
        """Verify liveness anti-spoofing and face embedding cosine similarity."""
        liveness_ok, reason = evaluate_liveness(frames)
        if not liveness_ok:
            return FaceVerificationResult(
                liveness_passed=False,
                matched=False,
                similarity=0.0,
                reason=reason,
            )

        best_similarity = max(
            (cosine_similarity(enrolled_embedding, frame.embedding) for frame in frames),
            default=0.0,
        )
        matched = best_similarity >= self._threshold
        return FaceVerificationResult(
            liveness_passed=True,
            matched=matched,
            similarity=best_similarity,
            reason="matched" if matched else "embedding_mismatch",
        )
