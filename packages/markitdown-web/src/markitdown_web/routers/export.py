"""Reverse conversion endpoints: Markdown -> PDF / DOCX / PPTX / XLSX / HTML."""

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
    """Derive a safe, human-readable output filename stem."""
    name = raw.replace("\\", "/").split("/")[-1].strip()
    for ch in ('\x00', '\r', '\n', '"', "'", ":", "*", "?", "<", ">", "|"):
        name = name.replace(ch, "")
    if name.lower().endswith((".md", ".markdown", ".txt")):
        name = name.rsplit(".", 1)[0]
    name = name.strip(" .")[:120]
    return name or "document"


@router.post("")
async def export_markdown(body: ExportRequest, request: Request) -> Response:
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
