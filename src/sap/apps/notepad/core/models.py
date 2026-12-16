"""Pure-Python domain models for SAP Notepad."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


class EncodingKind(StrEnum):
    """Supported text file encodings."""

    UTF8 = "utf-8"
    UTF8_BOM = "utf-8-sig"
    UTF16_LE = "utf-16-le"
    UTF16_BE = "utf-16-be"
    CP1252 = "cp1252"
    LATIN1 = "latin-1"

    @property
    def label(self) -> str:
        """Human-readable status bar label for this encoding."""
        labels = {
            EncodingKind.UTF8: "UTF-8",
            EncodingKind.UTF8_BOM: "UTF-8 BOM",
            EncodingKind.UTF16_LE: "UTF-16 LE",
            EncodingKind.UTF16_BE: "UTF-16 BE",
            EncodingKind.CP1252: "Windows-1252",
            EncodingKind.LATIN1: "Latin-1",
        }
        return labels[self]


class LineEnding(StrEnum):
    """Supported line-ending styles preserved per document."""

    LF = "\n"
    CRLF = "\r\n"

    @property
    def label(self) -> str:
        """Status bar display label."""
        return "CRLF" if self is LineEnding.CRLF else "LF"

    @property
    def storage_key(self) -> str:
        """Serializable key for JSON session snapshots."""
        return "crlf" if self is LineEnding.CRLF else "lf"

    @classmethod
    def from_storage_key(cls, raw: str) -> LineEnding:
        """Parse persisted line-ending key safely."""
        return cls.CRLF if raw.lower() == "crlf" else cls.LF


class ViewMode(StrEnum):
    """Editor/Preview layout mode for Markdown documents."""

    EDIT = "edit"
    SPLIT = "split"
    PREVIEW = "preview"


@dataclass(slots=True)
class NotepadDocument:
    """In-memory representation of one open tab in SAP Notepad."""

    doc_id: str
    title: str
    content: str = ""
    file_path: Path | None = None
    saved_content_sha256: str = ""
    saved_content_len: int = 0
    disk_sha256: str = ""
    encoding: EncodingKind = EncodingKind.UTF8
    line_ending: LineEnding = LineEnding.CRLF
    cursor_line: int = 1
    cursor_col: int = 1
    is_markdown: bool = True
    dirty: bool = False


@dataclass(frozen=True, slots=True)
class SessionTabDraft:
    """Serializable tab state persisted locally for session & crash draft recovery."""

    doc_id: str
    title: str
    content: str
    file_path: str | None = None
    saved_content_sha256: str = ""
    disk_sha256: str = ""
    encoding: str = EncodingKind.UTF8.value
    line_ending: str = "crlf"
    cursor_line: int = 1
    cursor_col: int = 1
    is_markdown: bool = True
    dirty: bool = False


@dataclass(frozen=True, slots=True)
class SessionSnapshot:
    """Complete Notepad workspace session state."""

    active_doc_id: str | None = None
    tabs: list[SessionTabDraft] = field(default_factory=list)
    updated_at: str = ""


@dataclass(frozen=True, slots=True)
class FindQuery:
    """Search parameters for Find / Replace operations."""

    pattern: str
    case_sensitive: bool = False
    whole_word: bool = False
    use_regex: bool = False


@dataclass(frozen=True, slots=True)
class FindMatch:
    """Single match span with 1-based line and column coordinates."""

    start: int
    end: int
    line: int
    column: int


@dataclass(frozen=True, slots=True)
class DocumentStats:
    """Live writing metrics displayed in the Notepad status bar."""

    lines: int
    words: int
    chars: int
    reading_minutes: int


@dataclass(frozen=True, slots=True)
class WorkspaceFileNode:
    """File or directory node inside an opened Notepad workspace folder."""

    name: str
    path: Path
    is_dir: bool
    children: tuple[WorkspaceFileNode, ...] = ()


@dataclass(frozen=True, slots=True)
class WorkspaceSearchMatch:
    """Single Find-in-Files match result within a workspace directory."""

    file_path: Path
    relative_path: str
    line: int
    column: int
    snippet: str
