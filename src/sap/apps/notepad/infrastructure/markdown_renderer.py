"""GFM Markdown renderer with strict HTML sanitization and ThemePalette CSS."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser

from markdown_it import MarkdownIt

from sap.presentation.themes import get_palette

_ALLOWED_TAGS = frozenset(
    {
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "p",
        "br",
        "hr",
        "strong",
        "b",
        "em",
        "i",
        "s",
        "del",
        "code",
        "pre",
        "blockquote",
        "ul",
        "ol",
        "li",
        "a",
        "img",
        "table",
        "thead",
        "tbody",
        "tr",
        "th",
        "td",
        "span",
    }
)
_VOID_TAGS = frozenset({"br", "hr", "img"})
_BLOCKED_CONTENT_TAGS = frozenset({"script", "style", "iframe", "object", "embed", "svg"})
_SAFE_URL_RE = re.compile(r"^(?:https?://|mailto:|#|/|[a-zA-Z0-9_.\-/\\]+$)", re.IGNORECASE)
_TASK_OPEN_RE = re.compile(r"<li>\s*\[ \]\s*")
_TASK_DONE_RE = re.compile(r"<li>\s*\[[xX]\]\s*")
_AUTOLINK_RE = re.compile(r"(?<![\"'=/>])(https?://[^\s<>\")]+)")


class _SanitizingHtmlParser(HTMLParser):
    """Allowlist HTML filter preventing XSS, event handlers, and unsafe URI schemes."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._out: list[str] = []
        self._blocked_depth = 0

    def result(self) -> str:
        """Return sanitized HTML fragment."""
        return "".join(self._out)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in _BLOCKED_CONTENT_TAGS:
            self._blocked_depth += 1
            return
        if self._blocked_depth > 0 or lower not in _ALLOWED_TAGS:
            return
        safe_attrs = self._filter_attrs(lower, attrs)
        attr_str = "".join(f' {k}="{html.escape(v, quote=True)}"' for k, v in safe_attrs)
        self._out.append(f"<{lower}{attr_str}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if self._blocked_depth > 0 or lower not in _ALLOWED_TAGS:
            return
        safe_attrs = self._filter_attrs(lower, attrs)
        attr_str = "".join(f' {k}="{html.escape(v, quote=True)}"' for k, v in safe_attrs)
        self._out.append(f"<{lower}{attr_str}>")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in _BLOCKED_CONTENT_TAGS:
            self._blocked_depth = max(0, self._blocked_depth - 1)
            return
        if self._blocked_depth > 0 or lower not in _ALLOWED_TAGS or lower in _VOID_TAGS:
            return
        self._out.append(f"</{lower}>")

    def handle_data(self, data: str) -> None:
        if self._blocked_depth == 0:
            self._out.append(html.escape(data, quote=False))

    def handle_entityref(self, name: str) -> None:
        if self._blocked_depth == 0:
            self._out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._blocked_depth == 0:
            self._out.append(f"&#{name};")

    @staticmethod
    def _filter_attrs(tag: str, attrs: list[tuple[str, str | None]]) -> list[tuple[str, str]]:
        kept: list[tuple[str, str]] = []
        for raw_key, raw_val in attrs:
            key = raw_key.lower()
            val = raw_val or ""
            if key.startswith("on"):
                continue
            if tag == "a" and key == "href" and _SAFE_URL_RE.match(val.strip()):
                kept.append(("href", val.strip()))
            elif tag == "a" and key == "title":
                kept.append(("title", val))
            elif tag == "img" and key == "src" and _SAFE_URL_RE.match(val.strip()):
                # Block remote image tracking URLs; allow local relative paths only
                stripped = val.strip()
                if not stripped.lower().startswith(("http://", "https://", "javascript:", "data:")):
                    kept.append(("src", stripped))
            elif tag == "img" and key == "alt":
                kept.append(("alt", val))
            elif key == "class" and tag in {"li", "span", "code"}:
                kept.append(("class", val))
            elif tag == "table" and key in {"border", "cellspacing", "cellpadding"}:
                kept.append((key, val))
        return kept


def sanitize_html_fragment(fragment: str) -> str:
    """Filter raw HTML fragment through an explicit tag/attribute allowlist."""
    parser = _SanitizingHtmlParser()
    parser.feed(fragment)
    parser.close()
    return parser.result()


def build_preview_css(theme_name: str) -> str:
    """Build Qt6 QTextBrowser-compatible stylesheet synchronized with ThemePalette."""
    p = get_palette(theme_name)
    quote_bg = p.bg_elevated
    code_bg = p.bg_elevated
    return f"""
        body {{
            background-color: {p.bg_secondary};
            color: {p.text_primary};
            font-family: "Segoe UI", sans-serif;
            font-size: 13px;
            line-height: 1.55;
        }}
        h1, h2, h3, h4, h5, h6 {{
            color: {p.text_primary};
            margin-top: 14px;
            margin-bottom: 6px;
        }}
        h1 {{ font-size: 22px; border-bottom: 1px solid {p.border}; padding-bottom: 4px; }}
        h2 {{ font-size: 18px; border-bottom: 1px solid {p.border}; padding-bottom: 3px; }}
        h3 {{ font-size: 15px; }}
        p {{ margin: 6px 0 10px 0; }}
        a {{ color: {p.accent}; text-decoration: underline; }}
        code {{
            background-color: {code_bg};
            font-family: "Consolas", monospace;
            padding: 1px 4px;
        }}
        pre {{
            background-color: {code_bg};
            border: 1px solid {p.border};
            font-family: "Consolas", monospace;
            padding: 10px;
            margin: 8px 0;
            white-space: pre-wrap;
        }}
        blockquote {{
            background-color: {quote_bg};
            border-left: 4px solid {p.accent};
            color: {p.text_muted};
            padding: 6px 12px;
            margin: 8px 0;
        }}
        table {{
            border-collapse: collapse;
            border: 1px solid {p.border};
            margin: 10px 0;
            width: 100%;
        }}
        th {{
            background-color: {p.bg_elevated};
            color: {p.text_primary};
            border: 1px solid {p.border};
            padding: 6px 10px;
            text-align: left;
            font-weight: 600;
        }}
        td {{
            border: 1px solid {p.border};
            padding: 6px 10px;
        }}
        hr {{
            border: none;
            border-top: 1px solid {p.border};
            margin: 12px 0;
        }}
        .task-box-open {{ color: {p.text_muted}; font-weight: 700; }}
        .task-box-done {{ color: {p.success}; font-weight: 700; }}
        .task-done {{ color: {p.text_muted}; }}
    """


class MarkdownItRenderer:
    """Offline-first GFM renderer backed by ``markdown-it-py`` (zero QtWebEngine)."""

    def __init__(self) -> None:
        self._md = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable(
            ["table", "strikethrough"]
        )

    def render_body_html(self, markdown_text: str) -> str:
        """Render Markdown to sanitized HTML body fragment with task checkboxes."""
        raw_html = self._md.render(markdown_text)
        with_tasks = _TASK_OPEN_RE.sub(
            '<li class="task-item"><span class="task-box-open">&#9744;</span> ',
            raw_html,
        )
        with_tasks = _TASK_DONE_RE.sub(
            '<li class="task-item task-done"><span class="task-box-done">&#9745;</span> ',
            with_tasks,
        )
        with_tables = with_tasks.replace(
            "<table>",
            '<table border="1" cellspacing="0" cellpadding="6">',
        )
        return sanitize_html_fragment(with_tables)

    def render_html(self, markdown_text: str, *, theme_name: str) -> str:
        """Render full themed HTML5 document ready for QTextBrowser or HTML export."""
        body = self.render_body_html(markdown_text)
        css = build_preview_css(theme_name)
        return (
            "<!DOCTYPE html>"
            '<html><head><meta charset="utf-8">'
            f"<style>{css}</style>"
            f"</head><body>{body}</body></html>"
        )
