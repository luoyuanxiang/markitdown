"""Describe server-side capabilities without exposing credentials."""

from __future__ import annotations

from .config import ALLOWED_EXTENSIONS, EXPORT_FORMATS, FORMAT_GROUPS, LLM_PRESETS, SETTINGS
from .converters.llm_guard import default_llm_hosts, normalize_host, ocr_plugin_available
from .schemas import (
    CapabilitiesResponse,
    CapabilityProfile,
    ExportFormatInfo,
    LLMDefaultsInfo,
    LLMPresetInfo,
)


def ocr_enabled() -> bool:
    return bool(SETTINGS.openai_api_key) and ocr_plugin_available()


def llm_defaults() -> LLMDefaultsInfo:
    host = normalize_host(SETTINGS.openai_base_url) if SETTINGS.openai_base_url else "api.openai.com"
    return LLMDefaultsInfo(
        model=SETTINGS.llm_model,
        base_url_host=host,
        has_api_key=bool(SETTINGS.openai_api_key),
        host_allowlist=sorted(default_llm_hosts()),
        ocr_enabled=ocr_enabled(),
    )


def preset_infos() -> list[LLMPresetInfo]:
    """Serialize the preset table; no credential ever enters this payload."""

    return [
        LLMPresetInfo(
            id=preset.id,
            label=preset.label,
            group=preset.group,
            base_url=preset.base_url,
            text_models=list(preset.text_models),
            vision_models=list(preset.vision_models),
            hosts=list(preset.hosts),
            console_url=preset.console_url,
            needs_key=preset.needs_key,
        )
        for preset in LLM_PRESETS.values()
    ]


def get_capabilities() -> CapabilitiesResponse:
    profiles = [
        CapabilityProfile(
            name="local",
            label="本地转换",
            description="仅使用本地转换器，不调用任何外部模型或服务",
            available=True,
        ),
        CapabilityProfile(
            name="ocr",
            label="视觉 OCR 解析",
            description="识别扫描版 PDF 与 Office 内嵌图片中的文字，支持自定义提取 Prompt",
            # Selectable whenever the plugin exists: the key may come from a
            # per-request preset override instead of the server default.
            available=ocr_plugin_available(),
            requires="markitdown-ocr + OPENAI_API_KEY 或页面临时密钥",
        ),
        CapabilityProfile(
            name="plugins",
            label="启用插件",
            description="加载已安装的第三方 MarkItDown 插件",
            available=SETTINGS.enable_plugins,
            requires="MDW_ENABLE_PLUGINS=true",
        ),
        CapabilityProfile(
            name="llm_caption",
            label="LLM 图片描述",
            description="使用视觉模型为图片生成描述，支持页面临时密钥与预设",
            available=True,
            requires="OPENAI_API_KEY 或页面临时密钥",
        ),
        CapabilityProfile(
            name="docintel",
            label="Azure 文档智能",
            description="云端版面分析与 OCR，适合扫描件与复杂表格",
            available=bool(SETTINGS.docintel_endpoint),
            requires="MARKITDOWN_DOCINTEL_ENDPOINT",
        ),
        CapabilityProfile(
            name="cu",
            label="Azure Content Understanding",
            description="云端多模态提取与结构化字段解析",
            available=bool(SETTINGS.cu_endpoint),
            requires="MARKITDOWN_CU_ENDPOINT",
        ),
    ]

    return CapabilitiesResponse(
        profiles=profiles,
        allowed_extensions=sorted(ALLOWED_EXTENSIONS),
        format_groups=FORMAT_GROUPS,
        export_formats=[
            ExportFormatInfo(key=key, label=label, extension=ext, mime=mime)
            for key, (label, mime, ext) in EXPORT_FORMATS.items()
        ],
        limits={
            "max_file_bytes": SETTINGS.max_file_bytes,
            "max_batch_files": SETTINGS.max_batch_files,
            "max_batch_total_bytes": SETTINGS.max_batch_total_bytes,
            "max_url_bytes": SETTINGS.max_url_bytes,
            "max_markdown_bytes": SETTINGS.max_markdown_bytes,
        },
        url_enabled=SETTINGS.url_enabled,
        url_allowlist=list(SETTINGS.url_allowlist),
        ocr_enabled=ocr_enabled(),
        llm_defaults=llm_defaults(),
        llm_presets=preset_infos(),
    )


def public_limits() -> dict[str, int]:
    return {
        "max_file_bytes": SETTINGS.max_file_bytes,
        "max_batch_files": SETTINGS.max_batch_files,
        "max_batch_total_bytes": SETTINGS.max_batch_total_bytes,
        "max_url_bytes": SETTINGS.max_url_bytes,
        "max_markdown_bytes": SETTINGS.max_markdown_bytes,
    }
