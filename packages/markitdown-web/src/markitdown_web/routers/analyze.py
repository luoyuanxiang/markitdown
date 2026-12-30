"""Second-pass LLM analysis of converted Markdown."""

from __future__ import annotations

from fastapi import APIRouter, Request

from ..config import SETTINGS
from ..converters.engine import ConversionEngine
from ..schemas import AnalyzeRequest, AnalyzeResponse

router = APIRouter(prefix="/api", tags=["analyze"])


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze(request: Request, body: AnalyzeRequest) -> AnalyzeResponse:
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
