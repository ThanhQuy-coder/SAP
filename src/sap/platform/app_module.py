"""Module contracts and registry types for SAP's Multi-App Platform Shell."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from PySide6.QtWidgets import QWidget

from sap.platform.settings_service import AppSettings


@dataclass(frozen=True, slots=True)
class CommandAction:
    """Action entry exposed by the shell or an app module to the Command Palette."""

    action_id: str
    title: str
    callback: Callable[[], object]
    shortcut: str = ""
    category: str = ""


@dataclass(frozen=True, slots=True)
class ModuleBadge:
    """Visual status indicator rendered for a module in the Activity Rail."""

    text: str = ""
    tone: str = "neutral"  # "neutral" | "locked" | "unlocked" | "dirty"
    tooltip: str = ""


@runtime_checkable
class AppModulePort(Protocol):
    """Contract implemented by every application module plugged into MainShellWindow."""

    @property
    def module_id(self) -> str:
        """Unique stable identifier (e.g. ``'notepad'``, ``'vault'``)."""
        ...

    @property
    def title_key(self) -> str:
        """i18n translation key for the module display name."""
        ...

    @property
    def icon_name(self) -> str:
        """SVG icon stem under ``assets/icons/``."""
        ...

    def widget(self) -> QWidget:
        """Return the root widget hosted inside the central shell stack."""
        ...

    def on_activate(self) -> None:
        """Called when the user switches into this module."""
        ...

    def on_deactivate(self) -> None:
        """Called when the user switches away from this module."""
        ...

    def on_theme_changed(self, theme_name: str) -> None:
        """Refresh module icons/colors after a Dark/Light theme change."""
        ...

    def on_language_changed(self, language: str) -> None:
        """Retranslate module UI after a live language change."""
        ...

    def on_settings_updated(self, settings: AppSettings) -> None:
        """Propagate updated settings snapshot into the module."""
        ...

    def command_actions(self) -> list[CommandAction]:
        """Return module-specific commands shown in the global Command Palette."""
        ...

    def badge_state(self) -> ModuleBadge | None:
        """Return optional status pill for the Activity Rail."""
        ...

    def can_close(self) -> bool:
        """Return False to cancel window close (e.g. unsaved document prompt)."""
        ...

    def shutdown(self) -> None:
        """Perform final deterministic cleanup on application exit."""
        ...
