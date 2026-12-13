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
    bg_primary="#111622",
    bg_secondary="#171e2e",
    bg_elevated="#1e273b",
    border="#2c3752",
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
    bg_primary="#f8fafc",
    bg_secondary="#ffffff",
    bg_elevated="#f1f5f9",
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
    """Read QSS stylesheet contents using ``resource_path``."""
    filename = "light.qss" if theme_name == "light" else "dark.qss"
    return resource_path(f"presentation/themes/{filename}").read_text(encoding="utf-8")
