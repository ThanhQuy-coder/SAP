"""Pure-Python relative asset path builder for pasted local Markdown images."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path


def build_pasted_image_relpath(
    base_dir: Path,
    *,
    now: datetime | None = None,
    assets_folder: str = "assets",
    ext: str = "png",
) -> tuple[Path, str]:
    """Build a collision-safe ``(absolute_path, relative_posix)`` pair for a pasted image."""
    clean_folder = assets_folder.strip("/\\") or "assets"
    clean_ext = ext.lstrip(".").lower() or "png"
    stamp = (now if now is not None else datetime.now()).strftime("%Y%m%d_%H%M%S")
    assets_dir = base_dir.resolve() / clean_folder

    stem = f"img_{stamp}"
    candidate = assets_dir / f"{stem}.{clean_ext}"
    suffix_idx = 1
    while candidate.exists():
        candidate = assets_dir / f"{stem}_{suffix_idx}.{clean_ext}"
        suffix_idx += 1

    rel_posix = f"{clean_folder}/{candidate.name}"
    return candidate, rel_posix
