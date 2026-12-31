"""Application use-case exports for SAP Notepad."""

from sap.apps.notepad.application.document_service import DocumentService
from sap.apps.notepad.application.save_service import SaveResult, SaveService, SaveStatus
from sap.apps.notepad.application.search_service import SearchService
from sap.apps.notepad.application.session_service import SessionService
from sap.apps.notepad.application.workspace_service import WorkspaceService

__all__ = [
    "DocumentService",
    "SaveResult",
    "SaveService",
    "SaveStatus",
    "SearchService",
    "SessionService",
    "WorkspaceService",
]
