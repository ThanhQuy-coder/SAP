"""Non-sensitive local UI, platform, Vault timer, and Notepad configuration persistence."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path

VALID_STARTUP_MODULES = frozenset({"last_used", "notepad", "vault", "scheduler"})
VALID_NOTEPAD_VIEW_MODES = frozenset({"edit", "split", "preview"})
VALID_NOTEPAD_LINE_SPACINGS: tuple[float, ...] = (1.0, 1.2, 1.4, 1.6, 1.8, 2.0)


def default_app_data_dir() -> Path:
    """Return the per-user SAP data directory."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "SAP"
    return Path.home() / ".local" / "share" / "SAP"


def default_vaults_dir() -> Path:
    """Return the default directory suggested for creating new `.vault` files."""
    return default_app_data_dir() / "vaults"


def default_notepad_dir() -> Path:
    """Return the isolated data directory for Notepad session and draft recovery."""
    return default_app_data_dir() / "notepad"


def default_scheduler_dir() -> Path:
    """Return the isolated data directory for Work Scheduler tasks."""
    return default_app_data_dir() / "scheduler"


def default_settings_path() -> Path:
    """Return the default JSON path for non-sensitive settings."""
    return default_app_data_dir() / "config" / "settings.json"


def clamp_int(value: int, low: int, high: int) -> int:
    """Clamp integer settings within safe bounds."""
    return max(low, min(high, value))


def _coerce_int(raw: object, default: int) -> int:
    if isinstance(raw, bool):
        return default
    if isinstance(raw, (int, float, str)):
        try:
            return int(raw)
        except ValueError:
            return default
    return default


def _coerce_float(raw: object, default: float) -> float:
    if isinstance(raw, bool):
        return default
    if isinstance(raw, (int, float, str)):
        try:
            return float(raw)
        except ValueError:
            return default
    return default


def _coerce_str_list(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw if str(item).strip()]


@dataclass(slots=True)
class PlatformSettings:
    """Multi-app platform shell preferences."""

    startup_module: str = "last_used"
    last_active_module: str = "notepad"
    single_instance: bool = True
    minimize_to_tray_on_close: bool = False
    enabled_modules: list[str] = field(
        default_factory=lambda: ["notepad", "vault", "scratchpad", "scheduler"]
    )
    disabled_modules: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.startup_module not in VALID_STARTUP_MODULES:
            self.startup_module = "last_used"
        if not self.last_active_module.strip():
            self.last_active_module = "notepad"
        if not self.enabled_modules:
            self.enabled_modules = ["notepad", "vault", "scratchpad", "scheduler"]

    def to_dict(self) -> dict[str, object]:
        """Serialize platform settings to JSON-compatible dictionary."""
        return {
            "startup_module": self.startup_module,
            "last_active_module": self.last_active_module,
            "single_instance": self.single_instance,
            "minimize_to_tray_on_close": self.minimize_to_tray_on_close,
            "enabled_modules": list(self.enabled_modules),
            "disabled_modules": list(self.disabled_modules),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> PlatformSettings:
        """Deserialize platform settings safely with bounded defaults."""
        enabled = _coerce_str_list(data.get("enabled_modules"))
        has_disabled_key = "disabled_modules" in data
        disabled = _coerce_str_list(data.get("disabled_modules"))
        if not enabled:
            enabled = ["notepad", "vault", "scratchpad", "scheduler"]
        elif not has_disabled_key and "scheduler" not in enabled and "scheduler" not in disabled:
            # Upgrade pre-V1.2.0 configs automatically while preserving scratchpad preference
            enabled.append("scheduler")
        return cls(
            startup_module=str(data.get("startup_module", "last_used")),
            last_active_module=str(data.get("last_active_module", "notepad")),
            single_instance=bool(data.get("single_instance", True)),
            minimize_to_tray_on_close=bool(data.get("minimize_to_tray_on_close", False)),
            enabled_modules=enabled,
            disabled_modules=disabled,
        )


@dataclass(slots=True)
class NotepadSettings:
    """Non-sensitive configuration for the isolated SAP Notepad module."""

    font_family: str = "Consolas"
    font_size: int = 11
    zoom_percent: int = 100
    tab_size: int = 4
    word_wrap: bool = True
    show_line_numbers: bool = True
    auto_pair: bool = True
    show_format_toolbar: bool = True
    line_spacing: float = 1.6
    format_on_save: bool = False
    default_view_mode: str = "split"
    restore_session: bool = True
    auto_save: bool = True
    auto_save_interval_seconds: int = 4
    large_file_preview_limit_bytes: int = 1_048_576
    recent_files: list[str] = field(default_factory=list)
    recent_folders: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.font_family.strip():
            self.font_family = "Consolas"
        self.font_size = clamp_int(int(self.font_size), 8, 32)
        self.zoom_percent = clamp_int(int(self.zoom_percent), 50, 250)
        self.tab_size = clamp_int(int(self.tab_size), 2, 8)
        self.show_format_toolbar = bool(self.show_format_toolbar)
        self.line_spacing = round(max(1.0, min(2.0, float(self.line_spacing))), 2)
        self.format_on_save = bool(self.format_on_save)
        if self.default_view_mode not in VALID_NOTEPAD_VIEW_MODES:
            self.default_view_mode = "split"
        self.auto_save_interval_seconds = clamp_int(int(self.auto_save_interval_seconds), 3, 5)
        self.large_file_preview_limit_bytes = clamp_int(
            int(self.large_file_preview_limit_bytes),
            65_536,
            10_485_760,
        )

    def add_recent_file(self, file_path: Path, limit: int = 15) -> None:
        """Prepend a file path to recent_files without duplicates."""
        normalized = str(file_path.resolve())
        filtered = [item for item in self.recent_files if item != normalized]
        self.recent_files = [normalized, *filtered][:limit]

    def add_recent_folder(self, folder_path: Path, limit: int = 10) -> None:
        """Prepend a workspace folder path to recent_folders without duplicates."""
        normalized = str(folder_path.resolve())
        filtered = [item for item in self.recent_folders if item != normalized]
        self.recent_folders = [normalized, *filtered][:limit]

    def to_dict(self) -> dict[str, object]:
        """Serialize Notepad settings to JSON-compatible dictionary."""
        return {
            "font_family": self.font_family,
            "font_size": self.font_size,
            "zoom_percent": self.zoom_percent,
            "tab_size": self.tab_size,
            "word_wrap": self.word_wrap,
            "show_line_numbers": self.show_line_numbers,
            "auto_pair": self.auto_pair,
            "show_format_toolbar": self.show_format_toolbar,
            "line_spacing": self.line_spacing,
            "format_on_save": self.format_on_save,
            "default_view_mode": self.default_view_mode,
            "restore_session": self.restore_session,
            "auto_save": self.auto_save,
            "auto_save_interval_seconds": self.auto_save_interval_seconds,
            "large_file_preview_limit_bytes": self.large_file_preview_limit_bytes,
            "recent_files": list(self.recent_files),
            "recent_folders": list(self.recent_folders),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> NotepadSettings:
        """Deserialize Notepad settings safely with bounded defaults."""
        return cls(
            font_family=str(data.get("font_family", "Consolas")),
            font_size=_coerce_int(data.get("font_size", 11), 11),
            zoom_percent=_coerce_int(data.get("zoom_percent", 100), 100),
            tab_size=_coerce_int(data.get("tab_size", 4), 4),
            word_wrap=bool(data.get("word_wrap", True)),
            show_line_numbers=bool(data.get("show_line_numbers", True)),
            auto_pair=bool(data.get("auto_pair", True)),
            show_format_toolbar=bool(data.get("show_format_toolbar", True)),
            line_spacing=_coerce_float(data.get("line_spacing", 1.6), 1.6),
            format_on_save=bool(data.get("format_on_save", False)),
            default_view_mode=str(data.get("default_view_mode", "split")),
            restore_session=bool(data.get("restore_session", True)),
            auto_save=bool(data.get("auto_save", True)),
            auto_save_interval_seconds=_coerce_int(
                data.get("auto_save_interval_seconds", 4),
                4,
            ),
            large_file_preview_limit_bytes=_coerce_int(
                data.get("large_file_preview_limit_bytes", 1_048_576),
                1_048_576,
            ),
            recent_files=_coerce_str_list(data.get("recent_files")),
            recent_folders=_coerce_str_list(data.get("recent_folders")),
        )


@dataclass(slots=True)
class AppSettings:
    """User preferences persisted locally (never contains passwords or keys)."""

    language: str = "vi"
    theme: str = "dark"
    recent_vaults: list[str] = field(default_factory=list)
    auto_lock_minutes: int = 5
    clipboard_clear_seconds: int = 20
    lock_on_minimize: bool = False
    platform: PlatformSettings = field(default_factory=PlatformSettings)
    notepad: NotepadSettings = field(default_factory=NotepadSettings)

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
        """Serialize settings to backward-compatible schema v2 JSON dictionary."""
        return {
            "schema_version": 2,
            "language": self.language,
            "theme": self.theme,
            "platform": self.platform.to_dict(),
            "vault": {
                "recent_vaults": list(self.recent_vaults),
                "auto_lock_minutes": self.auto_lock_minutes,
                "clipboard_clear_seconds": self.clipboard_clear_seconds,
                "lock_on_minimize": self.lock_on_minimize,
            },
            "notepad": self.notepad.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> AppSettings:
        """Deserialize v1 or v2 settings safely with bounded defaults."""
        raw_vault = data.get("vault")
        vault_dict: dict[str, object] = (
            {str(k): v for k, v in raw_vault.items()} if isinstance(raw_vault, dict) else data
        )

        raw_platform = data.get("platform")
        platform_dict: dict[str, object] = (
            {str(k): v for k, v in raw_platform.items()} if isinstance(raw_platform, dict) else {}
        )

        raw_notepad = data.get("notepad")
        notepad_dict: dict[str, object] = (
            {str(k): v for k, v in raw_notepad.items()} if isinstance(raw_notepad, dict) else {}
        )

        return cls(
            language=str(data.get("language", "vi")),
            theme=str(data.get("theme", "dark")),
            recent_vaults=_coerce_str_list(vault_dict.get("recent_vaults")),
            auto_lock_minutes=_coerce_int(vault_dict.get("auto_lock_minutes", 5), 5),
            clipboard_clear_seconds=_coerce_int(vault_dict.get("clipboard_clear_seconds", 20), 20),
            lock_on_minimize=bool(vault_dict.get("lock_on_minimize", False)),
            platform=PlatformSettings.from_dict(platform_dict),
            notepad=NotepadSettings.from_dict(notepad_dict),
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
        return AppSettings.from_dict({str(k): v for k, v in raw.items()})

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
