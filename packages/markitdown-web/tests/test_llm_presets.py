"""Provider preset table, allowlist derivation, and model routing."""

import socket
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

from markitdown_web.config import LLM_PRESETS, Settings
from markitdown_web.converters.engine import ConversionEngine
from markitdown_web.converters.guard import WebError
from markitdown_web.converters.llm_guard import (
    default_llm_hosts,
    ocr_plugin_available,
    preset_hosts,
    resolve_llm,
    select_preset,
    validate_llm_endpoint,
)
from markitdown_web.schemas import LLMOverrides

GROUPS = {"国内大厂", "聚合与海外", "本地"}


@pytest.fixture
def dns_ok(monkeypatch):
    """Avoid depending on outbound DNS while exercising public preset hosts."""

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(socket.AF_INET, None, None, None, ("1.1.1.1", 0))],
    )


def _settings(**overrides):
    base = Settings(
        openai_base_url="http://127.0.0.1:18765/v1",
        llm_host_allowlist=("127.0.0.1",),
        openai_api_key="sk-server",
        llm_model="gpt-4o",
    )
    for key, value in overrides.items():
        base = base.__class__(**{**base.__dict__, key: value})
    return base


def test_preset_table_is_complete_and_well_formed():
    assert len(LLM_PRESETS) == 12
    for preset_id, preset in LLM_PRESETS.items():
        assert preset.id == preset_id
        assert preset.label and preset.group in GROUPS
        assert preset.base_url.startswith(("http://", "https://"))
        assert preset.text_models and preset.vision_models
        assert preset.hosts
        assert urlsplit(preset.console_url).scheme == "https"
        assert preset.needs_key or preset.id == "ollama"
        assert preset.base_url and urlsplit(preset.base_url).hostname in preset.hosts


def test_preset_hosts_are_derived_into_allowlist():
    hosts = preset_hosts()
    assert "api.deepseek.com" in hosts
    assert "tokenhub.tencentmaas.com" in hosts
    assert "127.0.0.1" in hosts
    assert hosts <= default_llm_hosts(_settings())
    assert default_llm_hosts(_settings(llm_host_allowlist=())) == hosts | {"127.0.0.1"}


def test_unknown_preset_is_rejected():
    assert select_preset(None) is None
    assert select_preset("deepseek") is LLM_PRESETS["deepseek"]
    with pytest.raises(WebError) as exc:
        select_preset("not-a-provider")
    assert exc.value.error_code == "LLM_PRESET_UNKNOWN"
    with pytest.raises(WebError) as exc:
        resolve_llm(LLMOverrides(preset="not-a-provider"), _settings())
    assert exc.value.error_code == "LLM_PRESET_UNKNOWN"


def test_preset_host_is_allowed_but_unknown_host_still_denied(dns_ok):
    assert validate_llm_endpoint(LLM_PRESETS["deepseek"].base_url, _settings()) == "https://api.deepseek.com"
    with pytest.raises(WebError) as exc:
        validate_llm_endpoint("https://evil.example.com/v1", _settings())
    assert exc.value.error_code == "LLM_ENDPOINT_DENIED"


def test_resolve_llm_with_preset_splits_text_and_vision_models(dns_ok):
    conn = resolve_llm(
        LLMOverrides(preset="deepseek", api_key="sk-temp"),
        _settings(openai_api_key=""),
    )
    preset = LLM_PRESETS["deepseek"]
    assert conn.base_url == preset.base_url
    assert conn.model == preset.text_models[0]
    assert conn.vision_model == preset.vision_models[0]
    assert conn.api_key == "sk-temp"


def test_custom_model_names_pass_through_preset(dns_ok):
    conn = resolve_llm(
        LLMOverrides(
            preset="bailian",
            api_key="sk-temp",
            model="my-new-text-model",
            vision_model="my-new-vl-model",
        ),
        _settings(),
    )
    assert conn.model == "my-new-text-model"
    assert conn.vision_model == "my-new-vl-model"


def test_ollama_preset_needs_no_api_key(dns_ok):
    conn = resolve_llm(LLMOverrides(preset="ollama"), _settings(openai_api_key=""))
    assert conn.base_url == "http://127.0.0.1:11434/v1"
    assert conn.api_key  # local placeholder, never a real credential
    assert conn.vision_model == "qwen3-vl:8b"


def test_metadata_and_embedded_credentials_still_blocked(dns_ok):
    for endpoint in ("http://169.254.169.254/v1", "https://user:pass@api.deepseek.com/v1", "file:///etc/passwd"):
        with pytest.raises(WebError) as exc:
            validate_llm_endpoint(endpoint, _settings())
        assert exc.value.error_code == "LLM_ENDPOINT_DENIED"


def test_capabilities_expose_presets_without_secrets(client):
    body = client.get("/api/capabilities").json()
    presets = body["llm_presets"]
    assert len(presets) == 12
    ids = {item["id"] for item in presets}
    assert ids == set(LLM_PRESETS)
    for item in presets:
        assert item["text_models"] and item["vision_models"]
        assert item["console_url"].startswith("https://")
        assert item["hosts"]
    assert all("api_key" not in item for item in presets)
    assert "sk-" not in str(body["llm_presets"])


def test_engine_routes_vision_model_to_ocr_profile(monkeypatch, dns_ok):
    captured: dict = {}

    class FakeMarkItDown:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr("markitdown_web.converters.engine.MarkItDown", FakeMarkItDown)
    engine = ConversionEngine(_settings(openai_api_key=""))
    engine._instances["ocr"] = FakeMarkItDown()
    monkeypatch.setattr(engine, "_cached_client", lambda conn: SimpleNamespace(close=lambda: None))
    captured.clear()

    engine._get("ocr", llm=LLMOverrides(preset="deepseek", api_key="sk-temp"))
    assert captured["llm_model"] == LLM_PRESETS["deepseek"].vision_models[0]
    assert captured["enable_plugins"] is True
    assert "ocr_limits" in captured


def test_engine_routes_text_model_to_ai_analysis(client, monkeypatch, dns_ok):
    capture: dict = {}

    class _Completions:
        def create(self, model, messages):
            capture["model"] = model
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="## 摘要"))])

    monkeypatch.setattr(
        ConversionEngine,
        "_cached_client",
        lambda self, conn: SimpleNamespace(chat=SimpleNamespace(completions=_Completions())),
    )
    response = client.post(
        "/api/analyze",
        json={
            "markdown": "# 季度报告",
            "prompt": "摘要",
            "llm": {"preset": "deepseek", "api_key": "sk-temp"},
        },
    )
    assert response.status_code == 200, response.text
    assert capture["model"] == LLM_PRESETS["deepseek"].text_models[0]
    assert response.json()["model"] == LLM_PRESETS["deepseek"].text_models[0]


def test_request_scoped_ocr_instance_without_server_default_key(monkeypatch, dns_ok):
    """Regression: a preset key must work even with no OPENAI_API_KEY on the server."""

    if not ocr_plugin_available():
        pytest.skip("markitdown-ocr plugin not installed")
    monkeypatch.setattr(
        ConversionEngine,
        "_make_client",
        lambda self, conn: SimpleNamespace(close=lambda: None),
    )
    engine = ConversionEngine(_settings(openai_api_key="", enable_plugins=False))
    assert "ocr" not in engine._instances
    instance = engine._get("ocr", llm=LLMOverrides(preset="deepseek", api_key="sk-temp"))
    assert instance._llm_model == LLM_PRESETS["deepseek"].vision_models[0]


def test_client_cache_key_includes_vision_model(monkeypatch, dns_ok):
    monkeypatch.setattr(
        ConversionEngine,
        "_make_client",
        lambda self, conn: SimpleNamespace(close=lambda: None),
    )
    engine = ConversionEngine(_settings(openai_api_key=""))
    first = resolve_llm(LLMOverrides(preset="deepseek", api_key="sk-a"), _settings())
    second = resolve_llm(
        LLMOverrides(preset="deepseek", api_key="sk-a", vision_model="custom-vl"),
        _settings(),
    )
    engine._cached_client(first)
    engine._cached_client(second)
    assert len(engine._client_cache) == 2
    assert all("sk-a" not in str(key) for key in engine._client_cache)
