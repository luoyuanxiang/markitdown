"""Conversion endpoints: single file, batch, and URL."""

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
    if not raw or not raw.strip():
        return ConvertOptions()
    try:
        return ConvertOptions.model_validate(json.loads(raw))
    except (ValueError, TypeError) as exc:
        raise WebError("INVALID_OPTIONS", "转换选项格式无效") from exc


def _error_result(filename: str, error: WebError, elapsed_ms: int) -> ConvertResult:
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
    settings = SETTINGS
    opts = _parse_options(options)
    engine: ConversionEngine = request.app.state.engine

    # Bound the bytes read per file to avoid unbounded memory use.
    capped: list[tuple[str, bytes]] = []
    for upload in files:
        data = await upload.read(settings.max_file_bytes + 1)
        capped.append((upload.filename or "", data))
    validate_batch(capped, settings)

    async def _one(raw_name: str, data: bytes) -> ConvertResult:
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
