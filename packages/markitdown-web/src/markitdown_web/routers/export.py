"""反向导出接口：Markdown -> PDF / DOCX / PPTX / XLSX / HTML。"""

from __future__ import annotations

import asyncio
from urllib.parse import quote

from fastapi import APIRouter, Request, Response

from ..config import EXPORT_FORMATS, SETTINGS
from ..converters.guard import WebError
from ..exporters.builder import build_export
from ..schemas import ExportRequest

router = APIRouter(prefix="/api/export", tags=["export"])


def _safe_stem(raw: str) -> str:
    """从客户端文件名派生安全、可读的导出文件名主干。

    剥离路径片段、控制字符与 Windows 非法字符，并去掉 Markdown 类扩展名，
    避免文件名被拼接进 ``Content-Disposition`` 后产生头部注入。

    参数:
        raw: 客户端提供的原始文件名。

    返回:
        截断到 120 字符的干净主干；为空时回退为 ``document``。
    """
    name = raw.replace("\\", "/").split("/")[-1].strip()
    for ch in ('\x00', '\r', '\n', '"', "'", ":", "*", "?", "<", ">", "|"):
        name = name.replace(ch, "")
    if name.lower().endswith((".md", ".markdown", ".txt")):
        name = name.rsplit(".", 1)[0]
    name = name.strip(" .")[:120]
    return name or "document"


@router.post("")
async def export_markdown(body: ExportRequest, request: Request) -> Response:
    """把 Markdown 导出为指定格式的下载文件。

    先在路由层校验大小与格式，再把耗时的文档构建放进线程池；
    下载文件名同时以 ASCII 转义与 ``filename*=UTF-8`` 两种形式给出，
    兼顾不同浏览器对中文文件名的处理。

    参数:
        body: 含 Markdown、目标格式与原始文件名的请求体。
        request: 当前请求（保留用于后续扩展）。

    返回:
        带 ``Content-Disposition`` 与导出元信息响应头的文件响应。

    抛出:
        WebError: 内容超限、格式不支持或构建失败时返回对应错误码。
    """
    settings = SETTINGS
    raw = body.markdown.encode("utf-8")
    if len(raw) > settings.max_markdown_bytes:
        raise WebError(
            "MARKDOWN_TOO_LARGE",
            f"Markdown 内容超过 {settings.max_markdown_bytes // (1024 * 1024)} MB 上限",
            status_code=413,
        )
    spec = EXPORT_FORMATS.get(body.format)
    if spec is None:
        raise WebError("UNSUPPORTED_FORMAT", "不支持的导出格式")
    label, mime, ext = spec
    stem = _safe_stem(body.filename)
    out_name = f"{stem}{ext}"

    try:
        data = await asyncio.to_thread(build_export, body.markdown, body.format, stem)
    except WebError:
        raise
    except Exception as exc:  # pragma: no cover - defensive
        raise WebError("EXPORT_FAILED", f"{label} 导出失败，请检查 Markdown 内容") from exc

    return Response(
        content=data,
        media_type=mime,
        headers={
            "Content-Disposition": f"attachment; filename=\"{quote(out_name)}\"; filename*=UTF-8''{quote(out_name)}",
            "X-Export-Format": body.format,
            "X-Export-Bytes": str(len(data)),
        },
    )
