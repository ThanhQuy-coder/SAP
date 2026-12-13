"""Exceptions specific to the isolated SAP Notepad module."""


class NotepadError(Exception):
    """Base exception for Notepad core, storage, and search operations."""


class BinaryFileError(NotepadError):
    """Raised when attempting to open a binary file inside the text editor."""


class DocumentStorageError(NotepadError):
    """Raised when reading or atomically writing a text/Markdown file fails."""


class InvalidSearchRegexError(NotepadError):
    """Raised when a user-supplied Find/Replace regular expression is invalid."""
