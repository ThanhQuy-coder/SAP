"""Coordinate cancellable Find in Files jobs on the shared Qt thread pool."""

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot

from sap.apps.notepad.application import WorkspaceService
from sap.apps.notepad.core import FindQuery, WorkspaceSearchMatch
from sap.presentation.workers import run_in_background


class WorkspaceSearchController(QObject):
    finished = Signal(object)

    def __init__(self, service: WorkspaceService, parent: QObject) -> None:
        super().__init__(parent)
        self._service = service
        self._active: threading.Event | None = None

    def cancel(self) -> None:
        if self._active is not None:
            self._active.set()
            self._active = None

    def start(self, folder: Path, query: FindQuery) -> None:
        self.cancel()
        token = self._active = threading.Event()
        service = self._service

        def search() -> tuple[threading.Event, list[WorkspaceSearchMatch]]:
            return token, service.search_in_files(folder, query, cancel_event=token)

        run_in_background(search, on_success=self._deliver)

    @Slot(object)
    def _deliver(self, result: tuple[threading.Event, list[WorkspaceSearchMatch]]) -> None:
        # Cancellation is cooperative. A completed job may still be queued in Qt.
        token, matches = result
        if token is self._active:
            self._active = None
            self.finished.emit(matches)
