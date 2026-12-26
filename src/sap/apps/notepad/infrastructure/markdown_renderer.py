"""GFM Markdown renderer with strict HTML sanitization, Task Cards, and ThemePalette CSS."""

from __future__ import annotations

import html
import re
import secrets
from dataclasses import dataclass, field, replace
from functools import lru_cache
from html.parser import HTMLParser
from typing import TYPE_CHECKING

from sap.presentation.themes import get_palette

if TYPE_CHECKING:
    from markdown_it import MarkdownIt

# Heavy MarkdownIt parser is imported lazily on first MarkdownItRenderer initialization.

_ALLOWED_TAGS = frozenset(
    {
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "p",
        "div",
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
_SAFE_URL_RE = re.compile(
    r"^(?:https?://\S+|mailto:[^\s]+|#[^\s]*|(?![a-zA-Z][a-zA-Z0-9+.-]*:)[^\x00-\x1f<>\"']+)$",
    re.IGNORECASE,
)
_SAFE_CLASS_RE = re.compile(r"^[a-zA-Z0-9_\- ]+$")
_SAFE_DIGITS_RE = re.compile(r"^\d{1,4}(?:%)?$")
_SAFE_ALIGN_RE = re.compile(r"^(?:left|right|center|justify|top|middle|bottom)$", re.IGNORECASE)
_TASK_PREFIX_RE = re.compile(r"^\s*(?:<p>\s*)?\[([ xX])\]\s*(.*)$", re.DOTALL)
_SINGLE_P_RE = re.compile(r"^\s*<p>((?:(?!</p>).)*)</p>\s*$", re.DOTALL)
_FENCE_LINE_RE = re.compile(r"^\s*(?:>\s*)*(```|~~~)")
_STRUCTURAL_LINE_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|>\s*|#{1,6}\s+|\|)")


@dataclass(slots=True)
class _ListItemData:
    kind: str  # "bullet" | "ordered" | "task"
    marker: str
    done: bool
    body_html: str
    sub_lists: list[str] = field(default_factory=list)


@dataclass(slots=True)
class _ListContext:
    tag: str  # "ul" | "ol"
    depth: int
    counter: int = 1
    items: list[_ListItemData] = field(default_factory=list)
    active_buf: list[str] | None = None
    active_sub_lists: list[str] = field(default_factory=list)


class _SafeQtListHtmlTransformer(HTMLParser):
    """Single-pass XSS-sanitizing ``<ul>/<ol>`` transformer emitting spaced lists & Task Cards."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._root_out: list[str] = []
        self._stack: list[_ListContext] = []
        self._blocked_depth = 0

    def result(self) -> str:
        """Return sanitized and transformed HTML fragment."""
        return "".join(self._root_out)

    def _emit_html(self, fragment: str) -> None:
        if not self._stack:
            self._root_out.append(fragment)
            return
        top = self._stack[-1]
        if top.active_buf is not None:
            top.active_buf.append(fragment)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in _BLOCKED_CONTENT_TAGS:
            self._blocked_depth += 1
            return
        if self._blocked_depth > 0 or lower not in _ALLOWED_TAGS:
            return
        if lower in {"ul", "ol"}:
            start = 1
            if lower == "ol":
                for k, v in attrs:
                    if k.lower() == "start" and v and v.isdigit():
                        start = max(1, int(v))
            self._stack.append(_ListContext(tag=lower, depth=len(self._stack), counter=start))
            return

        if lower == "li" and self._stack:
            top = self._stack[-1]
            top.active_buf = []
            top.active_sub_lists = []
            return

        safe_attrs = _SanitizingHtmlParser._filter_attrs(lower, attrs)
        attr_str = "".join(f' {k}="{html.escape(v, quote=True)}"' for k, v in safe_attrs)
        self._emit_html(f"<{lower}{attr_str}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if self._blocked_depth > 0 or lower not in _ALLOWED_TAGS:
            return
        safe_attrs = _SanitizingHtmlParser._filter_attrs(lower, attrs)
        attr_str = "".join(f' {k}="{html.escape(v, quote=True)}"' for k, v in safe_attrs)
        self._emit_html(f"<{lower}{attr_str}>")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in _BLOCKED_CONTENT_TAGS:
            self._blocked_depth = max(0, self._blocked_depth - 1)
            return
        if self._blocked_depth > 0 or lower not in _ALLOWED_TAGS:
            return
        if lower == "li" and self._stack:
            top = self._stack[-1]
            raw_body = "".join(top.active_buf or []).strip()
            sub_lists = list(top.active_sub_lists)
            top.active_buf = None
            top.active_sub_lists = []

            single_p = _SINGLE_P_RE.match(raw_body)
            if single_p:
                raw_body = single_p.group(1).strip()

            task_match = _TASK_PREFIX_RE.match(raw_body)
            if task_match:
                done = task_match.group(1).lower() == "x"
                body_html = task_match.group(2).strip()
                if raw_body.lstrip().startswith("<p>") and body_html.endswith("</p>"):
                    body_html = body_html[:-4].strip()
                top.items.append(
                    _ListItemData(
                        kind="task",
                        marker="",
                        done=done,
                        body_html=body_html,
                        sub_lists=sub_lists,
                    )
                )
            else:
                if top.tag == "ol":
                    marker = f"{top.counter}."
                    top.counter += 1
                    kind = "ordered"
                else:
                    marker = "&bull;" if top.depth == 0 else "&#9702;"
                    kind = "bullet"
                top.items.append(
                    _ListItemData(
                        kind=kind,
                        marker=marker,
                        done=False,
                        body_html=raw_body,
                        sub_lists=sub_lists,
                    )
                )
            return

        if lower in {"ul", "ol"} and self._stack:
            ctx = self._stack.pop()
            rendered = self._render_list_context(ctx)
            if self._stack and self._stack[-1].active_buf is not None:
                self._stack[-1].active_sub_lists.append(rendered)
            elif self._stack:
                self._emit_html(rendered)
            else:
                self._root_out.append(rendered)
            return

        if lower not in _VOID_TAGS:
            self._emit_html(f"</{lower}>")

    def handle_data(self, data: str) -> None:
        if self._blocked_depth == 0:
            self._emit_html(html.escape(data, quote=False))

    def handle_entityref(self, name: str) -> None:
        if self._blocked_depth == 0:
            self._emit_html(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._blocked_depth == 0:
            self._emit_html(f"&#{name};")

    @staticmethod
    def _render_list_context(ctx: _ListContext) -> str:
        if not ctx.items:
            return ""
        chunks: list[str] = []
        idx = 0
        while idx < len(ctx.items):
            is_task = ctx.items[idx].kind == "task"
            group: list[_ListItemData] = []
            while idx < len(ctx.items) and (ctx.items[idx].kind == "task") == is_task:
                group.append(ctx.items[idx])
                idx += 1

            if is_task:
                cards: list[str] = []
                for item in group:
                    card_cls = "md-task-card md-task-card-done" if item.done else "md-task-card"
                    box_cls = "md-task-box-done" if item.done else "md-task-box-open"
                    span_cls = "task-box-done" if item.done else "task-box-open"
                    glyph = "&#9745;" if item.done else "&#9744;"
                    body_cls = "md-task-body-done" if item.done else "md-task-body-open"
                    text_html = (
                        f'<span class="task-done-text">{item.body_html}</span>'
                        if item.done
                        else item.body_html
                    )
                    nested = "".join(item.sub_lists)
                    cards.append(
                        f'<table class="{card_cls}" border="0" '
                        'cellspacing="0" cellpadding="0" width="100%">'
                        "<tr>"
                        f'<td width="32" align="center" valign="middle" class="{box_cls}">'
                        f'<span class="{span_cls}">{glyph}</span></td>'
                        f'<td valign="middle" class="{body_cls}">{text_html}{nested}</td>'
                        "</tr>"
                        "</table>"
                    )
                chunks.append('<div class="md-task-list">' + "".join(cards) + "</div>")
            else:
                rows: list[str] = []
                for item in group:
                    nested = "".join(item.sub_lists)
                    rows.append(
                        "<tr>"
                        f'<td width="48" valign="top" class="md-list-marker">{item.marker}</td>'
                        f'<td valign="top" class="md-list-body">{item.body_html}{nested}</td>'
                        "</tr>"
                    )
                chunks.append(
                    '<table class="md-list" border="0" cellspacing="0" cellpadding="2">'
                    + "".join(rows)
                    + "</table>"
                )
        return "".join(chunks)


_QtListHtmlTransformer = _SafeQtListHtmlTransformer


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
            elif (
                key == "class"
                and tag in {"li", "span", "code", "p", "div", "table", "tr", "td", "th"}
                and _SAFE_CLASS_RE.match(val)
            ):
                kept.append(("class", val))
            elif (
                tag == "table"
                and key in {"border", "cellspacing", "cellpadding", "width"}
                and _SAFE_DIGITS_RE.match(val.strip())
            ):
                kept.append((key, val.strip()))
            elif tag in {"td", "th"} and key == "width" and _SAFE_DIGITS_RE.match(val.strip()):
                kept.append(("width", val.strip()))
            elif (
                tag in {"td", "th"}
                and key in {"align", "valign"}
                and _SAFE_ALIGN_RE.match(val.strip())
            ):
                kept.append((key, val.strip().lower()))
        return kept


def sanitize_html_fragment(fragment: str) -> str:
    """Filter raw HTML fragment through an explicit tag/attribute allowlist."""
    parser = _SanitizingHtmlParser()
    parser.feed(fragment)
    parser.close()
    return parser.result()


def _preprocess_word_indents(markdown_text: str, sentinel: str) -> str:
    """Preserve Word-style leading Tab indentation on paragraphs outside fences/lists."""
    lines = markdown_text.splitlines()
    out: list[str] = []
    in_fence = False
    fence_char = ""

    for line in lines:
        fence_m = _FENCE_LINE_RE.match(line)
        if fence_m:
            marker = fence_m.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
            elif marker[0] == fence_char:
                in_fence = False
                fence_char = ""
            out.append(line)
            continue

        if in_fence or not line.startswith("\t") or _STRUCTURAL_LINE_RE.match(line):
            out.append(line)
            continue

        tab_count = 0
        while tab_count < len(line) and line[tab_count] == "\t":
            tab_count += 1
        rest = line[tab_count:].lstrip(" ")
        if not rest:
            out.append("")
            continue
        level = min(4, tab_count)
        if out and out[-1] != "":
            out.append("")
        out.append(f"{sentinel}{level}:{rest}")
        out.append("")

    result = "\n".join(out)
    if markdown_text.endswith("\n"):
        result += "\n"
    return result


@lru_cache(maxsize=64)
def build_preview_css(
    theme_name: str,
    *,
    for_pdf: bool = False,
    zoom_percent: int = 100,
    line_spacing: float = 1.6,
) -> str:
    """Build Qt6 QTextBrowser/QPdfWriter CSS synchronized with ThemePalette and zoom."""
    paper = theme_name == "paper" and not for_pdf
    p = get_palette("light" if for_pdf or paper else theme_name)
    if paper:
        p = replace(p, text_primary="#332d27", bg_elevated="#f5f0e7", accent="#954326")
    body_font = "Georgia, serif" if paper else '"Segoe UI", sans-serif'
    is_dark = p.name == "dark" and not for_pdf
    preview_bg = "#fffdf7" if paper else "#151d25" if is_dark else "#ffffff"
    quote_bg = "#fae3d1" if paper else p.bg_elevated
    code_bg = p.bg_elevated
    muted_border = "#243047" if is_dark else "#e2e8f0"
    zebra_bg = "#141b2c" if is_dark else "#f8fafc"
    card_open_bg = "#182235" if is_dark else "#f8fafc"
    card_open_border = "#28354f" if is_dark else "#e2e8f0"
    card_done_bg = "#14212b" if is_dark else "#f0fdf4"
    card_done_border = "#1f473d" if is_dark else "#bbf7d0"

    if for_pdf:
        body_fs = "13pt"
        h1_fs = "16pt"
        h_other_fs = "14pt"
        code_fs = "11.5pt"
        task_icon_fs = "14pt"
        indent_unit = "36pt"
        indent_2 = "72pt"
        indent_3 = "108pt"
        indent_4 = "144pt"
        line_h = "1.55"
        h3_fs = h_other_fs
        h4_fs = h_other_fs
    else:
        scale = max(50, min(250, int(zoom_percent))) / 100.0
        body_fs = f"{max(7, round(14 * scale))}px"
        h1_fs = f"{max(12, round(24 * scale))}px"
        h_other_fs = f"{max(10, round(19 * scale))}px"
        h3_fs = f"{max(9, round(16 * scale))}px"
        h4_fs = f"{max(7, round(14 * scale))}px"
        code_fs = f"{max(7, round(13 * scale))}px"
        task_icon_fs = f"{max(8, round(16 * scale))}px"
        indent_unit = f"{max(20, round(48 * scale))}px"
        indent_2 = f"{max(40, round(96 * scale))}px"
        indent_3 = f"{max(60, round(144 * scale))}px"
        indent_4 = f"{max(80, round(192 * scale))}px"
        line_h = f"{max(1.0, min(2.0, float(line_spacing))):.2f}"

    return f"""
        body {{
            background-color: {preview_bg};
            color: {p.text_primary};
            font-family: {body_font};
            font-size: {body_fs};
            line-height: {line_h};
        }}
        h1, h2, h3, h4, h5, h6 {{
            color: {p.text_primary};
            font-weight: 700;
            margin-top: 18px;
            margin-bottom: 8px;
        }}
        h1 {{ font-size: {h1_fs}; border-bottom: 1px solid {muted_border}; padding-bottom: 6px; }}
        h2 {{
            font-size: {h_other_fs};
            border-bottom: 1px solid {muted_border};
            padding-bottom: 4px;
        }}
        h3 {{ font-size: {h3_fs}; }}
        h4, h5, h6 {{ font-size: {h4_fs}; color: {p.text_primary if for_pdf else p.text_muted}; }}
        p, li, td, th, blockquote {{ font-size: {body_fs}; }}
        p {{ margin: 8px 0 12px 0; }}
        p.md-indent-1 {{ margin-left: {indent_unit}; }}
        p.md-indent-2 {{ margin-left: {indent_2}; }}
        p.md-indent-3 {{ margin-left: {indent_3}; }}
        p.md-indent-4 {{ margin-left: {indent_4}; }}
        ul, ol {{ margin: 6px 0 12px 0; padding-left: 22px; }}
        li {{ margin: 3px 0; }}
        a {{ color: {p.accent}; text-decoration: none; }}
        code {{
            background-color: {code_bg};
            color: {"#fbbf24" if is_dark else "#b45309"};
            font-family: "Consolas", monospace;
            font-size: {code_fs};
            padding: 2px 5px;
        }}
        pre {{
            background-color: {code_bg};
            border: 1px solid {muted_border};
            font-family: "Consolas", monospace;
            font-size: {code_fs};
            line-height: 1.5;
            padding: 12px 14px;
            margin: 12px 0;
            white-space: pre-wrap;
        }}
        blockquote {{
            background-color: {quote_bg};
            border-left: 3px solid {p.accent};
            color: {p.text_muted};
            padding: 8px 14px;
            margin: 12px 0;
        }}
        table.md-table {{
            border-collapse: collapse;
            border: 1px solid {p.border};
            margin: 14px 0;
            width: 100%;
        }}
        table.md-table th {{
            background-color: {p.bg_elevated};
            color: {p.text_primary};
            border: 1px solid {p.border};
            padding: 8px 12px;
            text-align: left;
            font-weight: 600;
        }}
        table.md-table td {{
            border: 1px solid {muted_border};
            background-color: {zebra_bg};
            padding: 7px 12px;
        }}
        table.md-list {{
            border: none;
            border-collapse: collapse;
            margin: 6px 0 10px 0;
        }}
        td.md-list-marker {{
            border: none;
            background-color: transparent;
            color: {p.accent};
            font-weight: 700;
            padding: 3px 0;
        }}
        td.md-list-body {{
            border: none;
            background-color: transparent;
            color: {p.text_primary};
            padding: 3px 0;
        }}
        div.md-task-list {{
            margin: 8px 0 12px 0;
        }}
        table.md-task-card {{
            border-collapse: collapse;
            border: 1px solid {card_open_border};
            background-color: {card_open_bg};
            margin: 4px 0;
        }}
        table.md-task-card-done {{
            border: 1px solid {card_done_border};
            background-color: {card_done_bg};
        }}
        td.md-task-box-open {{
            border: none;
            border-left: 3px solid {p.accent};
            background-color: {card_open_bg};
            padding: 7px 4px 7px 10px;
        }}
        td.md-task-box-done {{
            border: none;
            border-left: 3px solid {p.success};
            background-color: {card_done_bg};
            padding: 7px 4px 7px 10px;
        }}
        td.md-task-body-open {{
            border: none;
            background-color: {card_open_bg};
            color: {p.text_primary};
            padding: 7px 12px 7px 6px;
        }}
        td.md-task-body-done {{
            border: none;
            background-color: {card_done_bg};
            color: {p.text_muted};
            padding: 7px 12px 7px 6px;
        }}
        hr {{
            border: none;
            border-top: 1px solid {muted_border};
            margin: 18px 0;
        }}
        .task-box-open {{ color: {p.accent}; font-weight: 700; font-size: {task_icon_fs}; }}
        .task-box-done {{ color: {p.success}; font-weight: 700; font-size: {task_icon_fs}; }}
        .task-done-text {{ text-decoration: line-through; color: {p.text_muted}; }}
    """


class MarkdownItRenderer:
    """Offline-first GFM renderer backed by ``markdown-it-py`` (zero QtWebEngine)."""

    def __init__(self) -> None:
        self._md: MarkdownIt | None = None

    def _get_md(self) -> MarkdownIt:
        if self._md is None:
            from markdown_it import MarkdownIt

            self._md = (
                MarkdownIt("commonmark", {"html": False, "breaks": True})
                .enable(["table", "strikethrough"])
                .disable("code")
            )
        return self._md

    def render_body_html(self, markdown_text: str) -> str:
        """Render Markdown to sanitized HTML body fragment with spaced lists & Task Cards."""
        sentinel = f"SAPIND{secrets.token_hex(4)}_"
        prepared = _preprocess_word_indents(markdown_text, sentinel)
        md = self._get_md()
        raw_html = md.render(prepared)
        with_tables = raw_html.replace(
            "<table>",
            '<table class="md-table" border="1" cellspacing="0" cellpadding="6">',
        )
        transformer = _SafeQtListHtmlTransformer()
        transformer.feed(with_tables)
        transformer.close()
        transformed = transformer.result()
        return re.sub(
            rf"<p>{re.escape(sentinel)}([1-4]):",
            r'<p class="md-indent-\1">',
            transformed,
        )

    def render_html(
        self,
        markdown_text: str,
        *,
        theme_name: str,
        for_pdf: bool = False,
        zoom_percent: int = 100,
        line_spacing: float = 1.6,
    ) -> str:
        """Render full themed HTML5 document ready for QTextBrowser, HTML export, or PDF."""
        body = self.render_body_html(markdown_text)
        css = build_preview_css(
            theme_name,
            for_pdf=for_pdf,
            zoom_percent=zoom_percent,
            line_spacing=line_spacing,
        )
        return (
            "<!DOCTYPE html>"
            '<html><head><meta charset="utf-8">'
            f"<style>{css}</style>"
            f"</head><body>{body}</body></html>"
        )
