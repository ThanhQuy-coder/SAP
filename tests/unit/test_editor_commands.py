"""Text transformations must remain usable without a QApplication."""

from sap.apps.notepad.core.editor_commands import (
    PairEdit,
    code_template,
    fenced_selection,
    indent_at_start,
    link_template,
    minimal_edit,
    outdent_width,
    pair_edit,
    table_template,
)


def test_templates_keep_selection_and_quote_context() -> None:
    for selected, expected in [
        ("https://example.org", "link"),
        ("title", "https://"),
        ("", "https://"),
    ]:
        text, start, end = link_template(selected)
        assert text[start:end] == expected
    snippet, caret = code_template("> note")
    assert ("> note" + snippet)[:caret] == "> note\n> ```\n> "
    assert code_template("")[1] == 4
    assert fenced_selection("item", "before", "after") == "\n```\nitem\n```\n"
    assert table_template("> note", "previous").startswith("\n\n> | Column 1")
    assert minimal_edit("abc", "a**b**c") == (1, 2, "**b**")


def test_pairing_and_indentation_decisions() -> None:
    assert pair_edit("(", "", 0, "") == PairEdit("()")
    assert pair_edit(")", "()", 1, "") == PairEdit(skip=True)
    assert pair_edit("*", "abc", 1, "") is None
    assert pair_edit("[", "abc", 0, "abc") == PairEdit("[abc]")
    assert indent_at_start("1. item", 4, markdown=True)
    assert not indent_at_start("1. item", 4, markdown=False)
    assert outdent_width("\titem", 4) == 1
    assert outdent_width("    item", 2) == 2
