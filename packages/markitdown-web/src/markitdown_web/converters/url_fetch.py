"""Controlled HTTP fetch for URL conversion (SSRF-safe by construction)."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import requests

from ..config import Settings
from .guard import WebError

_MAX_REDIRECTS = 3


def _host_allowed(host: str, allowlist: tuple[str, ...]) -> bool:
    host = host.lower().rstrip(".")
    for domain in allowlist:
        if host == domain or host.endswith("." + domain):
            return True
    return False


def _assert_public_ip(host: str) -> None:
    """Resolve DNS and reject every non-public address (DNS rebinding guard)."""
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
    """Validate scheme, allowlist, port, and resolved IPs before any request."""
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
    """Fetch a validated URL with bounded redirects, size and timeout."""
    session = requests.Session()
    session.trust_env = False  # Do not let HTTP_PROXY bypass IP checks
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
