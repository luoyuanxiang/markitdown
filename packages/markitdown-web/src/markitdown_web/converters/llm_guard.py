"""Request-scoped LLM endpoint validation and credential resolution.

The browser may override the LLM endpoint for a single request, so every
override must pass an explicit host allowlist check before the server sends
an API key to it. Nothing here writes to disk or persists credentials.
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

_METADATA_HOSTS = frozenset(
    {"169.254.169.254", "metadata.google.internal", "metadata", "fd00:ec2::254"}
)
_METADATA_NETWORKS = (
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("fd00:ec2::254/128"),
)


@dataclass(frozen=True)
class LLMConnection:
    """Resolved, validated LLM connection for one request."""

    base_url: str | None
    api_key: str
    model: str
    vision_model: str
    prompt: str | None
    key_hash: str


def ocr_plugin_available() -> bool:
    """Whether the in-repo markitdown-ocr plugin is installed and discoverable."""

    try:
        return importlib.util.find_spec("markitdown_ocr") is not None
    except (ImportError, ValueError):
        return False


def normalize_host(value: str) -> str:
    """Return a lowercase hostname without port, scheme, or trailing dot."""

    text = value.strip()
    if "://" not in text:
        text = "//" + text
    return (urlsplit(text).hostname or "").lower().rstrip(".")


def _is_metadata_ip(text: str) -> bool:
    if text in _METADATA_HOSTS:
        return True
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    return any(address in network for network in _METADATA_NETWORKS)


def preset_hosts() -> frozenset[str]:
    """Hosts contributed by the provider preset table."""

    return frozenset(host for preset in LLM_PRESETS.values() for host in preset.hosts)


def select_preset(preset_id: str | None) -> LLMPreset | None:
    """Resolve a preset id, rejecting unknown ids instead of silently ignoring them."""

    if not preset_id or not preset_id.strip():
        return None
    preset = LLM_PRESETS.get(preset_id.strip())
    if preset is None:
        raise WebError("LLM_PRESET_UNKNOWN", f"未知的服务商预设「{preset_id}」", status_code=400)
    return preset


def default_llm_hosts(settings: Settings = SETTINGS) -> frozenset[str]:
    """Hosts allowed for LLM requests: presets + server default + explicit allowlist."""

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
    """Validate a user-supplied endpoint against protocol, host, and DNS rules."""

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
    """Merge server defaults with per-request overrides and validate them."""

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
    # Local providers such as Ollama accept any non-empty placeholder key.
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
