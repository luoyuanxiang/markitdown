"""健康检查与能力查询接口。"""

from __future__ import annotations

from fastapi import APIRouter, Request

from .. import __version__
from ..config import SETTINGS
from ..capabilities import get_capabilities, ocr_enabled, public_limits
from ..schemas import HealthResponse

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """返回服务状态、版本、限额与默认档位配置情况。

    仅以布尔值体现是否配置了默认密钥，绝不回显密钥内容。

    返回:
        ``HealthResponse`` 实例。
    """
    return HealthResponse(
        status="ok",
        version=__version__,
        limits=public_limits(),
        ocr_enabled=ocr_enabled(),
        llm_default_configured=bool(SETTINGS.openai_api_key),
    )


@router.get("/capabilities")
def capabilities(request: Request):
    """返回驱动前端能力感知的完整能力描述。

    以静态配置结果为基础，再用引擎实际预建成功的档位修正 ``available``，
    确保页面展示与运行时真实能力一致。

    参数:
        request: 当前请求，用于读取 ``app.state.engine``。

    返回:
        ``CapabilitiesResponse`` 模型实例。
    """
    result = get_capabilities()
    available = request.app.state.engine.available_profiles()
    for profile in result.profiles:
        if profile.name in available:
            profile.available = True
    return result
