"""Unit tests for M7 backward-compatible Settings v2 schema."""

from __future__ import annotations

import json
from pathlib import Path

from sap.application import AppSettings, NotepadSettings, PlatformSettings, SettingsService


def test_settings_v1_migrates_seamlessly_to_v2(tmp_path: Path) -> None:
    """Legacy flat v1 settings.json preserves all Vault keys and populates v2 sections."""
    settings_path = tmp_path / "config" / "settings.json"
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    legacy_payload = {
        "language": "en",
        "theme": "light",
        "recent_vaults": ["C:/vaults/work.vault"],
        "auto_lock_minutes": 12,
        "clipboard_clear_seconds": 35,
        "lock_on_minimize": True,
    }
    settings_path.write_text(json.dumps(legacy_payload), encoding="utf-8")

    svc = SettingsService(settings_path)
    loaded = svc.load()

    assert loaded.language == "en"
    assert loaded.theme == "light"
    assert loaded.recent_vaults == ["C:/vaults/work.vault"]
    assert loaded.auto_lock_minutes == 12
    assert loaded.clipboard_clear_seconds == 35
    assert loaded.lock_on_minimize is True
    assert loaded.quick_unlock_enabled is False
    assert loaded.platform.startup_module == "last_used"
    assert loaded.platform.last_active_module == "notepad"
    assert loaded.notepad.default_view_mode == "split"
    assert loaded.notepad.tab_size == 4


def test_settings_v2_roundtrip_and_bounds_clamping(tmp_path: Path) -> None:
    """Settings v2 clamps out-of-range inputs and deduplicates recent file lists."""
    settings_path = tmp_path / "settings.json"
    svc = SettingsService(settings_path)

    settings = AppSettings(
        language="invalid_lang",
        theme="neon",
        auto_lock_minutes=999,
        clipboard_clear_seconds=2,
        platform=PlatformSettings(
            startup_module="unknown",
            last_active_module="notepad",
            single_instance=False,
        ),
        notepad=NotepadSettings(
            font_family="",
            font_size=100,
            tab_size=1,
            default_view_mode="invalid",
            large_file_preview_limit_bytes=100,
        ),
    )
    settings.notepad.add_recent_file(tmp_path / "alpha.md")
    settings.notepad.add_recent_file(tmp_path / "beta.txt")
    settings.notepad.add_recent_file(tmp_path / "alpha.md")

    svc.save(settings)
    reloaded = svc.load()
    raw = json.loads(settings_path.read_text(encoding="utf-8"))

    assert raw["schema_version"] == 2
    assert reloaded.language == "vi"
    assert reloaded.theme == "dark"
    assert reloaded.auto_lock_minutes == 30
    assert reloaded.clipboard_clear_seconds == 10
    assert reloaded.platform.startup_module == "last_used"
    assert reloaded.platform.single_instance is False
    assert reloaded.notepad.font_family == "Consolas"
    assert reloaded.notepad.font_size == 32
    assert reloaded.notepad.tab_size == 2
    assert reloaded.notepad.default_view_mode == "split"
    assert reloaded.notepad.large_file_preview_limit_bytes == 65_536
    assert len(reloaded.notepad.recent_files) == 2
    assert reloaded.notepad.recent_files[0].endswith("alpha.md")
