"""对已转换 Markdown 的二次大模型解析接口。"""

from __future__ import annotations

from fastapi import APIRouter, Request

from ..config import SETTINGS
from ..converters.engine import ConversionEngine
from ..schemas import AnalyzeRequest, AnalyzeResponse

router = APIRouter(prefix="/api", tags=["analyze"])


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze(request: Request, body: AnalyzeRequest) -> AnalyzeResponse:
    """对已有 Markdown 做一次大模型解析，返回独立的解析结果。

    原始 Markdown 不由本接口修改，前端以「原始 Markdown / AI 解析」双视图对照。
    文档字节大小在此处先行校验，避免把超大正文送进模型。

    参数:
        request: 当前请求，用于取 ``app.state.engine``。
        body: 含 Markdown、Prompt 与可选大模型覆盖配置的请求体。

    返回:
        含解析内容、模型名、耗时与截断标记的 ``AnalyzeResponse``。

    抛出:
        WebError: 内容超过大小上限时返回 413。
    """
    if len(body.markdown.encode("utf-8")) > SETTINGS.max_markdown_bytes:
        from ..converters.guard import WebError

        raise WebError("MARKDOWN_TOO_LARGE", "Markdown 内容超过大小上限", status_code=413)

    engine: ConversionEngine = request.app.state.engine
    content, model, truncated, elapsed_ms = await engine.analyze_markdown(
        body.markdown, body.prompt, body.llm
    )
    return AnalyzeResponse(
        content=content,
        model=model,
        elapsed_ms=elapsed_ms,
        truncated=truncated,
    )
