"""Windows DPAPI (CryptProtectData / CryptUnprotectData) Quick Unlock key store."""

from __future__ import annotations

import ctypes
import os
import sys
import uuid
from ctypes import wintypes
from pathlib import Path

from sap.core.exceptions import InvalidCredentialsError, StorageError

CRYPTPROTECT_UI_FORBIDDEN = 0x1


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
    ]


def _default_dpapi_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "SAP" / "quick_unlock"
    return Path.home() / ".local" / "share" / "SAP" / "quick_unlock"


def _vault_entropy(vault_id: str) -> bytes:
    return f"sap:v2:dpapi:{vault_id}".encode()


class Win32DpapiQuickUnlockStore:
    """Stores quick-unlock secrets encrypted with Windows DPAPI for the current OS user."""

    def __init__(self, store_dir: Path | None = None) -> None:
        self._dir = (store_dir or _default_dpapi_dir()).resolve()
        if sys.platform == "win32":
            self._crypt32 = ctypes.windll.crypt32
            self._kernel32 = ctypes.windll.kernel32
            self._configure_prototypes()

    def _configure_prototypes(self) -> None:
        self._crypt32.CryptProtectData.argtypes = [
            ctypes.POINTER(_DataBlob),
            wintypes.LPCWSTR,
            ctypes.POINTER(_DataBlob),
            wintypes.LPVOID,
            wintypes.LPVOID,
            wintypes.DWORD,
            ctypes.POINTER(_DataBlob),
        ]
        self._crypt32.CryptProtectData.restype = wintypes.BOOL

        self._crypt32.CryptUnprotectData.argtypes = [
            ctypes.POINTER(_DataBlob),
            ctypes.POINTER(wintypes.LPWSTR),
            ctypes.POINTER(_DataBlob),
            wintypes.LPVOID,
            wintypes.LPVOID,
            wintypes.DWORD,
            ctypes.POINTER(_DataBlob),
        ]
        self._crypt32.CryptUnprotectData.restype = wintypes.BOOL

        self._kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
        self._kernel32.LocalFree.restype = wintypes.HLOCAL

    def _blob_path(self, vault_id: str) -> Path:
        safe_name = "".join(ch for ch in vault_id if ch.isalnum() or ch in ("-", "_"))
        if not safe_name:
            raise StorageError("Invalid vault_id for DPAPI storage")
        return self._dir / f"{safe_name}.dpapi"

    def is_available(self) -> bool:
        """Return True on Windows where DPAPI is natively supported."""
        return sys.platform == "win32"

    def has_secret(self, vault_id: str) -> bool:
        """Return True if a DPAPI blob exists for ``vault_id``."""
        return self.is_available() and self._blob_path(vault_id).is_file()

    def protect_secret(self, vault_id: str, secret: bytes | bytearray) -> None:
        """Protect ``secret`` with Windows DPAPI bound to ``vault_id`` entropy."""
        if not self.is_available():
            raise StorageError("Windows DPAPI is not available on this OS")

        raw = bytes(secret)
        entropy = _vault_entropy(vault_id)
        in_arr = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
        ent_arr = (ctypes.c_ubyte * len(entropy)).from_buffer_copy(entropy)
        in_blob = _DataBlob(len(raw), in_arr)
        ent_blob = _DataBlob(len(entropy), ent_arr)
        out_blob = _DataBlob()

        try:
            if not self._crypt32.CryptProtectData(
                ctypes.byref(in_blob),
                "SAP Quick Unlock",
                ctypes.byref(ent_blob),
                None,
                None,
                CRYPTPROTECT_UI_FORBIDDEN,
                ctypes.byref(out_blob),
            ):
                raise StorageError("CryptProtectData failed")
        finally:
            if len(in_arr) > 0:
                ctypes.memset(ctypes.addressof(in_arr), 0, len(in_arr))

        try:
            protected = bytes(ctypes.string_at(out_blob.pbData, out_blob.cbData))
        finally:
            self._kernel32.LocalFree(out_blob.pbData)

        target = self._blob_path(vault_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.parent / f".{target.name}.{uuid.uuid4().hex}.tmp"
        try:
            with tmp.open("wb") as fh:
                fh.write(protected)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, target)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)

    def unprotect_secret(self, vault_id: str) -> bytearray:
        """Unprotect DPAPI blob into a mutable bytearray."""
        if not self.is_available():
            raise StorageError("Windows DPAPI is not available on this OS")
        target = self._blob_path(vault_id)
        if not target.is_file():
            raise InvalidCredentialsError("Quick Unlock is not configured on this device")

        protected = target.read_bytes()
        entropy = _vault_entropy(vault_id)
        in_arr = (ctypes.c_ubyte * len(protected)).from_buffer_copy(protected)
        ent_arr = (ctypes.c_ubyte * len(entropy)).from_buffer_copy(entropy)
        in_blob = _DataBlob(len(protected), in_arr)
        ent_blob = _DataBlob(len(entropy), ent_arr)
        out_blob = _DataBlob()

        if not self._crypt32.CryptUnprotectData(
            ctypes.byref(in_blob),
            None,
            ctypes.byref(ent_blob),
            None,
            None,
            CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out_blob),
        ):
            raise InvalidCredentialsError("DPAPI unprotect failed")

        try:
            unprotected = ctypes.string_at(out_blob.pbData, out_blob.cbData)
            ctypes.memset(out_blob.pbData, 0, out_blob.cbData)
            return bytearray(unprotected)
        finally:
            self._kernel32.LocalFree(out_blob.pbData)

    def delete_secret(self, vault_id: str) -> None:
        """Delete local DPAPI quick-unlock blob if present."""
        target = self._blob_path(vault_id)
        if target.is_file():
            target.unlink()


class InMemoryQuickUnlockStore:
    """In-memory QuickUnlockPort test double for cross-platform verification."""

    def __init__(self) -> None:
        self._blobs: dict[str, bytes] = {}

    def is_available(self) -> bool:
        """Always available in tests."""
        return True

    def has_secret(self, vault_id: str) -> bool:
        """Return True if a secret is stored for ``vault_id``."""
        return vault_id in self._blobs

    def protect_secret(self, vault_id: str, secret: bytes | bytearray) -> None:
        """Store secret bytes in memory."""
        self._blobs[vault_id] = bytes(secret)

    def unprotect_secret(self, vault_id: str) -> bytearray:
        """Return secret copy in a mutable bytearray."""
        data = self._blobs.get(vault_id)
        if data is None:
            raise InvalidCredentialsError("Quick Unlock not configured")
        return bytearray(data)

    def delete_secret(self, vault_id: str) -> None:
        """Remove stored secret."""
        self._blobs.pop(vault_id, None)
