"""Markdown parsing and safe HTML rendering shared by all export targets."""

from __future__ import annotations

from dataclasses import dataclass, field
from html import escape

import nh3
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt
from markdown_it.token import Token

_MD = MarkdownIt("gfm-like", {"html": False, "linkify": False, "typographer": False})

# Defense in depth: markdown-it is configured with html=False, and nh3 enforces
# a strict tag/attribute allowlist on the rendered HTML.
_ALLOWED_TAGS = {
    "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6",
    "strong", "em", "s", "del", "code", "pre", "blockquote",
    "ul", "ol", "li", "table", "thead", "tbody", "tr", "th", "td",
    "a", "img", "span",
}
_ALLOWED_ATTRS = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title"},
    "code": {"class"},
    "th": {"align"},
    "td": {"align"},
}


@dataclass
class InlineRun:
    """A styled fragment of inline Markdown text."""

    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    strike: bool = False
    href: str = ""


@dataclass
class Block:
    """A structured Markdown block used by document builders."""

    kind: str
    level: int = 0
    text: str = ""
    runs: list[InlineRun] = field(default_factory=list)
    language: str = ""
    rows: list[list[str]] = field(default_factory=list)
    ordered: bool = False


def parse_markdown(source: str) -> list[Token]:
    """Parse Markdown into markdown-it tokens with GFM tables enabled."""
    return _MD.parse(source)


def inline_plain(token: Token) -> str:
    """Return the plain text of an inline token."""
    if token.type != "inline":
        return token.content
    parts: list[str] = []
    for child in token.children or []:
        if child.type == "text":
            parts.append(child.content)
        elif child.type == "code_inline":
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append(" ")
        elif child.type == "image":
            alt = next((c.content for c in child.children or [] if c.type == "text"), "")
            parts.append(alt)
    return "".join(parts).strip()


def inline_runs(token: Token) -> list[InlineRun]:
    """Flatten inline tokens into styled text runs for Office builders."""
    runs: list[InlineRun] = []
    bold = italic = code = strike = 0
    href = ""
    for child in token.children or []:
        t = child.type
        if t in ("strong_open", "s_open"):
            if t == "strong_open":
                bold += 1
            else:
                strike += 1
        elif t in ("em_open",):
            italic += 1
        elif t == "link_open":
            href = str(child.attrGet("href") or "")
        elif t in ("strong_close", "s_close"):
            if t == "strong_close":
                bold = max(0, bold - 1)
            else:
                strike = max(0, strike - 1)
        elif t == "em_close":
            italic = max(0, italic - 1)
        elif t == "link_close":
            href = ""
        elif t in ("text", "code_inline"):
            runs.append(
                InlineRun(
                    text=child.content,
                    bold=bold > 0,
                    italic=italic > 0,
                    code=code > 0 or t == "code_inline",
                    strike=strike > 0,
                    href=href,
                )
            )
        elif t in ("softbreak", "hardbreak"):
            runs.append(InlineRun(text=" "))
        elif t == "image":
            alt = next((c.content for c in child.children or [] if c.type == "text"), "")
            if alt:
                runs.append(InlineRun(text=f"[图片: {alt}]"))
    return runs


def _collect_table(tokens: list[Token], start: int) -> tuple[list[list[str]], int]:
    """Collect GFM table rows starting at a table_open token."""
    rows: list[list[str]] = []
    current: list[str] | None = None
    depth = 0
    i = start
    while i < len(tokens):
        tok = tokens[i]
        if tok.type == "table_open":
            depth += 1
        elif tok.type == "table_close":
            depth -= 1
            if depth == 0:
                return rows, i + 1
        elif depth == 1:
            if tok.type == "tr_open":
                current = []
            elif tok.type == "tr_close" and current is not None:
                rows.append(current)
                current = None
            elif tok.type == "inline" and current is not None:
                current.append(inline_plain(tok))
        i += 1
    return rows, i


def extract_blocks(tokens: list[Token]) -> list[Block]:
    """Convert a token stream into a flat list of structural blocks."""
    blocks: list[Block] = []
    list_stack: list[str] = []
    quote_depth = 0
    item_has_block: list[bool] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        t = tok.type
        if t in ("bullet_list_open", "ordered_list_open"):
            list_stack.append("bullet" if t == "bullet_list_open" else "ordered")
            i += 1
        elif t in ("bullet_list_close", "ordered_list_close"):
            if list_stack:
                list_stack.pop()
            i += 1
        elif t == "list_item_open":
            item_has_block.append(False)
            i += 1
        elif t == "list_item_close":
            if item_has_block:
                item_has_block.pop()
            i += 1
        elif t == "blockquote_open":
            quote_depth += 1
            i += 1
        elif t == "blockquote_close":
            quote_depth = max(0, quote_depth - 1)
            i += 1
        elif t == "heading_open":
            level = int(tok.tag[1]) if tok.tag.startswith("h") and tok.tag[1].isdigit() else 1
            if i + 1 < len(tokens) and tokens[i + 1].type == "inline":
                inline = tokens[i + 1]
                blocks.append(
                    Block(kind="heading", level=level, text=inline_plain(inline), runs=inline_runs(inline))
                )
                if item_has_block:
                    item_has_block[-1] = True
                i += 2
                continue
            i += 1
        elif t == "inline":
            if list_stack and item_has_block and not item_has_block[-1]:
                kind = list_stack[-1]
                level = len(list_stack)
                ordered = kind == "ordered"
                if item_has_block:
                    item_has_block[-1] = True
            elif quote_depth > 0:
                kind, level, ordered = "quote", quote_depth, False
            else:
                kind, level, ordered = "paragraph", 0, False
            blocks.append(
                Block(
                    kind=kind,
                    level=level,
                    text=inline_plain(tok),
                    runs=inline_runs(tok),
                    ordered=ordered,
                )
            )
            i += 1
        elif t in ("fence", "code_block"):
            lang = ""
            if t == "fence" and tok.info:
                lang = tok.info.strip().split()[0]
            blocks.append(Block(kind="code", language=lang, text=tok.content.rstrip("\n")))
            if item_has_block:
                item_has_block[-1] = True
            i += 1
        elif t == "hr":
            blocks.append(Block(kind="hr"))
            i += 1
        elif t == "table_open":
            rows, nxt = _collect_table(tokens, i)
            if rows:
                blocks.append(Block(kind="table", rows=rows))
                if item_has_block:
                    item_has_block[-1] = True
            i = nxt
        else:
            i += 1
    return blocks


def sanitize_html(raw_html: str) -> str:
    """Strip unsafe markup and any remote/local image references (SSRF defense)."""
    clean = nh3.clean(
        raw_html,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRS,
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer",
    )
    soup = BeautifulSoup(clean, "html.parser")
    for img in soup.find_all("img"):
        src = str(img.get("src") or "")
        # Only keep inline base64 images; remote or relative URLs are never fetched.
        if not src.startswith("data:image/"):
            img.decompose()
        elif "base64," not in src:
            img.decompose()
    return str(soup)


def markdown_to_html(source: str) -> str:
    """Render Markdown into safe HTML."""
    return sanitize_html(_MD.render(source))
