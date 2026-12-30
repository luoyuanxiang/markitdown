"""Pydantic models for the HTTP API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ProfileName = Literal["local", "plugins", "ocr", "llm_caption", "docintel", "cu"]


class LLMOverrides(BaseModel):
    """Per-request LLM configuration; never persisted or echoed back."""

    preset: str | None = Field(None, max_length=64)
    base_url: str | None = Field(None, max_length=512)
    api_key: str | None = Field(None, max_length=512)
    model: str | None = Field(None, max_length=128)
    vision_model: str | None = Field(None, max_length=128)
    prompt: str | None = Field(None, max_length=8000)


class ConvertOptions(BaseModel):
    """Conversion profile selected in the advanced options panel."""

    profile: ProfileName = "local"
    strict_pdf: bool = True
    llm: LLMOverrides | None = None


class ConvertResult(BaseModel):
    """Result of a single conversion task."""

    filename: str
    extension: str = ""
    size_bytes: int = 0
    status: Literal["ok", "error"] = "ok"
    markdown: str | None = None
    error_code: str | None = None
    message: str | None = None
    profile: ProfileName = "local"
    elapsed_ms: int = 0


class BatchResponse(BaseModel):
    results: list[ConvertResult]


class UrlConvertRequest(BaseModel):
    url: str = Field(..., max_length=2048)
    options: ConvertOptions = Field(default_factory=ConvertOptions)


class AnalyzeRequest(BaseModel):
    """Second-pass LLM analysis of an already-converted Markdown result."""

    markdown: str = Field(..., min_length=1)
    prompt: str = Field("", max_length=8000)
    llm: LLMOverrides | None = None


class AnalyzeResponse(BaseModel):
    """LLM analysis output; the original Markdown stays untouched."""

    content: str
    model: str
    elapsed_ms: int
    truncated: bool = False


class CapabilityProfile(BaseModel):
    name: ProfileName
    label: str
    description: str
    available: bool
    requires: str | None = None


class ExportFormatInfo(BaseModel):
    """A Markdown export target exposed to the browser."""

    key: str
    label: str
    extension: str
    mime: str


class LLMDefaultsInfo(BaseModel):
    """Non-secret description of the server-side LLM configuration."""

    model: str
    base_url_host: str | None = None
    has_api_key: bool = False
    host_allowlist: list[str] = Field(default_factory=list)
    ocr_enabled: bool = False


class LLMPresetInfo(BaseModel):
    """Non-secret provider preset handed to the browser."""

    id: str
    label: str
    group: str
    base_url: str
    text_models: list[str]
    vision_models: list[str]
    hosts: list[str]
    console_url: str
    needs_key: bool


class ExportRequest(BaseModel):
    """Markdown text to convert into a downloadable document."""

    markdown: str = Field(..., min_length=1)
    format: Literal["pdf", "docx", "pptx", "xlsx", "html"]
    filename: str = Field("document.md", max_length=256)


class CapabilitiesResponse(BaseModel):
    profiles: list[CapabilityProfile]
    allowed_extensions: list[str]
    format_groups: dict[str, list[str]]
    export_formats: list[ExportFormatInfo]
    limits: dict[str, int]
    url_enabled: bool
    url_allowlist: list[str]
    ocr_enabled: bool = False
    llm_defaults: LLMDefaultsInfo = Field(default_factory=LLMDefaultsInfo)
    llm_presets: list[LLMPresetInfo] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    limits: dict[str, int]
    ocr_enabled: bool = False
    llm_default_configured: bool = False
