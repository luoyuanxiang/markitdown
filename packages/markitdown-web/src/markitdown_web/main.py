"""FastAPI entry point for the MarkItDown web workbench."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import STATIC_DIR
from .converters.engine import ConversionEngine
from .converters.guard import WebError
from .routers import analyze, convert, export, system

_RATE_WINDOW = 60.0
_RATE_LIMIT = 60
_hits: dict[str, deque[float]] = defaultdict(deque)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.engine = ConversionEngine()
    yield


app = FastAPI(title="MarkItDown Web", docs_url=None, redoc_url=None, lifespan=lifespan)
app.include_router(system.router)
app.include_router(convert.router)
app.include_router(export.router)
app.include_router(analyze.router)


@app.exception_handler(WebError)
async def web_error_handler(_request: Request, exc: WebError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error_code": exc.error_code, "message": exc.message},
    )


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    if request.method == "POST" and (
        request.url.path.startswith("/api/convert/")
        or request.url.path.startswith("/api/export")
        or request.url.path.startswith("/api/analyze")
    ):
        client = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = _hits[client]
        while bucket and now - bucket[0] > _RATE_WINDOW:
            bucket.popleft()
        if len(bucket) >= _RATE_LIMIT:
            return JSONResponse(
                status_code=429,
                content={"error_code": "RATE_LIMITED", "message": "请求过于频繁，请稍后再试"},
            )
        bucket.append(now)
    return await call_next(request)


if (STATIC_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "接口不存在"})
    index = STATIC_DIR / "index.html"
    if index.is_file():
        return FileResponse(index)
    return JSONResponse(
        status_code=503,
        content={"error_code": "FRONTEND_NOT_BUILT", "message": "前端资源尚未构建"},
    )
