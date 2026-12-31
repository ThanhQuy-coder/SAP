"""Non-blocking QThreadPool worker infrastructure and safe error mapping."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from sap.apps.vault.core.exceptions import (
    ClipboardError,
    InvalidCredentialsError,
    StorageError,
    UnsupportedCipherError,
    VaultAlreadyExistsError,
    VaultCorruptedError,
    WeakPasswordPolicyError,
)


class WorkerSignals(QObject):
    """Qt signals emitted by ``WorkerRunnable`` back to the GUI thread."""

    finished = Signal(object)
    error = Signal(object)


class WorkerRunnable(QRunnable):
    """Runs heavy Argon2id/crypto/export tasks off the Qt GUI thread."""

    def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self.setAutoDelete(False)
        self._fn: Callable[..., Any] | None = fn
        self._args = args
        self._kwargs = kwargs
        self.signals = WorkerSignals()

    def run(self) -> None:
        """Execute task and emit result or captured exception cleanly."""
        if self._fn is None:
            return
        try:
            try:
                result = self._fn(*self._args, **self._kwargs)
            finally:
                # One-shot jobs can outlive their UI. Drop secret arguments before delivery.
                self._fn = None
                self._args = ()
                self._kwargs.clear()
        except Exception as exc:
            self.signals.error.emit(exc.with_traceback(None))
        else:
            self.signals.finished.emit(result)


_ACTIVE_LOCK = threading.Lock()
_ACTIVE_WORKERS: set[WorkerRunnable] = set()


def _release_worker(worker: WorkerRunnable) -> None:
    with _ACTIVE_LOCK:
        _ACTIVE_WORKERS.discard(worker)


def run_in_background(
    fn: Callable[..., Any],
    *args: Any,
    on_success: Callable[[Any], None] | None = None,
    on_error: Callable[[Exception], None] | None = None,
    pool: QThreadPool | None = None,
    **kwargs: Any,
) -> WorkerRunnable:
    """Dispatch a callable onto ``QThreadPool`` and keep signals alive until delivered."""
    worker = WorkerRunnable(fn, *args, **kwargs)
    if on_success is not None:
        worker.signals.finished.connect(on_success)
    if on_error is not None:
        worker.signals.error.connect(on_error)
    worker.signals.finished.connect(lambda _res, w=worker: _release_worker(w))
    worker.signals.error.connect(lambda _err, w=worker: _release_worker(w))

    with _ACTIVE_LOCK:
        _ACTIVE_WORKERS.add(worker)

    target_pool = pool if pool is not None else QThreadPool.globalInstance()
    target_pool.start(worker)
    return worker


def map_error_to_i18n_key(exc: Exception) -> str:
    """Map domain exceptions to safe localized message keys without exposing details."""
    mapping: tuple[tuple[type[Exception], str], ...] = (
        (InvalidCredentialsError, "errors.invalid_credentials"),
        (VaultCorruptedError, "errors.vault_corrupted"),
        (UnsupportedCipherError, "errors.unsupported_cipher"),
        (VaultAlreadyExistsError, "errors.vault_exists"),
        (WeakPasswordPolicyError, "errors.weak_password"),
        (StorageError, "errors.storage"),
        (ClipboardError, "errors.clipboard"),
    )
    for exc_type, key in mapping:
        if isinstance(exc, exc_type):
            return key
    return "errors.unexpected"
