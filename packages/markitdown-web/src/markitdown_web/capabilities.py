"""描述服务端能力，且绝不暴露任何凭据明文。

能力接口是前端「能力感知」的唯一来源：档位可用性、限额、导出格式、
服务商预设与主机白名单都在这里组装，前端不自行硬编码这些事实。
"""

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
    """判断服务端默认 OCR 档位是否可用。

    需要同时满足「配置了服务端默认密钥」与「OCR 插件可发现」；页面临时密钥
    路径不受此限制，因此该字段只反映开箱即用的默认状态。

    返回:
        同时具备默认密钥与插件时返回 ``True``。
    """
    return bool(SETTINGS.openai_api_key) and ocr_plugin_available()


def llm_defaults() -> LLMDefaultsInfo:
    """组装服务端大模型配置的非敏感描述。

    密钥只以布尔值 ``has_api_key`` 体现，主机名经归一化后下发，白名单排序
    后下发以便前端稳定比对与展示。

    返回:
        不含任何密钥明文的 ``LLMDefaultsInfo`` 实例。
    """
    host = normalize_host(SETTINGS.openai_base_url) if SETTINGS.openai_base_url else "api.openai.com"
    return LLMDefaultsInfo(
        model=SETTINGS.llm_model,
        base_url_host=host,
        has_api_key=bool(SETTINGS.openai_api_key),
        host_allowlist=sorted(default_llm_hosts()),
        ocr_enabled=ocr_enabled(),
    )


def preset_infos() -> list[LLMPresetInfo]:
    """把预设表序列化为可下发的数据契约。

    仅搬运端点、模型候选、主机与控制台链接等非敏感字段；预设中不含任何
    凭据，因此整个载荷可以安全地交给浏览器。

    返回:
        与 ``LLM_PRESETS`` 顺序一致的 ``LLMPresetInfo`` 列表。
    """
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
    """构造能力接口的完整响应。

    档位 ``available`` 的判定原则：依赖服务端默认凭据的档位按实际配置判定；
    可由请求级覆盖提供凭据的档位（如 OCR、图片描述）只要插件存在即可选，
    这样未配默认密钥时页面仍能用临时密钥工作。

    返回:
        供前端渲染选项面板、格式条与预设卡片的 ``CapabilitiesResponse``。
    """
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
            # 插件存在即可选：密钥可以来自请求级预设覆盖，而非服务端默认配置。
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
    """返回可公开的限额字典，供能力接口与健康检查共用。

    复用同一份定义，避免两处接口对同一限额给出不同数值。

    返回:
        限额名到字节数或数量上限的映射。
    """
    return {
        "max_file_bytes": SETTINGS.max_file_bytes,
        "max_batch_files": SETTINGS.max_batch_files,
        "max_batch_total_bytes": SETTINGS.max_batch_total_bytes,
        "max_url_bytes": SETTINGS.max_url_bytes,
        "max_markdown_bytes": SETTINGS.max_markdown_bytes,
    }
