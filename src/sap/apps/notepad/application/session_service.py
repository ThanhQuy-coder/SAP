"""Session persistence orchestration for SAP Notepad."""

from __future__ import annotations

from sap.apps.notepad.core import SessionSnapshot, SessionStorePort


class SessionService:
    """Loads, saves, and clears local Notepad tab & draft snapshots."""

    def __init__(self, store: SessionStorePort) -> None:
        self._store = store

    def load(self) -> SessionSnapshot | None:
        """Load last saved session snapshot if available."""
        return self._store.load_session()

    def save(self, snapshot: SessionSnapshot) -> None:
        """Persist current tabs and drafts atomically."""
        self._store.save_session(snapshot)

    def clear(self) -> None:
        """Clear saved session snapshot."""
        self._store.clear_session()
