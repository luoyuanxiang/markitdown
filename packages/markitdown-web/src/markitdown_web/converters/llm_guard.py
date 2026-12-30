"""请求级大模型端点校验与凭据解析。

浏览器可以为单次请求覆盖大模型端点，因此在服务端把 API Key 发往任何地址前，
都必须经过显式主机白名单校验。本模块不写磁盘、不持久化任何凭据。
"""

from __future__ import annotations

import hashlib
import importlib.util
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit

from ..config import LLM_PRESETS, SETTINGS, LLMPreset, Settings
from ..schemas import LLMOverrides
from .guard import WebError

# 云元数据服务地址与网段，任何大模型端点都不得指向这些位置。
_METADATA_HOSTS = frozenset(
    {"169.254.169.254", "metadata.google.internal", "metadata", "fd00:ec2::254"}
)
_METADATA_NETWORKS = (
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("fd00:ec2::254/128"),
)


@dataclass(frozen=True)
class LLMConnection:
    """一次请求解析完成、已通过校验的大模型连接描述。

    属性:
        base_url: 归一化后的 OpenAI 兼容端点。
        api_key: 本次请求实际使用的密钥（仅存在于内存）。
        model: AI 文本解析使用的模型名。
        vision_model: OCR 与图片描述使用的视觉模型名。
        prompt: 可选的自定义提取提示词。
        key_hash: 密钥哈希前 16 位，仅用作客户端缓存键。
    """

    base_url: str | None
    api_key: str
    model: str
    vision_model: str
    prompt: str | None
    key_hash: str


def ocr_plugin_available() -> bool:
    """判断仓库内的 markitdown-ocr 插件是否已安装且可被发现。

    返回:
        ``find_spec("markitdown_ocr")`` 命中时返回 ``True``。
    """
    try:
        return importlib.util.find_spec("markitdown_ocr") is not None
    except (ImportError, ValueError):
        return False


def normalize_host(value: str) -> str:
    """把任意形式的主机描述归一化为小写主机名。

    参数:
        value: 可能带协议、端口、路径或尾部点号的主机字符串。

    返回:
        去除协议、端口与尾部点号并转为小写后的主机名；无法解析时为空串。
    """
    text = value.strip()
    if "://" not in text:
        text = "//" + text
    return (urlsplit(text).hostname or "").lower().rstrip(".")


def _is_metadata_ip(text: str) -> bool:
    """判断主机名或 IP 文本是否属于云元数据服务范围。

    参数:
        text: 主机名或 IP 字面量。

    返回:
        命中元数据主机集合或元数据网段时返回 ``True``。
    """
    if text in _METADATA_HOSTS:
        return True
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    return any(address in network for network in _METADATA_NETWORKS)


def preset_hosts() -> frozenset[str]:
    """返回服务商预设表贡献的放行主机集合。

    预设即白名单：新增厂商只需更新 ``LLM_PRESETS``，此处自动派生。

    返回:
        所有预设 ``hosts`` 的并集。
    """
    return frozenset(host for preset in LLM_PRESETS.values() for host in preset.hosts)


def select_preset(preset_id: str | None) -> LLMPreset | None:
    """按 ID 解析预设，未知 ID 明确拒绝而非静默忽略。

    参数:
        preset_id: 请求中携带的预设 ID，可为空。

    返回:
        对应的 ``LLMPreset``；未指定时返回 ``None``。

    抛出:
        WebError: ID 不在预设表中时返回 ``LLM_PRESET_UNKNOWN``。
    """
    if not preset_id or not preset_id.strip():
        return None
    preset = LLM_PRESETS.get(preset_id.strip())
    if preset is None:
        raise WebError("LLM_PRESET_UNKNOWN", f"未知的服务商预设「{preset_id}」", status_code=400)
    return preset


def default_llm_hosts(settings: Settings = SETTINGS) -> frozenset[str]:
    """派生大模型请求允许访问的主机集合。

    来源有三处：预设主机、服务端默认端点主机（未配置时取 ``api.openai.com``）、
    以及 ``MDW_LLM_HOST_ALLOWLIST`` 显式追加的主机。

    参数:
        settings: 运行时配置。

    返回:
        归一化后的放行主机 frozenset。
    """
    hosts: set[str] = set(preset_hosts())
    default_host = normalize_host(settings.openai_base_url) if settings.openai_base_url else "api.openai.com"
    if default_host:
        hosts.add(default_host)
    for item in settings.llm_host_allowlist:
        host = normalize_host(item)
        if host:
            hosts.add(host)
    return frozenset(hosts)


def validate_llm_endpoint(base_url: str | None, settings: Settings = SETTINGS) -> str | None:
    """按协议、主机白名单与 DNS 解析结果校验用户提供的端点。

    仅比较主机名不足以防 SSRF：还要实际解析域名，拒绝解析到元数据、
    组播、未指定或保留地址的主机，防止 DNS 重绑定绕过。

    参数:
        base_url: 待校验的端点地址，为空表示使用服务端默认端点。
        settings: 运行时配置，提供白名单。

    返回:
        去除尾部斜杠后的地址；入参为空时返回 ``None``。

    抛出:
        WebError: 协议非法、含内嵌凭据、指向元数据、主机不在白名单、
            DNS 无法解析或解析到保留地址时返回 ``LLM_ENDPOINT_DENIED``。
    """
    if base_url is None or not base_url.strip():
        return None
    raw = base_url.strip()
    parts = urlsplit(raw)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise WebError("LLM_ENDPOINT_DENIED", "大模型地址必须是合法的 http(s) 地址", status_code=400)
    if parts.username or parts.password:
        raise WebError("LLM_ENDPOINT_DENIED", "大模型地址不允许包含内嵌凭据", status_code=400)

    host = normalize_host(parts.hostname)
    if not host:
        raise WebError("LLM_ENDPOINT_DENIED", "大模型地址缺少有效主机", status_code=400)
    if _is_metadata_ip(host) or host in _METADATA_HOSTS:
        raise WebError("LLM_ENDPOINT_DENIED", "已阻断访问云元数据服务地址", status_code=400)
    if host not in default_llm_hosts(settings):
        raise WebError(
            "LLM_ENDPOINT_DENIED",
            f"大模型主机「{host}」不在允许列表中，请配置 MDW_LLM_HOST_ALLOWLIST",
            status_code=400,
        )

    try:
        addresses = socket.getaddrinfo(parts.hostname, None)
    except socket.gaierror as exc:
        raise WebError("LLM_ENDPOINT_DENIED", "无法解析大模型地址主机", status_code=400) from exc
    for info in addresses:
        ip_text = info[4][0]
        if _is_metadata_ip(ip_text):
            raise WebError("LLM_ENDPOINT_DENIED", "已阻断解析到云元数据服务的大模型地址", status_code=400)
        try:
            address = ipaddress.ip_address(ip_text)
        except ValueError:  # pragma: no cover - getaddrinfo returns IP literals
            continue
        if address.is_multicast or address.is_unspecified or address.is_reserved:
            raise WebError("LLM_ENDPOINT_DENIED", "大模型地址解析到保留网络地址", status_code=400)

    return raw.rstrip("/")


def resolve_llm(overrides: LLMOverrides | None, settings: Settings = SETTINGS) -> LLMConnection:
    """合并服务端默认配置与请求级覆盖，产出已校验的连接描述。

    优先级为「显式覆盖 > 预设默认值 > 服务端环境变量」；文本模型与视觉模型
    分别解析，使 OCR 与 AI 解析可以选用不同模型。本地 Ollama 无需密钥，
    会自动填入占位值以满足 OpenAI 客户端要求。

    参数:
        overrides: 页面提交的临时覆盖配置，可为 ``None``。
        settings: 运行时配置，提供服务端默认值。

    返回:
        已完成端点校验的 ``LLMConnection``。

    抛出:
        WebError: 预设未知、端点被拒、缺少密钥 / 模型名或 Prompt 超长。
    """
    preset = select_preset(overrides.preset) if overrides else None
    requested_url = (
        overrides.base_url
        if overrides and overrides.base_url and overrides.base_url.strip()
        else (preset.base_url if preset else settings.openai_base_url)
    )
    base_url = validate_llm_endpoint(requested_url, settings)
    api_key = (
        overrides.api_key.strip()
        if overrides and overrides.api_key and overrides.api_key.strip()
        else settings.openai_api_key.strip()
    )
    model = (
        overrides.model.strip()
        if overrides and overrides.model and overrides.model.strip()
        else (preset.text_models[0] if preset else settings.llm_model.strip())
    )
    vision_model = (
        overrides.vision_model.strip()
        if overrides and overrides.vision_model and overrides.vision_model.strip()
        else (preset.vision_models[0] if preset else model)
    )
    prompt = overrides.prompt if overrides and overrides.prompt and overrides.prompt.strip() else None

    if not api_key and (preset is None or preset.needs_key):
        raise WebError(
            "LLM_NOT_CONFIGURED",
            "服务端未配置 OPENAI_API_KEY，请在页面填写临时 API Key",
            status_code=400,
        )
    # 本地 Ollama 等提供方接受任意非空占位密钥。
    api_key = api_key or "ollama"
    if not model:
        raise WebError("LLM_NOT_CONFIGURED", "未指定大模型名称", status_code=400)
    if prompt is not None and len(prompt) > settings.llm_max_prompt_chars:
        raise WebError(
            "PROMPT_TOO_LONG",
            f"自定义 Prompt 超过 {settings.llm_max_prompt_chars} 字符上限",
            status_code=413,
        )

    return LLMConnection(
        base_url=base_url,
        api_key=api_key,
        model=model,
        vision_model=vision_model,
        prompt=prompt,
        key_hash=hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16],
    )
