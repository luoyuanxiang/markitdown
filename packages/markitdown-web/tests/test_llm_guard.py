import pytest

from markitdown_web.config import Settings
from markitdown_web.converters.guard import WebError
from markitdown_web.converters.llm_guard import (
    default_llm_hosts,
    normalize_host,
    resolve_llm,
    validate_llm_endpoint,
)
from markitdown_web.schemas import LLMOverrides


def _settings(**overrides):
    base = Settings(
        openai_base_url="http://127.0.0.1:18765/v1",
        llm_host_allowlist=("127.0.0.1", "localhost", "llm.internal"),
        openai_api_key="sk-server",
        llm_model="gpt-4o",
        llm_max_prompt_chars=100,
    )
    for key, value in overrides.items():
        base = base.__class__(**{**base.__dict__, key: value})
    return base


def test_default_hosts_include_server_default_allowlist_and_presets():
    hosts = default_llm_hosts(_settings())
    assert {"127.0.0.1", "localhost", "llm.internal"} <= hosts
    assert {"api.deepseek.com", "api.openai.com", "qianfan.baidubce.com"} <= hosts
    assert normalize_host("HTTP://LLM.Internal:8080/v1") == "llm.internal"


@pytest.mark.parametrize(
    "endpoint",
    [
        "file:///etc/passwd",
        "gopher://127.0.0.1/x",
        "https://user:pass@127.0.0.1/v1",
        "https://evil.example.com/v1",
        "http://169.254.169.254/latest/meta-data",
        "http://metadata.google.internal/v1",
    ],
)
def test_validate_llm_endpoint_rejects_dangerous_targets(endpoint):
    with pytest.raises(WebError) as exc:
        validate_llm_endpoint(endpoint, _settings(llm_host_allowlist=("169.254.169.254", "127.0.0.1")))
    assert exc.value.error_code == "LLM_ENDPOINT_DENIED"
    assert exc.value.status_code == 400


def test_validate_llm_endpoint_allows_allowlisted_host():
    assert validate_llm_endpoint("http://127.0.0.1:11434/v1/", _settings()) == "http://127.0.0.1:11434/v1"
    assert validate_llm_endpoint(None, _settings()) is None


def test_resolve_llm_merges_overrides_without_storing_plaintext_key():
    conn = resolve_llm(
        LLMOverrides(
            base_url="http://127.0.0.1:11434/v1",
            api_key="sk-temp-secret",
            model="qwen2.5-vl",
            prompt="保留表格结构",
        ),
        _settings(),
    )
    assert conn.base_url == "http://127.0.0.1:11434/v1"
    assert conn.api_key == "sk-temp-secret"
    assert conn.model == "qwen2.5-vl"
    assert conn.prompt == "保留表格结构"
    assert "sk-temp-secret" not in conn.key_hash
    assert len(conn.key_hash) == 16


def test_resolve_llm_uses_server_default_base_url():
    conn = resolve_llm(None, _settings())
    assert conn.base_url == "http://127.0.0.1:18765/v1"
    assert conn.api_key == "sk-server"
    assert conn.model == "gpt-4o"


def test_resolve_llm_requires_key_and_enforces_prompt_limit():
    with pytest.raises(WebError) as exc:
        resolve_llm(None, _settings(openai_api_key=""))
    assert exc.value.error_code == "LLM_NOT_CONFIGURED"

    with pytest.raises(WebError) as exc:
        resolve_llm(LLMOverrides(prompt="x" * 101), _settings())
    assert exc.value.error_code == "PROMPT_TOO_LONG"
    assert exc.value.status_code == 413
