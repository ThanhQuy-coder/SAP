"""Combinatorial unit tests for Markdown editing intelligence, renumbering, and Task Cards."""

from __future__ import annotations

import itertools

import pytest

from sap.apps.notepad.core import (
    apply_wrap_format,
    compute_smart_newline,
    extract_markdown_headings,
    find_fenced_code_block,
    parse_markdown_line,
    renumber_ordered_lists,
    toggle_bullet_lines,
    toggle_heading_lines,
    toggle_numbered_lines,
    toggle_quote_lines,
    toggle_task_checkbox,
    toggle_task_lines,
)
from sap.apps.notepad.infrastructure import MarkdownItRenderer


def test_parse_markdown_line_decomposes_all_nested_layers() -> None:
    """Parser cleanly separates indent, multiple quotes, list/task/heading markers, and body."""
    p1 = parse_markdown_line("\t> > - [x] Deep quoted task")
    assert p1.indent == "\t"
    assert p1.quote_prefix == "> > "
    assert p1.list_kind == "task"
    assert p1.list_marker == "-"
    assert p1.task_state == "x"
    assert p1.body == "Deep quoted task"

    p2 = parse_markdown_line("    > 12) Ordered quoted item")
    assert p2.indent == "    "
    assert p2.quote_prefix == "> "
    assert p2.list_kind == "ordered"
    assert p2.ordered_num == 12
    assert p2.ordered_sep == ")"
    assert p2.body == "Ordered quoted item"

    p3 = parse_markdown_line("\t> ### Quoted indented heading")
    assert p3.indent == "\t"
    assert p3.quote_prefix == "> "
    assert p3.heading_level == 3
    assert p3.body == "Quoted indented heading"


@pytest.mark.parametrize(
    ("indent", "quote", "base_kind"),
    list(
        itertools.product(
            ["", "\t", "  "],
            ["", "> ", "> > "],
            ["plain", "bullet", "numbered", "task_open", "task_done", "h2"],
        )
    ),
)
def test_pairwise_combinatorial_block_transitions_never_stack_markers(
    indent: str,
    quote: str,
    base_kind: str,
) -> None:
    """All indent x quote x block combinations transition cleanly without stacking."""
    text = "Item text"
    if base_kind == "plain":
        line = f"{indent}{quote}{text}"
    elif base_kind == "bullet":
        line = f"{indent}{quote}- {text}"
    elif base_kind == "numbered":
        line = f"{indent}{quote}3. {text}"
    elif base_kind == "task_open":
        line = f"{indent}{quote}- [ ] {text}"
    elif base_kind == "task_done":
        line = f"{indent}{quote}- [x] {text}"
    else:
        line = f"{indent}{quote}## {text}"

    # 1. Bullet transition preserves indent+quote and never creates `- 3. ` or `> - > `
    bulleted = toggle_bullet_lines([line])[0]
    p_b = parse_markdown_line(bulleted)
    assert p_b.indent == indent
    assert p_b.quote_prefix == quote
    if base_kind == "bullet":
        assert p_b.list_kind == ""
        assert p_b.body == text
    else:
        assert p_b.list_kind == "unordered"
        assert p_b.body == text

    # 2. Numbered transition converts cleanly to sequential `1. ` without stacking `- ` or `[ ]`
    numbered = toggle_numbered_lines([line])[0]
    p_n = parse_markdown_line(numbered)
    assert p_n.indent == indent
    assert p_n.quote_prefix == quote
    if base_kind == "numbered":
        assert p_n.list_kind == ""
        assert p_n.body == text
    else:
        assert p_n.list_kind == "ordered"
        assert p_n.ordered_num == 1
        assert p_n.body == text

    # 3. Quote toggle adds or removes exactly one quote layer at the right position after indent
    quoted_toggled = toggle_quote_lines([line])[0]
    p_q = parse_markdown_line(quoted_toggled)
    assert p_q.indent == indent
    if quote:
        assert len(p_q.quote_prefix) < len(quote)
    else:
        assert p_q.quote_prefix == "> "

    # 4. Task toggle never creates `- - [ ]` or `1. - [ ]`
    tasked = toggle_task_checkbox(line)
    p_t = parse_markdown_line(tasked)
    assert p_t.indent == indent
    assert p_t.quote_prefix == quote
    assert p_t.list_kind == "task"
    assert p_t.body == text
    assert p_t.task_state == (
        " " if base_kind == "task_done" else "x" if base_kind == "task_open" else " "
    )

    # 5. Heading toggle keeps indent & quote prefix cleanly
    headed = toggle_heading_lines([line], 2)[0]
    p_h = parse_markdown_line(headed)
    assert p_h.indent == indent
    assert p_h.quote_prefix == quote
    if base_kind == "h2":
        assert p_h.heading_level == 0
    else:
        assert p_h.heading_level == 2


def test_multiline_mixed_selection_and_inline_wrap_combinations() -> None:
    """Multi-line mixed blocks toggle cleanly and inline delimiters wrap inside complex prefixes."""
    lines = [
        "\t> First note",
        "\t> - Second bullet",
        "\t> 2. Third ordered",
        "",
        "\t> - [ ] Fourth task",
    ]
    as_numbered = toggle_numbered_lines(lines)
    assert as_numbered == [
        "\t> 1. First note",
        "\t> 2. Second bullet",
        "\t> 3. Third ordered",
        "",
        "\t> 4. Fourth task",
    ]
    as_tasks = toggle_task_lines(as_numbered)
    assert all(parse_markdown_line(ln).list_kind == "task" for ln in as_tasks if ln.strip())
    toggled_done = toggle_task_lines(as_tasks)
    assert all(parse_markdown_line(ln).task_state == "x" for ln in toggled_done if ln.strip())
    toggled_back = toggle_task_lines(toggled_done)
    assert all(parse_markdown_line(ln).task_state == " " for ln in toggled_back if ln.strip())

    sample = "\t> - [ ] Review [docs](https://sap.local)"
    idx = sample.index("[docs]")
    updated, s, e = apply_wrap_format(sample, idx, len(sample), "**")
    assert "**[docs](https://sap.local)**" in updated
    unwrapped, _, _ = apply_wrap_format(updated, s, e, "**")
    assert unwrapped == sample


def test_ordered_list_renumbering_middle_insert_exit_indent_and_code_fences() -> None:
    """Auto-renumbering updates siblings on mid-list insert, empty exit, indent, and fence skip."""
    # Middle insertion: new "3. Inserted" shifts old "3. Third", "4. Fourth"
    inserted = renumber_ordered_lists(
        [
            "1. First",
            "2. Second",
            "3. Inserted",
            "3. Third",
            "4. Fourth",
        ]
    )
    assert inserted == [
        "1. First",
        "2. Second",
        "3. Inserted",
        "4. Third",
        "5. Fourth",
    ]

    # Empty item exit in the middle removes gap number cleanly while preserving sequence
    exited_mid = renumber_ordered_lists(
        [
            "1. First",
            "2. Second",
            "",
            "4. Third",
            "5. Fourth",
        ]
    )
    assert exited_mid == [
        "1. First",
        "2. Second",
        "",
        "3. Third",
        "4. Fourth",
    ]

    # Separate list restarting at 1. after blank line stays 1., 2.
    restarted = renumber_ordered_lists(
        [
            "1. Alpha",
            "2. Beta",
            "",
            "1. Fresh Start",
            "9. Following",
        ]
    )
    assert restarted == [
        "1. Alpha",
        "2. Beta",
        "",
        "1. Fresh Start",
        "2. Following",
    ]

    # Nested Tab indentation resets inner item to 1. and shifts following top-level siblings
    nested = renumber_ordered_lists(
        [
            "1. Top One",
            "\t2. Sub A",
            "\t8. Sub B",
            "3. Top Two",
            "4. Top Three",
        ],
        reset_at_line=1,
    )
    assert nested == [
        "1. Top One",
        "\t1. Sub A",
        "\t2. Sub B",
        "2. Top Two",
        "3. Top Three",
    ]

    # Fenced code block numbers are never mutated even if sandwiched near ordered lists
    fenced = renumber_ordered_lists(
        [
            "1. Before fence",
            "```python",
            "99. inside_code_untouched",
            "```",
            "8. After fence",
        ]
    )
    assert fenced[2] == "99. inside_code_untouched"
    assert fenced[4] == "2. After fence"


def test_fenced_code_block_detection_and_smart_newline_suppression() -> None:
    """Inside fenced blocks, Enter preserves indentation without triggering Markdown markers."""
    lines = [
        "1. Steps",
        "```markdown",
        "    - not a bullet",
        "\t1. not ordered",
        "```",
        "> Quoted text",
    ]
    assert find_fenced_code_block(lines, 0) == (False, None, None, "")
    assert find_fenced_code_block(lines, 1) == (False, 1, 4, "")
    assert find_fenced_code_block(lines, 2) == (True, 1, 4, "")
    assert find_fenced_code_block(lines, 4) == (False, 1, 4, "")

    handled_bullet, txt_bullet, clear_b = compute_smart_newline(
        "    - not a bullet", inside_code_block=True
    )
    assert (handled_bullet, txt_bullet, clear_b) == (True, "\n    ", False)

    handled_ord, txt_ord, clear_o = compute_smart_newline(
        "\t1. not ordered", inside_code_block=True
    )
    assert (handled_ord, txt_ord, clear_o) == (True, "\n\t", False)

    headings = extract_markdown_headings(
        "\n".join(lines) + "\n# Real Heading\n```\n# Fake Heading\n```"
    )
    assert headings == [(7, 1, "Real Heading")]


def test_renderer_task_cards_and_large_combinatorial_markdown_matrix() -> None:
    """Task Cards render without bullet dots, keeping tabs, quotes, links, tables, and XSS guard."""
    renderer = MarkdownItRenderer()
    md_doc = """# Main Title

\tIndented Word-like paragraph with **bold**, *italic*, `code_with_*stars*`, and ~~strike~~.

> ### Quoted Subheading
> - [ ] Open quoted checklist with [Local Note](./sub%20dir/my_note.md) and **emphasis**
> - [x] Done quoted checklist item with `inline_x`

1. Ordered outer item
   - Nested bullet with [Unicode File](<./tài liệu/báo cáo.md>)
   - [ ] Nested open task card
   - [x] Nested done task card
2. Second ordered item

| Feature | Status | Link |
| --- | --- | --- |
| Task + Quote | **Passing** | [spec](./SPEC.md) |
| XSS Link | Ignored | [bad](javascript:alert(1)) |

```markdown
# Code Block Heading Not Extracted
- [ ] Not rendered as Task Card
> Not rendered as Blockquote
```

<script>alert('xss')</script>
"""
    html_out = renderer.render_html(md_doc, theme_name="light", for_pdf=False)
    headings = extract_markdown_headings(md_doc)

    # Modern Task Card layout without nested bullet dot
    assert 'class="md-task-list"' in html_out
    assert 'class="md-task-card"' in html_out
    assert 'class="md-task-card md-task-card-done"' in html_out
    assert 'class="md-task-box-open"' in html_out
    assert 'class="md-task-box-done"' in html_out
    assert 'class="task-done-text"' in html_out
    assert "&#9744;" in html_out
    assert "&#9745;" in html_out
    assert 'class="md-list-marker"' in html_out
    assert 'width="48"' in html_out

    # Indented paragraph & nested structures stay intact cleanly
    assert "Indented Word-like paragraph" in html_out
    assert "<code>code_with_*stars*</code>" in html_out
    assert "Quoted Subheading" in html_out
    assert 'href="./sub%20dir/my_note.md"' in html_out
    assert 'href="./SPEC.md"' in html_out
    assert '<table class="md-table"' in html_out and "<strong>Passing</strong>" in html_out

    # Fenced code remains literal inside <pre><code> and XSS / unsafe hrefs removed
    assert "# Code Block Heading Not Extracted" in html_out
    assert "<script>" not in html_out
    assert 'href="javascript:' not in html_out
    assert "href=" in html_out
    assert headings == [(1, 1, "Main Title")]
