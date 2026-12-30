import pytest

from markitdown_web.config import SETTINGS
from markitdown_web.converters.guard import WebError
from markitdown_web.converters.url_fetch import validate_url


@pytest.mark.parametrize(
    "url,code",
    [
        ("file:///etc/passwd", "INVALID_URL"),
        ("data:text/plain,hello", "INVALID_URL"),
        ("https://user:pass@example.com", "INVALID_URL"),
        ("https://example.com:8443/a", "INVALID_URL"),
        ("https://not-allowed.org/page", "URL_NOT_ALLOWED"),
        ("http://127.0.0.1/admin", "URL_NOT_ALLOWED"),
        ("http://169.254.169.254/latest/meta-data", "URL_NOT_ALLOWED"),
    ],
)
def test_validate_url_blocks(url, code):
    with pytest.raises(WebError) as exc:
        validate_url(url, SETTINGS)
    assert exc.value.error_code == code


def test_validate_url_blocks_private_dns(monkeypatch):
    monkeypatch.setattr(
        "socket.getaddrinfo",
        lambda *args, **kwargs: [(2, 1, 6, "", ("10.0.0.8", 443))],
    )
    with pytest.raises(WebError) as exc:
        validate_url("https://example.com/internal", SETTINGS)
    assert exc.value.error_code == "SSRF_BLOCKED"


def test_validate_url_allows_public_dns(monkeypatch):
    monkeypatch.setattr(
        "socket.getaddrinfo",
        lambda *args, **kwargs: [(2, 1, 6, "", ("93.184.216.34", 443))],
    )
    assert validate_url("https://example.com/article", SETTINGS) == "https://example.com/article"
