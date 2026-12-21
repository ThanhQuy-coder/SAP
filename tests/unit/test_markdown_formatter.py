"""Unit tests for the pure-Python VS Code-style Markdown document formatter."""

from __future__ import annotations

from sap.apps.notepad.core import format_markdown_document


def test_empty_and_whitespace_documents_return_empty() -> None:
    """Empty or whitespace-only input normalizes to an empty string."""
    assert format_markdown_document("") == ""
    assert format_markdown_document("   \n\t\n  ") == ""


def test_gfm_table_column_alignment_escaped_pipes_and_code() -> None:
    """Tables align columns, preserve escaped/code pipes, and handle alignment delimiters."""
    raw = (
        "|Name|Score|Note|Tag|\n"
        "|---|:---:|---:|:---|\n"
        "|Alice|100|`a | b`|ok|\n"
        r"|Bob|9|x \| y|"
        "\n"
    )
    expected = (
        "| Name  | Score |    Note | Tag |\n"
        "| ----- | :---: | ------: | :-- |\n"
        "| Alice |  100  | `a | b` | ok  |\n"
        "| Bob   |   9   |  x \\| y |     |\n"
    )
    result = format_markdown_document(raw)
    assert result == expected
    assert format_markdown_document(result) == result


def test_headings_hr_blank_lines_and_hashtag_preservation() -> None:
    """Headings & HRs normalize spacing while single-# hashtags remain untouched."""
    raw = (
        "\n\n#   Main Title   ###\nParagraph line\n##NoSpaceHeading\n***\n#todo keep hashtag\n\n\n"
    )
    expected = "# Main Title\n\nParagraph line\n\n## NoSpaceHeading\n\n---\n\n#todo keep hashtag\n"
    result = format_markdown_document(raw)
    assert result == expected
    assert format_markdown_document(result) == result


def test_lists_tasks_renumbering_and_blockquotes() -> None:
    """Lists normalize markers, task state casing, ordered numbers, and blockquote spacing."""
    raw = (
        "*  Item A\n"
        "+   Item B\n"
        "- [X]   Done task\n"
        "- [ ]  Open task\n\n"
        "1.   First\n"
        "5.  Second\n"
        "9. Third\n\n"
        ">>nested quote\n"
        ">   spaced quote\n"
    )
    expected = (
        "- Item A\n"
        "- Item B\n"
        "- [x] Done task\n"
        "- [ ] Open task\n\n"
        "1. First\n"
        "2. Second\n"
        "3. Third\n\n"
        "> > nested quote\n"
        "> spaced quote\n"
    )
    result = format_markdown_document(raw)
    assert result == expected
    assert format_markdown_document(result) == result


def test_frontmatter_fenced_code_and_hard_breaks_preserved_verbatim() -> None:
    """YAML frontmatter, fenced code blocks, and 2-space hard breaks are preserved untouched."""
    raw = (
        "---\n"
        "title:   Keep  Spaces\n"
        "tags: [a, b]\n"
        "---\n"
        "Line with hard break  \n"
        "Trailing junk   \n"
        "```python\n"
        "#   not a heading   \n"
        "|not|a|table|   \n"
        "  1.  keep  \n"
        "```\n"
        "After fence\n"
    )
    expected = (
        "---\n"
        "title:   Keep  Spaces\n"
        "tags: [a, b]\n"
        "---\n\n"
        "Line with hard break  \n"
        "Trailing junk\n\n"
        "```python\n"
        "#   not a heading   \n"
        "|not|a|table|   \n"
        "  1.  keep  \n"
        "```\n\n"
        "After fence\n"
    )
    result = format_markdown_document(raw)
    assert result == expected
    assert format_markdown_document(result) == result
