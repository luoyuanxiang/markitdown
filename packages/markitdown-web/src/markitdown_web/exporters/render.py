"""所有导出目标共用的 Markdown 解析与安全 HTML 渲染。

把 Markdown 先转成结构化的 ``Block`` 列表，再交给各格式 builder，
可以避免每种格式各自解析一遍；HTML 侧通过两层白名单保证输出安全。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html import escape

import nh3
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt
from markdown_it.token import Token

# 关闭 html 与 linkify：禁止原始 HTML 注入，也不自动把裸文本变成链接。
_MD = MarkdownIt("gfm-like", {"html": False, "linkify": False, "typographer": False})

# 纵深防御：markdown-it 已设 html=False，nh3 再对渲染结果执行严格的标签/属性白名单。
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
    """行内 Markdown 文本中的一个带样式片段。

    属性:
        text: 片段文本。
        bold: 是否加粗。
        italic: 是否斜体。
        code: 是否为行内代码。
        strike: 是否删除线。
        href: 所属链接地址，空串表示不在链接内。
    """

    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    strike: bool = False
    href: str = ""


@dataclass
class Block:
    """供各文档 builder 消费的结构化 Markdown 块。

    属性:
        kind: 块类型，如 ``heading`` / ``paragraph`` / ``code`` / ``table`` 等。
        level: 标题级别、列表嵌套深度或引用深度。
        text: 块的纯文本内容。
        runs: 带样式的行内片段列表。
        language: 代码块语言标识。
        rows: 表格的二维单元格文本。
        ordered: 是否为有序列表项。
    """

    kind: str
    level: int = 0
    text: str = ""
    runs: list[InlineRun] = field(default_factory=list)
    language: str = ""
    rows: list[list[str]] = field(default_factory=list)
    ordered: bool = False


def parse_markdown(source: str) -> list[Token]:
    """把 Markdown 解析为 markdown-it token 流（启用 GFM 表格）。

    参数:
        source: 原始 Markdown 文本。

    返回:
        按文档顺序排列的 ``Token`` 列表。
    """
    return _MD.parse(source)


def inline_plain(token: Token) -> str:
    """提取 inline token 的纯文本，丢弃所有样式标记。

    参数:
        token: 待提取的 token；非 inline 类型时直接返回其 ``content``。

    返回:
        去样式后的文本；图片以替代文字代替，换行以空格代替。
    """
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
    """把 inline token 树拍平为带样式的文本片段，供 Office builder 使用。

    用计数器而非布尔值跟踪加粗 / 斜体 / 删除线状态，以正确处理嵌套；
    链接地址在其开闭标签之间生效，图片降级为 ``[图片: 替代文字]``。

    参数:
        token: inline 类型的 token。

    返回:
        ``InlineRun`` 片段列表，顺序与原文档一致。
    """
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
    """从 ``table_open`` 位置开始收集 GFM 表格的所有行。

    参数:
        tokens: 完整 token 流。
        start: ``table_open`` 的索引。

    返回:
        ``(二维单元格文本列表, 表格结束后的下一个索引)``。
    """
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
    """把 token 流转换为扁平的结构块列表。

    用栈跟踪列表嵌套、引用深度与「列表项是否已含块级内容」，
    从而把列表项内的首段 inline 归为列表项而不是普通段落。

    参数:
        tokens: ``parse_markdown`` 产出的 token 流。

    返回:
        按文档顺序排列的 ``Block`` 列表。
    """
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
    """清洗 HTML，并剔除一切远程或相对路径的图片引用（SSRF 防御）。

    参数:
        raw_html: markdown-it 渲染出的原始 HTML。

    返回:
        仅保留白名单标签/属性、且图片只能是内联 base64 的安全 HTML。
    """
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
        # 只保留内联 base64 图片；远程或相对 URL 一律不抓取。
        if not src.startswith("data:image/"):
            img.decompose()
        elif "base64," not in src:
            img.decompose()
    return str(soup)


def markdown_to_html(source: str) -> str:
    """把 Markdown 渲染为安全的 HTML 片段。

    参数:
        source: 原始 Markdown 文本。

    返回:
        经 ``sanitize_html`` 清洗后的 HTML 字符串。
    """
    return sanitize_html(_MD.render(source))
