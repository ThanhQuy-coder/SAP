"""Non-sensitive local UI and security timer configuration persistence."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path


def default_app_data_dir() -> Path:
    """Return the per-user SAP data directory."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "SAP"
    return Path.home() / ".local" / "share" / "SAP"


def default_vaults_dir() -> Path:
    """Return the default directory suggested for creating new `.vault` files."""
    return default_app_data_dir() / "vaults"


def default_settings_path() -> Path:
    """Return the default JSON path for non-sensitive settings."""
    return default_app_data_dir() / "config" / "settings.json"


def clamp_int(value: int, low: int, high: int) -> int:
    """Clamp integer settings within safe bounds."""
    return max(low, min(high, value))


@dataclass(slots=True)
class AppSettings:
    """User preferences persisted locally (never contains passwords or keys)."""

    language: str = "vi"
    theme: str = "dark"
    recent_vaults: list[str] = field(default_factory=list)
    auto_lock_minutes: int = 5
    clipboard_clear_seconds: int = 20
    lock_on_minimize: bool = False

    def __post_init__(self) -> None:
        if self.language not in {"vi", "en"}:
            self.language = "vi"
        if self.theme not in {"dark", "light"}:
            self.theme = "dark"
        self.auto_lock_minutes = clamp_int(int(self.auto_lock_minutes), 1, 30)
        self.clipboard_clear_seconds = clamp_int(int(self.clipboard_clear_seconds), 10, 60)

    def add_recent_vault(self, vault_path: Path, limit: int = 10) -> None:
        """Prepend a vault path to recent_vaults without duplicates."""
        normalized = str(vault_path.resolve())
        filtered = [item for item in self.recent_vaults if item != normalized]
        self.recent_vaults = [normalized, *filtered][:limit]

    def to_dict(self) -> dict[str, object]:
        """Serialize settings to a JSON-compatible dictionary."""
        return {
            "language": self.language,
            "theme": self.theme,
            "recent_vaults": list(self.recent_vaults),
            "auto_lock_minutes": self.auto_lock_minutes,
            "clipboard_clear_seconds": self.clipboard_clear_seconds,
            "lock_on_minimize": self.lock_on_minimize,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> AppSettings:
        """Deserialize settings safely with bounded defaults."""
        raw_recent = data.get("recent_vaults", [])
        recent = [str(x) for x in raw_recent] if isinstance(raw_recent, list) else []
        raw_auto_lock = data.get("auto_lock_minutes", 5)
        raw_clip = data.get("clipboard_clear_seconds", 20)
        auto_lock = int(raw_auto_lock) if isinstance(raw_auto_lock, (int, float, str)) else 5
        clip_secs = int(raw_clip) if isinstance(raw_clip, (int, float, str)) else 20
        return cls(
            language=str(data.get("language", "vi")),
            theme=str(data.get("theme", "dark")),
            recent_vaults=recent,
            auto_lock_minutes=auto_lock,
            clipboard_clear_seconds=clip_secs,
            lock_on_minimize=bool(data.get("lock_on_minimize", False)),
        )


class SettingsService:
    """Loads and atomically saves non-sensitive ``AppSettings`` JSON."""

    def __init__(self, settings_path: Path | None = None) -> None:
        self._path = (settings_path or default_settings_path()).resolve()

    @property
    def settings_path(self) -> Path:
        """Return the configured JSON settings path."""
        return self._path

    def load(self) -> AppSettings:
        """Load settings or return safe defaults if absent/corrupted."""
        if not self._path.is_file():
            return AppSettings()
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return AppSettings()
        if not isinstance(raw, dict):
            return AppSettings()
        return AppSettings.from_dict(raw)

    def save(self, settings: AppSettings) -> None:
        """Persist settings atomically via temp file in the same directory."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._path.parent / f".{self._path.name}.{uuid.uuid4().hex}.tmp"
        try:
            payload = json.dumps(settings.to_dict(), indent=2, ensure_ascii=False)
            tmp_path.write_text(payload, encoding="utf-8")
            os.replace(tmp_path, self._path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
