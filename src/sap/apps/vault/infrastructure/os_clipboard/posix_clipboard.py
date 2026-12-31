"""macOS and Linux clipboard adapter using native CLI utilities."""

from __future__ import annotations

import shutil
import subprocess
import sys

from sap.apps.vault.core.exceptions import ClipboardError


class PosixClipboardAdapter:
    """Cross-platform macOS/Linux clipboard adapter implementing ``ClipboardPort``."""

    def __init__(self) -> None:
        self._platform = sys.platform

    def _copy_cmd(self) -> list[str]:
        if self._platform == "darwin" and shutil.which("pbcopy"):
            return ["pbcopy"]
        for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "-b", "-i"]):
            if shutil.which(cmd[0]):
                return cmd
        raise ClipboardError("No supported POSIX clipboard copy tool found")

    def _paste_cmd(self) -> list[str]:
        if self._platform == "darwin" and shutil.which("pbpaste"):
            return ["pbpaste"]
        for cmd in (
            ["wl-paste", "-n"],
            ["xclip", "-selection", "clipboard", "-o"],
            ["xsel", "-b", "-o"],
        ):
            if shutil.which(cmd[0]):
                return cmd
        raise ClipboardError("No supported POSIX clipboard read tool found")

    def set_secret_text(self, text: str) -> None:
        """Write secret text onto the OS clipboard."""
        cmd = self._copy_cmd()
        try:
            subprocess.run(cmd, input=text.encode("utf-8"), check=True)  # noqa: S603
        except (OSError, subprocess.SubprocessError) as exc:
            raise ClipboardError(f"Clipboard write failed: {exc}") from exc

    def read_text(self) -> str:
        """Read current text from the OS clipboard."""
        cmd = self._paste_cmd()
        try:
            proc = subprocess.run(cmd, capture_output=True, check=True)  # noqa: S603
            return proc.stdout.decode("utf-8", errors="replace")
        except (OSError, subprocess.SubprocessError) as exc:
            raise ClipboardError(f"Clipboard read failed: {exc}") from exc

    def clear(self) -> None:
        """Clear OS clipboard by writing an empty string."""
        self.set_secret_text("")
