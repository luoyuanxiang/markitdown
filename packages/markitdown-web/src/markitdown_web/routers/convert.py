"""转换接口：单文件、批量与 URL。

路由层只负责解析表单选项、读取受限字节、调用引擎并包装结果；
所有校验与安全边界都在 ``converters`` 中实现。
"""

from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, File, Form, Request, UploadFile

from ..config import SETTINGS
from ..converters.engine import ConversionEngine
from ..converters.guard import WebError, validate_batch, validate_upload
from ..converters.url_fetch import fetch_url
from ..schemas import BatchResponse, ConvertOptions, ConvertResult, UrlConvertRequest

router = APIRouter(prefix="/api/convert", tags=["convert"])


def _parse_options(raw: str | None) -> ConvertOptions:
    """解析 multipart 表单中的 JSON 选项字符串。

    参数:
        raw: 前端提交的 ``options`` 字段，可为空。

    返回:
        解析后的 ``ConvertOptions``；空值返回默认选项。

    抛出:
        WebError: JSON 非法或字段类型不符时返回 ``INVALID_OPTIONS``。
    """
    if not raw or not raw.strip():
        return ConvertOptions()
    try:
        return ConvertOptions.model_validate(json.loads(raw))
    except (ValueError, TypeError) as exc:
        raise WebError("INVALID_OPTIONS", "转换选项格式无效") from exc


def _error_result(filename: str, error: WebError, elapsed_ms: int) -> ConvertResult:
    """把业务异常包装成批量结果中的一项失败记录。

    参数:
        filename: 该项的展示文件名。
        error: 捕获到的 ``WebError``。
        elapsed_ms: 该项耗时（毫秒）。

    返回:
        ``status="error"`` 的 ``ConvertResult``。
    """
    return ConvertResult(
        filename=filename,
        status="error",
        error_code=error.error_code,
        message=error.message,
        elapsed_ms=elapsed_ms,
    )


@router.post("/file", response_model=ConvertResult)
async def convert_file(
    request: Request,
    file: UploadFile = File(...),
    options: str = Form("{}"),
) -> ConvertResult:
    """转换单个上传文件。

    读取字节时最多取 ``max_file_bytes + 1``，以便校验层能识别出超限文件，
    又不会把整个大文件读进内存。

    参数:
        request: 当前请求，用于取 ``app.state.engine``。
        file: 上传文件。
        options: JSON 字符串形式的转换选项。

    返回:
        单个文件的 ``ConvertResult``。

    抛出:
        WebError: 校验失败或转换失败时透传对应错误码。
    """
    settings = SETTINGS
    opts = _parse_options(options)
    engine: ConversionEngine = request.app.state.engine
    started = time.perf_counter()

    data = await file.read(settings.max_file_bytes + 1)
    try:
        filename, extension = validate_upload(file.filename or "", data, settings)
        markdown = await engine.convert_bytes(
            data, filename, extension, opts.profile, strict_pdf=opts.strict_pdf, llm=opts.llm
        )
    except WebError as exc:
        raise exc
    except Exception as exc:  # pragma: no cover - defensive
        raise WebError("CONVERSION_FAILED", "转换失败") from exc

    return ConvertResult(
        filename=filename,
        extension=extension,
        size_bytes=len(data),
        status="ok",
        markdown=markdown,
        profile=opts.profile,
        elapsed_ms=int((time.perf_counter() - started) * 1000),
    )


@router.post("/batch", response_model=BatchResponse)
async def convert_batch(
    request: Request,
    files: list[UploadFile] = File(...),
    options: str = Form("{}"),
) -> BatchResponse:
    """并发转换一批文件，单文件失败不影响其余文件。

    先做批量数量与总大小预算校验，再并发执行；引擎内的信号量继续约束
    实际并发数，避免批量请求压垮服务。

    参数:
        request: 当前请求，用于取 ``app.state.engine``。
        files: 上传文件列表。
        options: JSON 字符串形式的转换选项，整批共用。

    返回:
        与上传顺序一致的 ``BatchResponse``。
    """
    settings = SETTINGS
    opts = _parse_options(options)
    engine: ConversionEngine = request.app.state.engine

    # 每个文件读取的字节数都要设上限，避免批量请求造成无界内存占用。
    capped: list[tuple[str, bytes]] = []
    for upload in files:
        data = await upload.read(settings.max_file_bytes + 1)
        capped.append((upload.filename or "", data))
    validate_batch(capped, settings)

    async def _one(raw_name: str, data: bytes) -> ConvertResult:
        """转换批量中的一项，并把异常收敛为结果对象。"""
        started = time.perf_counter()
        try:
            filename, extension = validate_upload(raw_name, data, settings)
            markdown = await engine.convert_bytes(
                data, filename, extension, opts.profile, strict_pdf=opts.strict_pdf, llm=opts.llm
            )
            return ConvertResult(
                filename=filename,
                extension=extension,
                size_bytes=len(data),
                status="ok",
                markdown=markdown,
                profile=opts.profile,
                elapsed_ms=int((time.perf_counter() - started) * 1000),
            )
        except WebError as exc:
            return _error_result(raw_name[:128], exc, int((time.perf_counter() - started) * 1000))

    results: list[ConvertResult] = await asyncio.gather(
        *(_one(name, data) for name, data in capped)
    )
    return BatchResponse(results=list(results))


@router.post("/url", response_model=ConvertResult)
async def convert_url(request: Request, body: UrlConvertRequest) -> ConvertResult:
    """抓取并转换一个已通过 SSRF 校验的 URL。

    参数:
        request: 当前请求，用于取 ``app.state.engine``。
        body: 含目标 URL 与转换选项的请求体。

    返回:
        文件名取自最终 URL 的 ``ConvertResult``。
    """
    settings = SETTINGS
    engine: ConversionEngine = request.app.state.engine
    started = time.perf_counter()

    response = fetch_url(body.url, settings)
    markdown = await engine.convert_response(
        response, body.options.profile, strict_pdf=body.options.strict_pdf, llm=body.options.llm
    )
    return ConvertResult(
        filename=response.url[:128],
        extension=".url",
        size_bytes=len(response.content),
        status="ok",
        markdown=markdown,
        profile=body.options.profile,
        elapsed_ms=int((time.perf_counter() - started) * 1000),
    )
