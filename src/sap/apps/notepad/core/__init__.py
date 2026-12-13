"""Pure-Python domain exports for SAP Notepad core."""

from sap.apps.notepad.core.encoding import (
    MARKDOWN_EXTENSIONS,
    SUPPORTED_TEXT_EXTENSIONS,
    apply_line_ending,
    compute_sha256_hex,
    decode_bytes,
    detect_line_ending,
    encode_text,
    is_markdown_path,
    is_supported_text_extension,
    normalize_to_lf,
)
from sap.apps.notepad.core.exceptions import (
    BinaryFileError,
    DocumentStorageError,
    InvalidSearchRegexError,
    NotepadError,
)
from sap.apps.notepad.core.markdown_editing import (
    apply_wrap_format,
    compute_smart_newline,
    extract_markdown_headings,
    toggle_heading_prefix,
    toggle_task_checkbox,
)
from sap.apps.notepad.core.models import (
    DocumentStats,
    EncodingKind,
    FindMatch,
    FindQuery,
    LineEnding,
    NotepadDocument,
    SessionSnapshot,
    SessionTabDraft,
    ViewMode,
)
from sap.apps.notepad.core.ports import (
    DocumentStoragePort,
    MarkdownRendererPort,
    SessionStorePort,
)
from sap.apps.notepad.core.search import (
    compile_find_pattern,
    find_all_matches,
    replace_all_matches,
)
from sap.apps.notepad.core.stats import compute_document_stats

__all__ = [
    "MARKDOWN_EXTENSIONS",
    "SUPPORTED_TEXT_EXTENSIONS",
    "BinaryFileError",
    "DocumentStats",
    "DocumentStorageError",
    "DocumentStoragePort",
    "EncodingKind",
    "FindMatch",
    "FindQuery",
    "InvalidSearchRegexError",
    "LineEnding",
    "MarkdownRendererPort",
    "NotepadDocument",
    "NotepadError",
    "SessionSnapshot",
    "SessionStorePort",
    "SessionTabDraft",
    "ViewMode",
    "apply_line_ending",
    "apply_wrap_format",
    "compile_find_pattern",
    "compute_document_stats",
    "compute_sha256_hex",
    "compute_smart_newline",
    "decode_bytes",
    "detect_line_ending",
    "encode_text",
    "extract_markdown_headings",
    "find_all_matches",
    "is_markdown_path",
    "is_supported_text_extension",
    "normalize_to_lf",
    "replace_all_matches",
    "toggle_heading_prefix",
    "toggle_task_checkbox",
]
