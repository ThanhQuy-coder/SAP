"""Presentation exports for SAP Notepad."""

from sap.apps.notepad.presentation.editor_widget import PlainCodeEditor
from sap.apps.notepad.presentation.find_replace_bar import FindReplaceBar
from sap.apps.notepad.presentation.markdown_highlighter import MarkdownSyntaxHighlighter
from sap.apps.notepad.presentation.markdown_preview import MarkdownPreviewPane
from sap.apps.notepad.presentation.markdown_tab_pane import MarkdownTabPane
from sap.apps.notepad.presentation.notepad_module import NotepadModule
from sap.apps.notepad.presentation.notepad_view import NotepadWorkspaceView
from sap.apps.notepad.presentation.status_bar import NotepadStatusBar
from sap.apps.notepad.presentation.workspace_sidebar import WorkspaceSidebar

__all__ = [
    "FindReplaceBar",
    "MarkdownPreviewPane",
    "MarkdownSyntaxHighlighter",
    "MarkdownTabPane",
    "NotepadModule",
    "NotepadStatusBar",
    "NotepadWorkspaceView",
    "PlainCodeEditor",
    "WorkspaceSidebar",
]
