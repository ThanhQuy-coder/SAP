"""Port protocol for OS-level RAM zeroing."""

from __future__ import annotations

from typing import Protocol


class MemoryWiperPort(Protocol):
    """Overwrites mutable secret buffers in memory."""

    def wipe(self, buffer: bytearray) -> None:
        """Overwrite the backing memory of ``buffer`` with zeros."""
        ...
