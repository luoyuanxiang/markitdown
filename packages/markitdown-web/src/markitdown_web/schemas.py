"""HTTP 接口的 Pydantic 数据契约。

这里只描述请求与响应的形状，不含任何业务逻辑；所有会下发给浏览器的模型
都必须剔除敏感字段，密钥类信息只出现在请求模型中且绝不回显。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# 转换档位枚举，与能力接口的 profiles 一一对应。
ProfileName = Literal["local", "plugins", "ocr", "llm_caption", "docintel", "cu"]


class LLMOverrides(BaseModel):
    """单次请求级的大模型覆盖配置。

    仅在当前请求的生命周期内有效，不落盘、不写日志、不回显给浏览器；
    服务端默认值由环境变量提供，页面覆盖优先于默认值。

    属性:
        preset: 服务商预设 ID，选中后自动带出端点与模型候选。
        base_url: 自定义 OpenAI 兼容端点，须通过主机白名单校验。
        api_key: 页面填写的临时密钥。
        model: AI 文本解析使用的模型名。
        vision_model: OCR 与图片描述使用的视觉模型名。
        prompt: 自定义提取或解析提示词。
    """

    preset: str | None = Field(None, max_length=64)
    base_url: str | None = Field(None, max_length=512)
    api_key: str | None = Field(None, max_length=512)
    model: str | None = Field(None, max_length=128)
    vision_model: str | None = Field(None, max_length=128)
    prompt: str | None = Field(None, max_length=8000)


class ConvertOptions(BaseModel):
    """前端高级选项面板提交的转换选项。

    属性:
        profile: 转换档位，默认本地转换。
        strict_pdf: 是否启用核心库的 PDF 限额，关闭后改用宽松限额。
        llm: 可选的请求级大模型覆盖配置。
    """

    profile: ProfileName = "local"
    strict_pdf: bool = True
    llm: LLMOverrides | None = None


class ConvertResult(BaseModel):
    """单个转换任务的结果。

    批量接口中每项各自携带成功或失败信息，避免一个文件出错拖垮整批。

    属性:
        filename: 净化后的文件名。
        extension: 归一化扩展名。
        size_bytes: 原始文件字节数。
        status: ``ok`` 或 ``error``。
        markdown: 转换得到的 Markdown，失败时为 ``None``。
        error_code: 机器可读的错误码。
        message: 面向用户的错误说明。
        profile: 实际使用的转换档位。
        elapsed_ms: 耗时（毫秒）。
    """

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
    """批量转换响应。

    属性:
        results: 与上传顺序一致的逐文件结果列表。
    """

    results: list[ConvertResult]


class UrlConvertRequest(BaseModel):
    """URL 转换请求。

    属性:
        url: 待抓取地址，须通过出口域名白名单校验。
        options: 转换选项，默认本地档位。
    """

    url: str = Field(..., max_length=2048)
    options: ConvertOptions = Field(default_factory=ConvertOptions)


class AnalyzeRequest(BaseModel):
    """对已转换的 Markdown 做二次大模型解析的请求。

    属性:
        markdown: 待解析的 Markdown 正文，作为不可信数据交给模型。
        prompt: 用户自定义解析指令。
        llm: 可选的请求级大模型覆盖配置。
    """

    markdown: str = Field(..., min_length=1)
    prompt: str = Field("", max_length=8000)
    llm: LLMOverrides | None = None


class AnalyzeResponse(BaseModel):
    """二次解析结果；原始 Markdown 保持不变，两者在前端分视图对照。

    属性:
        content: 模型输出内容。
        model: 实际使用的文本模型名。
        elapsed_ms: 模型调用耗时（毫秒）。
        truncated: 输出是否因超过上限被截断。
    """

    content: str
    model: str
    elapsed_ms: int
    truncated: bool = False


class CapabilityProfile(BaseModel):
    """能力接口下发的一个转换档位描述。

    属性:
        name: 档位标识。
        label: 展示名称。
        description: 功能说明。
        available: 当前服务端是否可用。
        requires: 不可用时的启用条件说明。
    """

    name: ProfileName
    label: str
    description: str
    available: bool
    requires: str | None = None


class ExportFormatInfo(BaseModel):
    """下发给浏览器的一种 Markdown 导出目标。

    属性:
        key: 导出格式标识。
        label: 展示名称。
        extension: 生成文件的扩展名。
        mime: 下载响应的 MIME 类型。
    """

    key: str
    label: str
    extension: str
    mime: str


class LLMDefaultsInfo(BaseModel):
    """服务端大模型配置的非敏感描述，绝不包含密钥明文。

    属性:
        model: 服务端默认模型名。
        base_url_host: 默认端点的主机名。
        has_api_key: 服务端是否配置了默认密钥（仅布尔值）。
        host_allowlist: 允许的出站主机清单。
        ocr_enabled: 服务端默认 OCR 档位是否可用。
    """

    model: str
    base_url_host: str | None = None
    has_api_key: bool = False
    host_allowlist: list[str] = Field(default_factory=list)
    ocr_enabled: bool = False


class LLMPresetInfo(BaseModel):
    """下发给浏览器的服务商预设（非敏感字段子集）。

    由 ``config.LLM_PRESETS`` 派生，页面据此渲染卡片、模型下拉与外链，
    因此外链地址只来自服务端，前端不接受任意 URL。

    属性:
        id: 预设唯一标识。
        label: 厂商名称。
        group: 分组名。
        base_url: OpenAI 兼容端点。
        text_models: 文本模型候选。
        vision_models: 视觉模型候选。
        hosts: 该预设放行的主机。
        console_url: 控制台或 API Key 申请页。
        needs_key: 是否需要填写 API Key。
    """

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
    """反向导出请求。

    属性:
        markdown: 待导出的 Markdown 文本。
        format: 目标格式。
        filename: 下载时使用的原始文件名，用于生成目标文件名。
    """

    markdown: str = Field(..., min_length=1)
    format: Literal["pdf", "docx", "pptx", "xlsx", "html"]
    filename: str = Field("document.md", max_length=256)


class CapabilitiesResponse(BaseModel):
    """``GET /api/capabilities`` 的完整响应，驱动前端能力感知。

    属性:
        profiles: 可用转换档位列表。
        allowed_extensions: 允许的上传扩展名。
        format_groups: 格式分类展示数据。
        export_formats: 反向导出格式列表。
        limits: 各项限额。
        url_enabled: URL 转换是否开启。
        url_allowlist: 出口域名白名单。
        ocr_enabled: OCR 插件是否可用。
        llm_defaults: 服务端大模型默认配置描述。
        llm_presets: 服务商预设列表。
    """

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
    """``GET /api/health`` 健康检查响应。

    属性:
        status: 服务状态，正常为 ``ok``。
        version: 应用版本。
        limits: 各项限额。
        ocr_enabled: 服务端默认 OCR 档位是否可用。
        llm_default_configured: 服务端是否配置了默认大模型密钥。
    """

    status: str = "ok"
    version: str
    limits: dict[str, int]
    ocr_enabled: bool = False
    llm_default_configured: bool = False
