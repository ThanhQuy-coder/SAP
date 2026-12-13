"""Theme-aware SVG icon loader using Qt6 QPixmap and resource_path."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPixmap

from sap.infrastructure.resources import resource_path
from sap.presentation.themes.tokens import get_palette


@lru_cache(maxsize=64)
def _read_svg_template(name: str) -> str:
    return resource_path(f"assets/icons/{name}.svg").read_text(encoding="utf-8")


@lru_cache(maxsize=256)
def svg_icon(name: str, color: str = "#e6edf3", size: int = 18) -> QIcon:
    """Load an SVG asset, tint ``currentColor`` to ``color``, and return a crisp QIcon."""
    raw = _read_svg_template(name).replace("currentColor", color)
    pixmap = QPixmap()
    pixmap.loadFromData(QByteArray(raw.encode("utf-8")), "SVG")
    if not pixmap.isNull() and pixmap.width() != size:
        pixmap = pixmap.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    return QIcon(pixmap)


def themed_icon(
    name: str,
    theme_name: str,
    *,
    on_accent: bool = False,
    size: int = 16,
) -> QIcon:
    """Return an SVG QIcon tinted appropriately for ``dark``/``light`` theme or accent button."""
    color = "#ffffff" if on_accent else get_palette(theme_name).text_primary
    return svg_icon(name, color=color, size=size)
