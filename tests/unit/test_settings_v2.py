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
    assert loaded.platform.startup_module == "last_used"
    assert loaded.platform.last_active_module == "notepad"
    assert loaded.notepad.default_view_mode == "split"
    assert loaded.notepad.tab_size == 4


def test_settings_v2_upgrade_enables_scheduler_and_respects_explicit_disable(
    tmp_path: Path,
) -> None:
    """Existing V1.1.x/early-V1.2.0 settings auto-enable Scheduler unless explicitly disabled."""
    svc = SettingsService(tmp_path / "settings.json")

    # 1. Legacy V1.1.2 JSON without scheduler or disabled_modules key
    legacy_v112 = {
        "schema_version": 2,
        "language": "vi",
        "theme": "dark",
        "platform": {
            "startup_module": "last_used",
            "last_active_module": "notepad",
            "single_instance": True,
            "enabled_modules": ["notepad", "vault", "scratchpad"],
        },
    }
    svc.settings_path.write_text(json.dumps(legacy_v112), encoding="utf-8")
    loaded = svc.load()
    assert loaded.platform.enabled_modules == ["notepad", "vault", "scratchpad", "scheduler"]
    assert loaded.platform.disabled_modules == []

    # 2. Legacy JSON where user disabled scratchpad: add scheduler without re-enabling scratchpad
    legacy_no_scratch = {
        "schema_version": 2,
        "platform": {
            "enabled_modules": ["notepad", "vault"],
        },
    }
    svc.settings_path.write_text(json.dumps(legacy_no_scratch), encoding="utf-8")
    loaded_no_scratch = svc.load()
    assert loaded_no_scratch.platform.enabled_modules == ["notepad", "vault", "scheduler"]

    # 3. Early V1.2.0 JSON (has minimize_to_tray_on_close, missing scheduler & disabled_modules)
    early_v120 = {
        "schema_version": 2,
        "platform": {
            "minimize_to_tray_on_close": False,
            "enabled_modules": ["notepad", "vault", "scratchpad"],
        },
    }
    svc.settings_path.write_text(json.dumps(early_v120), encoding="utf-8")
    loaded_early = svc.load()
    assert "scheduler" in loaded_early.platform.enabled_modules

    # 4. Explicit disable of scheduler persists cleanly across reloads
    explicit_disabled = {
        "schema_version": 2,
        "platform": {
            "enabled_modules": ["notepad", "vault", "scratchpad"],
            "disabled_modules": ["scheduler"],
        },
    }
    svc.settings_path.write_text(json.dumps(explicit_disabled), encoding="utf-8")
    loaded_explicit = svc.load()
    assert "scheduler" not in loaded_explicit.platform.enabled_modules
    assert loaded_explicit.platform.disabled_modules == ["scheduler"]

    # 5. Legacy settings containing removed quick_unlock_enabled are tolerated and dropped on save
    legacy_qu = {
        "schema_version": 2,
        "vault": {
            "auto_lock_minutes": 7,
            "quick_unlock_enabled": True,
        },
    }
    svc.settings_path.write_text(json.dumps(legacy_qu), encoding="utf-8")
    loaded_qu = svc.load()
    assert loaded_qu.auto_lock_minutes == 7
    svc.save(loaded_qu)
    saved_qu = json.loads(svc.settings_path.read_text(encoding="utf-8"))
    assert "quick_unlock_enabled" not in saved_qu["vault"]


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
