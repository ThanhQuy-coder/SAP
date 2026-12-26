"""Unit tests for M9 pure-Python Markdown editing helpers and GFM sanitized renderer."""

from __future__ import annotations

from sap.apps.notepad.core import (
    apply_wrap_format,
    compute_smart_newline,
    extract_markdown_headings,
    toggle_heading_prefix,
    toggle_task_checkbox,
)
from sap.apps.notepad.infrastructure import MarkdownItRenderer, sanitize_html_fragment


def test_smart_newline_list_and_quote_continuation() -> None:
    """Smart newline continues bullets, tasks, quotes, numbered lists, and exits on empty."""
    assert compute_smart_newline("  - First item") == (True, "\n  - ", False)
    assert compute_smart_newline("  - ") == (True, "", True)
    assert compute_smart_newline("1. Step one") == (True, "\n2. ", False)
    assert compute_smart_newline("3. ") == (True, "", True)
    assert compute_smart_newline("- [x] Done") == (True, "\n- [ ] ", False)
    assert compute_smart_newline("- [ ] ") == (True, "", True)
    assert compute_smart_newline("> Quoted line") == (True, "\n> ", False)
    assert compute_smart_newline("> ") == (True, "", True)
    assert compute_smart_newline("Regular paragraph") == (False, "", False)


def test_task_toggle_wrap_format_headings_and_outline() -> None:
    """Task toggling, inline wrapping, heading toggles, and outline extraction work cleanly."""
    assert toggle_task_checkbox("- [ ] Ship M9") == "- [x] Ship M9"
    assert toggle_task_checkbox("- [x] Ship M9") == "- [ ] Ship M9"
    assert toggle_task_checkbox("* Bullet") == "* [ ] Bullet"
    assert toggle_task_checkbox("Plain task") == "- [ ] Plain task"

    # Wrap and unwrap selection
    wrapped, s1, e1 = apply_wrap_format("hello world", 6, 11, "**")
    assert wrapped == "hello **world**"
    assert wrapped[s1:e1] == "world"

    unwrapped, s2, e2 = apply_wrap_format(wrapped, s1, e1, "**")
    assert unwrapped == "hello world"
    assert unwrapped[s2:e2] == "world"

    empty_wrap, s3, e3 = apply_wrap_format("abc", 1, 1, "`", placeholder="code")
    assert empty_wrap == "a`code`bc"
    assert empty_wrap[s3:e3] == "code"

    assert toggle_heading_prefix("Notes", 2) == "## Notes"
    assert toggle_heading_prefix("## Notes", 2) == "Notes"
    assert toggle_heading_prefix("## Notes", 3) == "### Notes"

    doc = (
        "# Overview\n"
        "```python\n"
        "# not a markdown heading\n"
        "```\n"
        "## Details\n"
        "~~~\n"
        "### still inside fence\n"
        "~~~\n"
        "### Final\n"
    )
    assert extract_markdown_headings(doc) == [
        (1, 1, "Overview"),
        (5, 2, "Details"),
        (9, 3, "Final"),
    ]


def test_markdown_renderer_gfm_theme_and_xss_sanitization() -> None:
    """MarkdownItRenderer produces themed GFM HTML and strips scripts/remote pixels."""
    renderer = MarkdownItRenderer()
    md = (
        "# Sprint Plan\n\n"
        "| Task | Status |\n"
        "| :--- | :--- |\n"
        "| ~~Old~~ | Ready |\n\n"
        "- [ ] Pending item\n"
        "- [x] Completed item\n\n"
        "> Quoted context\n\n"
        "<script>alert('xss')</script>\n"
        "[bad](javascript:alert(1))\n"
        "![tracker](https://evil.example/pixel.png)\n"
    )
    dark_html = renderer.render_html(md, theme_name="dark")
    light_html = renderer.render_html(md, theme_name="light")

    assert "<h1>Sprint Plan</h1>" in dark_html
    assert "<table" in dark_html
    assert "<s>Old</s>" in dark_html
    assert "&#9744;" in dark_html
    assert "&#9745;" in dark_html
    assert "<blockquote>" in dark_html
    assert "#182a42" in light_html
    assert "#eff5fc" in dark_html
    paper_html = renderer.render_html(md, theme_name="paper")
    assert "#fffdf7" in paper_html and "#332d27" in paper_html
    assert "Georgia" in paper_html

    # Raw script/iframe/event-handlers and remote images must not execute or leak IP
    assert "<script" not in dark_html.lower()
    assert 'href="javascript:' not in dark_html.lower()
    assert "<a " not in dark_html.lower()
    assert "https://evil.example/pixel.png" not in dark_html

    # Direct sanitizer defense-in-depth check
    dirty = (
        '<p onclick="steal()">Safe</p>'
        '<iframe src="https://bad.test"></iframe>'
        '<img src="https://track.test/p.gif" alt="px">'
        '<a href="javascript:evil()">click</a>'
    )
    cleaned = sanitize_html_fragment(dirty)
    assert "onclick" not in cleaned
    assert "<iframe" not in cleaned
    assert "https://track.test" not in cleaned
    assert "javascript:" not in cleaned
    assert "<p>Safe</p>" in cleaned
