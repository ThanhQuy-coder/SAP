"""Blink and head-movement liveness detection for optional Face Quick Unlock."""

from __future__ import annotations

from collections.abc import Sequence

from sap.core.interfaces import LivenessFrame

DEFAULT_BLINK_DROP_THRESHOLD = 0.08
DEFAULT_EAR_OPEN_MIN = 0.22
DEFAULT_POSE_DELTA_DEG = 6.0


def evaluate_liveness(
    frames: Sequence[LivenessFrame],
    *,
    min_frames: int = 3,
    ear_open_min: float = DEFAULT_EAR_OPEN_MIN,
    blink_drop_min: float = DEFAULT_BLINK_DROP_THRESHOLD,
    pose_delta_min: float = DEFAULT_POSE_DELTA_DEG,
) -> tuple[bool, str]:
    """Require both a natural blink cycle OR deliberate head pose motion across frames.

    Static photos/videos without blink or head motion fail anti-spoofing liveness.
    """
    if len(frames) < min_frames:
        return False, "insufficient_frames"

    avg_ears = [(f.left_ear + f.right_ear) / 2.0 for f in frames]
    ear_max = max(avg_ears)
    ear_min = min(avg_ears)
    has_blink = (
        ear_max >= ear_open_min
        and (ear_max - ear_min) >= blink_drop_min
        and avg_ears[0] > ear_min
        and avg_ears[-1] > ear_min
    )

    yaws = [f.yaw_deg for f in frames]
    pitches = [f.pitch_deg for f in frames]
    has_head_motion = (max(yaws) - min(yaws)) >= pose_delta_min or (
        max(pitches) - min(pitches)
    ) >= pose_delta_min

    if has_blink and has_head_motion:
        return True, "liveness_blink_and_motion_ok"
    if not has_blink:
        return False, "blink_not_detected"
    return False, "head_motion_not_detected"
