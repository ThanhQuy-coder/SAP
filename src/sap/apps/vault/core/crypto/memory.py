"""RAM hygiene helpers for zeroing mutable secret bytearrays in pure Python."""

from __future__ import annotations

from types import TracebackType

from sap.apps.vault.core.exceptions import CryptoError
from sap.apps.vault.core.interfaces.memory import MemoryWiperPort


def zero_bytearray(buffer: bytearray, wiper: MemoryWiperPort | None = None) -> None:
    """Overwrite a mutable bytearray with zeros in place.

    Uses pure-Python slice overwrite and delegates to an optional OS-level
    ``MemoryWiperPort`` (such as ``ctypes.memset``) when supplied.
    """
    length = len(buffer)
    if length == 0:
        return
    if wiper is not None:
        wiper.wipe(buffer)
    if any(buffer):
        buffer[:] = b"\x00" * length


class SecretBuffer:
    """Context manager wrapping a mutable secret bytearray that auto-wipes on exit."""

    def __init__(self, initial: bytearray, wiper: MemoryWiperPort | None = None) -> None:
        self._buffer = initial
        self._wiper = wiper
        self._wiped = False

    @property
    def data(self) -> bytearray:
        """Return the underlying mutable secret buffer while active."""
        if self._wiped:
            raise CryptoError("SecretBuffer has already been wiped")
        return self._buffer

    @property
    def is_wiped(self) -> bool:
        """Return True if the buffer has been zeroed."""
        return self._wiped

    def wipe(self) -> None:
        """Overwrite buffer memory with zeros and mark it wiped."""
        if not self._wiped:
            zero_bytearray(self._buffer, wiper=self._wiper)
            self._wiped = True

    def __enter__(self) -> SecretBuffer:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.wipe()
