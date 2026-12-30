"""把 Markdown 构建为 PDF、DOCX、PPTX、XLSX 与独立 HTML 文件。

各 builder 统一消费 ``render.extract_blocks`` 产出的结构块，输出均为内存中的
字节串，不产生临时文件；PDF 与 HTML 共用同一套清洗后的渲染结果。
"""

from __future__ import annotations

from html import escape
from io import BytesIO

from .render import Block, extract_blocks, markdown_to_html, parse_markdown

# 打印 / PDF 用样式：A4 版面、中文字体栈与避免表格行跨页的约束。
_PAGE_CSS = """
@page { size: A4; margin: 18mm 16mm; }
@page :first { margin-top: 20mm; }
body { font-family: "Noto Sans CJK SC", "Noto Sans", "Microsoft YaHei", sans-serif;
  font-size: 11pt; line-height: 1.75; color: #1c2430; margin: 0; }
h1 { font-size: 20pt; margin: 0 0 14px; letter-spacing: -.02em; }
h2 { font-size: 15pt; margin: 22px 0 10px; padding-bottom: 6px; border-bottom: 1px solid #e2e8f0; }
h3 { font-size: 12.5pt; margin: 18px 0 8px; }
h4, h5, h6 { font-size: 11pt; margin: 14px 0 6px; }
p, li { margin: 6px 0; }
a { color: #0a9b74; text-decoration: none; }
code { font-family: "DejaVu Sans Mono", "Noto Sans Mono CJK SC", monospace;
  font-size: .9em; background: #f4f6f8; padding: 1px 5px; border-radius: 4px; }
pre { background: #f6f8fa; border: 1px solid #e2e8f0; border-radius: 8px;
  padding: 12px 14px; white-space: pre-wrap; word-break: break-word;
  break-inside: avoid; page-break-inside: avoid; }
pre code { background: transparent; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 14px 0; font-size: 10pt; }
th, td { border: 1px solid #d9e0e8; padding: 7px 10px; text-align: left; vertical-align: top; }
th { background: #f1f5f9; font-weight: 600; }
tr { break-inside: avoid; page-break-inside: avoid; }
blockquote { margin: 12px 0; padding: 8px 14px; border-left: 3px solid #0a9b74;
  background: #ecfaf5; color: #334155; }
hr { border: 0; border-top: 1px solid #e2e8f0; margin: 20px 0; }
img { max-width: 100%; }
"""

# 独立 HTML 的屏幕样式；打印时自动收敛为纯净版式。
_SCREEN_CSS = """
:root { color-scheme: light; }
body { background: #f7f9fa; padding: 32px 16px; }
main { max-width: 860px; margin: 0 auto; background: #fff; border: 1px solid #e2e8f0;
  border-radius: 14px; padding: 40px 48px; box-shadow: 0 6px 28px rgba(15, 23, 42, .05); }
@media print {
  body { background: #fff; padding: 0; }
  main { border: 0; border-radius: 0; padding: 0; max-width: none; box-shadow: none; }
}
"""


def standalone_html(markdown: str, title: str = "Markdown 导出", for_pdf: bool = False) -> str:
    """生成自包含且已清洗的 HTML 文档。

    参数:
        markdown: 原始 Markdown 文本。
        title: 文档标题，会做 HTML 转义。
        for_pdf: 为真时只使用打印样式，供 WeasyPrint 渲染。

    返回:
        完整的 HTML 文档字符串，不含任何外部资源引用。
    """
    body = markdown_to_html(markdown)
    css = _PAGE_CSS + ("" if for_pdf else _SCREEN_CSS)
    return (
        "<!doctype html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
        f"<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>{escape(title)}</title>\n<style>{css}</style>\n</head>\n<body>\n"
        f"<main class=\"markdown-body\">{body}</main>\n</body>\n</html>\n"
    )


def build_pdf(markdown: str, title: str = "Markdown 导出") -> bytes:
    """用 WeasyPrint 把 Markdown 渲染为 PDF，且完全不加载外部资源。

    参数:
        markdown: 原始 Markdown 文本。
        title: 文档标题。

    返回:
        PDF 文件字节串。
    """
    from weasyprint import HTML

    def _block_network(_url: str, _timeout: float) -> dict[str, object]:
        """自定义 url_fetcher：对任何外部资源请求返回空内容。"""
        return {"string": b"", "mime_type": "text/plain"}

    doc = HTML(string=standalone_html(markdown, title, for_pdf=True), url_fetcher=_block_network)
    return doc.write_pdf()


def build_html(markdown: str, title: str = "Markdown 导出") -> bytes:
    """生成独立 HTML 下载文件。

    参数:
        markdown: 原始 Markdown 文本。
        title: 文档标题。

    返回:
        UTF-8 编码的 HTML 字节串。
    """
    return standalone_html(markdown, title).encode("utf-8")


def _add_runs(paragraph, runs) -> None:
    """把带样式的行内片段写入 python-docx 段落。

    参数:
        paragraph: 目标段落对象。
        runs: ``InlineRun`` 片段列表。
    """
    for run in runs:
        piece = paragraph.add_run(run.text)
        piece.bold = run.bold
        piece.italic = run.italic
        piece.font.strike = run.strike
        if run.code:
            piece.font.name = "Courier New"


def _shade(paragraph, fill: str = "F3F5F7") -> None:
    """为 python-docx 段落添加底纹，用于代码块与引用块。

    参数:
        paragraph: 目标段落对象。
        fill: 十六进制底色值。
    """
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    paragraph._p.get_or_add_pPr().append(shd)


def build_docx(markdown: str, _title: str = "Markdown 导出") -> bytes:
    """把结构块写入 Word 文档。

    标题、列表、引用、代码块、表格与分隔线分别映射到对应的 Word 元素；
    代码块逐行成段并加底纹，表格首行加粗。

    参数:
        markdown: 原始 Markdown 文本。
        _title: 预留的标题参数，当前 Word 构建不使用。

    返回:
        DOCX 文件字节串。
    """
    from docx import Document
    from docx.shared import Pt
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    doc = Document()
    blocks = extract_blocks(parse_markdown(markdown))
    for block in blocks:
        if block.kind == "heading":
            doc.add_heading(block.text, level=max(1, min(block.level, 9)))
        elif block.kind in ("paragraph", "bullet", "ordered", "quote"):
            if block.kind == "bullet":
                p = doc.add_paragraph(style="List Bullet")
            elif block.kind == "ordered":
                p = doc.add_paragraph(style="List Number")
            else:
                p = doc.add_paragraph()
            if block.kind in ("bullet", "ordered") and block.level > 1:
                p.paragraph_format.left_indent = Pt(18 * (block.level - 1))
            if block.kind == "quote":
                p.paragraph_format.left_indent = Pt(18)
                _shade(p, "ECFAF5")
            _add_runs(p, block.runs)
        elif block.kind == "code":
            for line in block.text.splitlines() or [""]:
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(0)
                run = p.add_run(line)
                run.font.name = "Courier New"
                run.font.size = Pt(9)
                _shade(p)
        elif block.kind == "table":
            cols = max(len(row) for row in block.rows)
            table = doc.add_table(rows=len(block.rows), cols=cols)
            table.style = "Table Grid"
            for r, row in enumerate(block.rows):
                for c in range(cols):
                    cell = table.cell(r, c)
                    cell.text = row[c] if c < len(row) else ""
                    if r == 0:
                        for p in cell.paragraphs:
                            for run in p.runs:
                                run.bold = True
        elif block.kind == "hr":
            p = doc.add_paragraph()
            p_bdr = OxmlElement("w:pBdr")
            bottom = OxmlElement("w:bottom")
            bottom.set(qn("w:val"), "single")
            bottom.set(qn("w:sz"), "6")
            bottom.set(qn("w:color"), "CBD5E1")
            p_bdr.append(bottom)
            p._p.get_or_add_pPr().append(p_bdr)
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def _new_slide(prs, title: str):
    """创建一张空白版式幻灯片，并放置标题框与正文框。

    参数:
        prs: ``Presentation`` 对象。
        title: 标题文字，为空时使用「文档」。

    返回:
        ``(幻灯片对象, 正文文本框)`` 二元组。
    """
    from pptx.util import Inches, Pt

    slide = prs.slides.add_slide(prs.slide_layouts[6])
    title_box = slide.shapes.add_textbox(Inches(0.7), Inches(0.5), Inches(11.9), Inches(0.9))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = title or "文档"
    run.font.size = Pt(26)
    run.font.bold = True
    body = slide.shapes.add_textbox(Inches(0.7), Inches(1.55), Inches(11.9), Inches(5.4))
    body.text_frame.word_wrap = True
    return slide, body.text_frame


def _add_bullet(tf, text: str, level: int = 0, size: int = 15) -> None:
    """向幻灯片正文框追加一条项目符号。

    参数:
        tf: 正文文本框。
        text: 条目文字。
        level: 缩进层级（1 起）。
        size: 字号（磅）。
    """
    from pptx.util import Pt

    p = tf.paragraphs[0] if (len(tf.paragraphs) == 1 and not tf.paragraphs[0].text) else tf.add_paragraph()
    p.level = max(0, min(level - 1, 4))
    p.space_after = Pt(6)
    run = p.add_run()
    run.text = ("• " if p.level == 0 else "- ") + text
    run.font.size = Pt(size)


def _add_pptx_table(slide, rows: list[list[str]], top_inches: float) -> None:
    """在幻灯片指定纵向位置绘制一张表格。

    参数:
        slide: 目标幻灯片。
        rows: 二维单元格文本。
        top_inches: 表格顶部距页面上沿的英寸数。
    """
    from pptx.util import Inches, Pt

    cols = max(len(row) for row in rows)
    shape = slide.shapes.add_table(
        len(rows), cols, Inches(0.7), Inches(top_inches), Inches(11.9), Inches(0.4 * len(rows) + 0.2)
    )
    table = shape.table
    for r, row in enumerate(rows):
        for c in range(cols):
            cell = table.cell(r, c)
            cell.text = row[c] if c < len(row) else ""
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(10)
                    run.font.bold = r == 0


def build_pptx(markdown: str, title: str = "文档") -> bytes:
    """把 Markdown 拆分为多张 16:9 幻灯片。

    一二级标题开启新页，正文以项目符号呈现，代码块与表格按容量自动分页，
    避免单页内容溢出；长表格每 10 行切一块。

    参数:
        markdown: 原始 Markdown 文本。
        title: 演示文稿标题，用于续页命名。

    返回:
        PPTX 文件字节串。
    """
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blocks = extract_blocks(parse_markdown(markdown))
    _, tf = _new_slide(prs, title)
    bullet_count = 0
    table_count = 0

    for block in blocks:
        if block.kind == "heading" and block.level <= 2:
            _, tf = _new_slide(prs, block.text)
            bullet_count = 0
            table_count = 0
        elif block.kind in ("paragraph", "bullet", "ordered", "quote"):
            if bullet_count >= 9:
                _, tf = _new_slide(prs, f"{title}（续）")
                bullet_count = 0
                table_count = 0
            if block.text:
                _add_bullet(tf, block.text, block.level if block.kind in ("bullet", "ordered") else 0)
                bullet_count += 1
        elif block.kind == "code":
            if bullet_count >= 7:
                _, tf = _new_slide(prs, f"{title}（续）")
                bullet_count = 0
                table_count = 0
            box = tf if bullet_count == 0 else None
            if box is None:
                _, tf = _new_slide(prs, f"{title}（续）")
                box = tf
                bullet_count = 0
                table_count = 0
            p = box.paragraphs[0] if (len(box.paragraphs) == 1 and not box.paragraphs[0].text) else box.add_paragraph()
            run = p.add_run()
            run.text = block.text[:1200]
            run.font.name = "Courier New"
            run.font.size = Pt(11)
            bullet_count += 3
        elif block.kind == "table" and block.rows:
            slide = prs.slides[-1]
            for start in range(0, len(block.rows), 10):
                chunk = block.rows[start : start + 10]
                if table_count >= 2 or (bullet_count > 4 and table_count >= 1):
                    _, tf = _new_slide(prs, f"{title}（表格续）")
                    bullet_count = 0
                    table_count = 0
                    slide = prs.slides[-1]
                _add_pptx_table(slide, chunk, 1.6 + table_count * 3.4)
                table_count += 1

    out = BytesIO()
    prs.save(out)
    return out.getvalue()


def build_xlsx(markdown: str, _title: str = "Markdown 导出") -> bytes:
    """把 Markdown 中的表格与标题写入 Excel 工作簿。

    每张表格一个工作表；存在标题时追加「文档大纲」；既无表格也无标题时
    退化为「文档内容」工作表，逐块列出类型与内容。

    参数:
        markdown: 原始 Markdown 文本。
        _title: 预留的标题参数，当前 Excel 构建不使用。

    返回:
        XLSX 文件字节串。
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)
    blocks = extract_blocks(parse_markdown(markdown))
    tables = [b for b in blocks if b.kind == "table" and b.rows]
    header_font = Font(bold=True, color="0F172A")
    header_fill = PatternFill("solid", fgColor="EEF2F6")

    def _write_table(ws, rows: list[list[str]]) -> None:
        """把二维单元格文本写入工作表，并冻结首行、按内容估算列宽。"""
        for r, row in enumerate(rows, start=1):
            for c, value in enumerate(row, start=1):
                cell = ws.cell(row=r, column=c, value=value)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if r == 1:
                    cell.font = header_font
                    cell.fill = header_fill
        ws.freeze_panes = "A2"
        for c in range(1, max((len(row) for row in rows), default=1) + 1):
            longest = max((len(str(row[c - 1])) for row in rows if c <= len(row)), default=8)
            ws.column_dimensions[get_column_letter(c)].width = min(max(longest * 1.3 + 3, 10), 48)

    for idx, block in enumerate(tables, start=1):
        ws = wb.create_sheet(f"表格 {idx}"[:31])
        _write_table(ws, block.rows)

    headings = [(b.level, b.text) for b in blocks if b.kind == "heading" and b.text]
    if headings:
        ws = wb.create_sheet("文档大纲")
        ws.append(["层级", "标题"])
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
        for level, text in headings:
            ws.append([f"H{level}", text])
        ws.column_dimensions["A"].width = 10
        ws.column_dimensions["B"].width = 80
        ws.freeze_panes = "A2"

    if not wb.sheetnames:
        ws = wb.create_sheet("文档内容")
        ws.append(["类型", "内容"])
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
        for block in blocks:
            if block.text or block.rows:
                ws.append([block.kind, block.text or " | ".join(block.rows[0])])
        ws.column_dimensions["A"].width = 14
        ws.column_dimensions["B"].width = 100
        ws.freeze_panes = "A2"

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


# 格式键到 builder 函数的分发表，与 ``EXPORT_FORMATS`` 保持一致。
_BUILDERS = {
    "pdf": build_pdf,
    "docx": build_docx,
    "pptx": build_pptx,
    "xlsx": build_xlsx,
    "html": build_html,
}


def build_export(markdown: str, fmt: str, title: str = "Markdown 导出") -> bytes:
    """按格式标识分派到对应的导出 builder。

    参数:
        markdown: 原始 Markdown 文本。
        fmt: 导出格式键。
        title: 文档标题。

    返回:
        目标格式的文件字节串。

    抛出:
        ValueError: 格式不在 ``_BUILDERS`` 中时抛出。
    """
    builder = _BUILDERS.get(fmt)
    if builder is None:
        raise ValueError(f"不支持的导出格式: {fmt}")
    return builder(markdown, title)
