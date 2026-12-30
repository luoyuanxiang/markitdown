"""URL 转换使用的受控 HTTP 抓取，按构造即防 SSRF 设计。

域名白名单、端口限制、DNS 解析后逐 IP 校验、禁用环境代理与逐跳重定向复查
共同确保服务端不会被用来访问内网地址。
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import requests

from ..config import Settings
from .guard import WebError

# 允许的最大重定向跳数，每一跳都会重新走一遍完整校验。
_MAX_REDIRECTS = 3


def _host_allowed(host: str, allowlist: tuple[str, ...]) -> bool:
    """判断主机名是否命中出口域名白名单。

    参数:
        host: 待检查的主机名。
        allowlist: 服务端配置的允许域名，支持其子域。

    返回:
        精确匹配或属于白名单域名的子域时返回 ``True``。
    """
    host = host.lower().rstrip(".")
    for domain in allowlist:
        if host == domain or host.endswith("." + domain):
            return True
    return False


def _assert_public_ip(host: str) -> None:
    """解析 DNS 并拒绝一切非公网地址，抵御 DNS 重绑定。

    参数:
        host: 目标主机名。

    抛出:
        WebError: 解析失败返回 ``DNS_FAILED``；解析到私网、回环、链路本地、
            组播、保留或未指定地址时返回 ``SSRF_BLOCKED``。
    """
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise WebError("DNS_FAILED", "无法解析目标域名") from exc

    addresses = {info[4][0] for info in infos}
    if not addresses:
        raise WebError("DNS_FAILED", "无法解析目标域名")

    for raw in addresses:
        try:
            ip = ipaddress.ip_address(raw)
        except ValueError as exc:
            raise WebError("SSRF_BLOCKED", "目标地址无效") from exc
        if (
            not ip.is_global
            or ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise WebError("SSRF_BLOCKED", "目标地址不属于允许的公网范围")


def validate_url(url: str, settings: Settings) -> str:
    """在发起任何请求前校验协议、白名单、端口与解析后的 IP。

    参数:
        url: 用户提交的原始链接。
        settings: 运行时配置，提供白名单与启用开关。

    返回:
        归一化后的 URL 字符串。

    抛出:
        WebError: 协议非 http(s)、含认证信息、端口非 80/443、域名未放行
            或解析结果非公网时抛出对应错误码。
    """
    parsed = urlparse((url or "").strip())
    if parsed.scheme.lower() not in ("http", "https"):
        raise WebError("INVALID_URL", "仅支持 http/https 链接")
    if parsed.username or parsed.password:
        raise WebError("INVALID_URL", "链接不允许包含认证信息")
    host = parsed.hostname
    if not host:
        raise WebError("INVALID_URL", "链接缺少有效域名")
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    if port not in (80, 443):
        raise WebError("INVALID_URL", "仅允许 80/443 端口")
    if not settings.url_enabled or not _host_allowed(host, settings.url_allowlist):
        raise WebError("URL_NOT_ALLOWED", "该域名不在服务端允许的出口名单中", status_code=403)
    _assert_public_ip(host)
    return parsed.geturl()


def fetch_url(url: str, settings: Settings) -> requests.Response:
    """抓取已校验 URL，并约束重定向跳数、内容大小与超时。

    关闭自动重定向，逐跳重新校验目标地址；以流式读取并累计字节数，
    避免一次性把超大响应读进内存。返回的 ``requests.Response`` 已回填
    ``_content``，可直接交给核心库转换。

    参数:
        url: 待抓取链接。
        settings: 运行时配置，提供超时与大小上限。

    返回:
        内容已完整载入内存的模拟 ``requests.Response`` 对象。

    抛出:
        WebError: 重定向异常或过多、目标返回 4xx/5xx、内容超过大小上限。
    """
    session = requests.Session()
    session.trust_env = False  # 不让 HTTP_PROXY 环境变量绕过 IP 校验
    current = validate_url(url, settings)

    for _ in range(_MAX_REDIRECTS + 1):
        with session.get(
            current,
            stream=True,
            allow_redirects=False,
            timeout=settings.url_timeout,
            headers={"User-Agent": "MarkItDown-Web/0.1"},
        ) as response:
            if response.is_redirect or response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                if not location:
                    raise WebError("INVALID_URL", "重定向缺少目标地址")
                current = validate_url(urljoin(current, location), settings)
                continue

            if response.status_code >= 400:
                raise WebError("URL_FETCH_FAILED", f"目标站点返回 HTTP {response.status_code}")

            content_length = response.headers.get("Content-Length")
            if content_length and content_length.isdigit() and int(content_length) > settings.max_url_bytes:
                raise WebError("URL_TOO_LARGE", "目标内容超过大小上限", status_code=413)

            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > settings.max_url_bytes:
                    raise WebError("URL_TOO_LARGE", "目标内容超过大小上限", status_code=413)
                chunks.append(chunk)

            result = requests.Response()
            result.status_code = response.status_code
            result.headers = response.headers.copy()
            result.url = current
            result._content = b"".join(chunks)
            return result

    raise WebError("TOO_MANY_REDIRECTS", "重定向次数过多")
