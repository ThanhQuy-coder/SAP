"""OS-level RAM zeroing via ctypes.memset."""

from __future__ import annotations

import ctypes


class CtypesMemoryWiper:
    """Overwrites mutable bytearray buffers in RAM using ``ctypes.memset``."""

    def wipe(self, buffer: bytearray) -> None:
        """Fill the C-level backing buffer of ``buffer`` with ``0x00`` bytes."""
        length = len(buffer)
        if length == 0:
            return
        raw_array = (ctypes.c_char * length).from_buffer(buffer)
        ctypes.memset(ctypes.addressof(raw_array), 0, length)
