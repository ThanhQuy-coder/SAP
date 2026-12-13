"""Pure Qt6 QSS design tokens and stylesheet loader."""

from __future__ import annotations

from dataclasses import dataclass

from sap.infrastructure.resources import resource_path


@dataclass(frozen=True, slots=True)
class ThemePalette:
    """Color tokens synchronized between QSS themes and custom widgets."""

    name: str
    bg_primary: str
    bg_secondary: str
    bg_elevated: str
    border: str
    text_primary: str
    text_muted: str
    accent: str
    accent_hover: str
    danger: str
    danger_bg: str
    warning: str
    success: str
    score_colors: tuple[str, str, str, str, str]


DARK_PALETTE = ThemePalette(
    name="dark",
    bg_primary="#0f1420",
    bg_secondary="#161d2d",
    bg_elevated="#1e283d",
    border="#2e3b56",
    text_primary="#e6edf3",
    text_muted="#94a3b8",
    accent="#3b82f6",
    accent_hover="#2563eb",
    danger="#ef4444",
    danger_bg="#3b161b",
    warning="#f59e0b",
    success="#10b981",
    score_colors=("#ef4444", "#f97316", "#f59e0b", "#22c55e", "#10b981"),
)

LIGHT_PALETTE = ThemePalette(
    name="light",
    bg_primary="#f4f6fa",
    bg_secondary="#ffffff",
    bg_elevated="#eef2f7",
    border="#cbd5e1",
    text_primary="#0f172a",
    text_muted="#475569",
    accent="#2563eb",
    accent_hover="#1d4ed8",
    danger="#dc2626",
    danger_bg="#fee2e2",
    warning="#d97706",
    success="#059669",
    score_colors=("#dc2626", "#ea580c", "#d97706", "#16a34a", "#059669"),
)


def get_palette(theme_name: str) -> ThemePalette:
    """Return the palette matching ``dark`` or ``light``."""
    return LIGHT_PALETTE if theme_name == "light" else DARK_PALETTE


def load_stylesheet(theme_name: str) -> str:
    """Read QSS stylesheet contents and resolve bundled SVG asset URLs."""
    filename = "light.qss" if theme_name == "light" else "dark.qss"
    raw = resource_path(f"presentation/themes/{filename}").read_text(encoding="utf-8")
    chevron_url = resource_path("assets/icons/chevron_down.svg").as_posix()
    chevron_up_url = resource_path("assets/icons/chevron_up.svg").as_posix()
    check_url = resource_path("assets/icons/check.svg").as_posix()
    return (
        raw.replace("{{ICON_CHEVRON_UP}}", chevron_up_url)
        .replace("{{ICON_CHEVRON}}", chevron_url)
        .replace("{{ICON_CHECK}}", check_url)
    )
