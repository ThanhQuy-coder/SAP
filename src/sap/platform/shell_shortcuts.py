"""Window-level shortcuts. Module-specific shortcuts stay scoped to their widgets."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtGui import QKeySequence, QShortcut

if TYPE_CHECKING:
    from sap.platform.shell_window import MainShellWindow


def register_shell_shortcuts(
    window: MainShellWindow, activate: Callable[[int], None]
) -> list[QShortcut]:
    # Resolve the visible module at keypress time because settings can hide modules.
    bindings: dict[str, Callable[[], None]] = {
        "Ctrl+Shift+P": window.open_command_palette,
        **{f"Ctrl+{i + 1}": partial(activate, i) for i in range(4)},
        "Ctrl+Alt+L": window.lock_vault_emergency,
        "F1": window.open_help,
        "Ctrl+,": window.open_settings,
    }
    return [QShortcut(QKeySequence(key), window, callback) for key, callback in bindings.items()]
