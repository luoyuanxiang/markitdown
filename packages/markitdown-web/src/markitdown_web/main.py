"""MarkItDown Web 工作台的 FastAPI 入口。

负责应用装配、统一异常响应、轻量限流与静态资源托管；具体转换与导出逻辑
都在 ``routers`` 与 ``converters`` 中，本模块保持薄层。
"""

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

# 单客户端 60 秒窗口内最多 60 次写操作，纯内存计数、重启即清空。
# 这是最外层的粗粒度保护，真正的资源边界由引擎内的限额与信号量负责。
_RATE_WINDOW = 60.0
_RATE_LIMIT = 60
_hits: dict[str, deque[float]] = defaultdict(deque)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时构建一次转换引擎并挂到 ``app.state``。

    预建实例池成本较高，因此放在启动阶段完成，避免每个请求重复初始化。

    参数:
        app: 当前 FastAPI 应用实例。

    产出:
        在 ``yield`` 之前把 ``ConversionEngine`` 注入 ``app.state.engine``。
    """
    app.state.engine = ConversionEngine()
    yield


# 关闭 docs/redoc 以减少对外暴露的接口面；内网部署无需自动文档站点。
app = FastAPI(title="MarkItDown Web", docs_url=None, redoc_url=None, lifespan=lifespan)
app.include_router(system.router)
app.include_router(convert.router)
app.include_router(export.router)
app.include_router(analyze.router)


@app.exception_handler(WebError)
async def web_error_handler(_request: Request, exc: WebError) -> JSONResponse:
    """把业务异常统一转成稳定的 ``error_code`` + ``message`` 响应。

    参数:
        _request: 触发异常的请求（此处不需要读取）。
        exc: 携带错误码、说明与 HTTP 状态码的 ``WebError``。

    返回:
        与业务错误码一致的 JSON 响应。
    """
    return JSONResponse(
        status_code=exc.status_code,
        content={"error_code": exc.error_code, "message": exc.message},
    )


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """对写类接口做基于客户端 IP 的滑动窗口限流。

    只拦截 POST 的转换、导出与解析接口；GET 的静态资源与能力接口不受限，
    以免限流影响页面加载。窗口外的命中记录会先被清理再计数。

    参数:
        request: 当前请求。
        call_next: FastAPI 提供的下一个中间件或路由处理器。

    返回:
        超限时返回 429 与 ``RATE_LIMITED``；否则返回后续处理器的响应。
    """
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


# 仅在构建产物存在时挂载静态资源目录，保证纯后端运行也不会启动失败。
if (STATIC_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    """兜底路由：为 SPA 提供入口页，并隔离不存在的 API 路径。

    ``/api/`` 前缀必须显式返回 404 JSON，否则前端路由回退会把接口误当成页面，
    让调用方拿到 HTML 而不是错误码。

    参数:
        full_path: 未匹配到其它路由的请求路径。

    返回:
        ``index.html``；接口路径返回 404；前端未构建时返回 503。
    """
    if full_path.startswith("api/"):
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "接口不存在"})
    index = STATIC_DIR / "index.html"
    if index.is_file():
        return FileResponse(index)
    return JSONResponse(
        status_code=503,
        content={"error_code": "FRONTEND_NOT_BUILT", "message": "前端资源尚未构建"},
    )
