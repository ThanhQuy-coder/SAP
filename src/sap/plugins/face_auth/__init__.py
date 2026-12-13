"""Optional Face Quick Unlock plugin exports."""

from sap.plugins.face_auth.face_matcher import (
    DEFAULT_SIMILARITY_THRESHOLD,
    FaceQuickUnlockPlugin,
    cosine_similarity,
    is_onnxruntime_available,
)
from sap.plugins.face_auth.liveness import evaluate_liveness

__all__ = [
    "DEFAULT_SIMILARITY_THRESHOLD",
    "FaceQuickUnlockPlugin",
    "cosine_similarity",
    "evaluate_liveness",
    "is_onnxruntime_available",
]
