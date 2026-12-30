"""Health and capability endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request

from .. import __version__
from ..config import SETTINGS
from ..capabilities import get_capabilities, ocr_enabled, public_limits
from ..schemas import HealthResponse

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=__version__,
        limits=public_limits(),
        ocr_enabled=ocr_enabled(),
        llm_default_configured=bool(SETTINGS.openai_api_key),
    )


@router.get("/capabilities")
def capabilities(request: Request):
    result = get_capabilities()
    available = request.app.state.engine.available_profiles()
    for profile in result.profiles:
        if profile.name in available:
            profile.available = True
    return result
