from dataclasses import replace
from types import SimpleNamespace

from markitdown_web.config import SETTINGS, Settings
from markitdown_web.converters.engine import ConversionEngine
from markitdown_web.schemas import LLMOverrides


def _dummy_client(content: str, capture: dict):
    class _Completions:
        def create(self, model, messages):
            capture["model"] = model
            capture["messages"] = messages
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    return SimpleNamespace(chat=SimpleNamespace(completions=_Completions()))


def test_capabilities_expose_ocr_and_non_secret_llm_defaults(client):
    response = client.get("/api/capabilities")
    assert response.status_code == 200
    body = response.json()
    names = [p["name"] for p in body["profiles"]]
    assert "ocr" in names
    defaults = body["llm_defaults"]
    assert "model" in defaults
    assert "host_allowlist" in defaults
    assert "127.0.0.1" in defaults["host_allowlist"]
    assert "api_key" not in defaults
    assert "sk-" not in response.text
    assert isinstance(body["ocr_enabled"], bool)


def test_health_reports_llm_flags(client):
    body = client.get("/api/health").json()
    assert "ocr_enabled" in body
    assert "llm_default_configured" in body


def test_analyze_denies_metadata_and_unknown_hosts(client):
    for endpoint in ("http://169.254.169.254/v1", "https://evil.example.com/v1", "file:///etc/passwd"):
        response = client.post(
            "/api/analyze",
            json={
                "markdown": "# 标题",
                "prompt": "摘要",
                "llm": {"base_url": endpoint, "api_key": "sk-temp", "model": "gpt-4o"},
            },
        )
        assert response.status_code == 400, response.text
        assert response.json()["error_code"] == "LLM_ENDPOINT_DENIED"


def test_analyze_requires_credentials_and_caps_prompt(client):
    if not SETTINGS.openai_api_key:
        missing = client.post("/api/analyze", json={"markdown": "# 标题", "prompt": "摘要"})
        assert missing.status_code == 400
        assert missing.json()["error_code"] == "LLM_NOT_CONFIGURED"

    long_prompt = client.post(
        "/api/analyze",
        json={"markdown": "# 标题", "prompt": "x" * (SETTINGS.llm_max_prompt_chars + 1)},
    )
    assert long_prompt.status_code == 413
    assert long_prompt.json()["error_code"] == "PROMPT_TOO_LONG"


def test_analyze_success_with_temporary_override(client, monkeypatch):
    capture: dict = {}
    monkeypatch.setattr(
        ConversionEngine,
        "_cached_client",
        lambda self, conn: _dummy_client("## 摘要\n\n- 关键点", capture),
    )
    response = client.post(
        "/api/analyze",
        json={
            "markdown": "# 季度报告\n\n| 产品 | Q3 |\n| --- | --- |\n| 手工具 | 4210k |",
            "prompt": "提取关键数据",
            "llm": {
                "base_url": "http://127.0.0.1:11434/v1",
                "api_key": "sk-temp",
                "model": "qwen2.5-vl",
            },
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["content"] == "## 摘要\n\n- 关键点"
    assert body["model"] == "qwen2.5-vl"
    assert body["truncated"] is False
    assert body["elapsed_ms"] >= 0
    assert capture["model"] == "qwen2.5-vl"
    assert "提取关键数据" in capture["messages"][1]["content"]
    assert "季度报告" in capture["messages"][1]["content"]


def test_analyze_truncates_oversized_output(client, monkeypatch):
    engine = client.app.state.engine
    original = engine.settings
    engine.settings = replace(original, llm_max_output_chars=12)
    monkeypatch.setattr(
        ConversionEngine,
        "_cached_client",
        lambda self, conn: _dummy_client("这是一段超过上限的模型输出内容", {}),
    )
    try:
        response = client.post(
            "/api/analyze",
            json={
                "markdown": "# 标题",
                "prompt": "摘要",
                "llm": {"api_key": "sk-temp", "model": "gpt-4o"},
            },
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["truncated"] is True
        assert len(body["content"]) == 12
    finally:
        engine.settings = original


def test_request_scoped_client_does_not_mutate_prebuilt_instances(monkeypatch):
    monkeypatch.setattr(
        ConversionEngine,
        "_make_client",
        lambda self, conn: SimpleNamespace(close=lambda: None),
    )
    engine = ConversionEngine(
        Settings(
            enable_plugins=True,
            openai_api_key="sk-server-default",
            llm_host_allowlist=("127.0.0.1",),
        )
    )
    original = engine._instances["plugins"]
    instance = engine._get(
        "plugins",
        llm=LLMOverrides(
            base_url="http://127.0.0.1:11434/v1",
            api_key="sk-temp-secret",
            model="qwen2.5-vl",
        ),
    )
    assert instance is not original
    assert engine._instances["plugins"] is original
    assert len(engine._client_cache) == 2
    assert all("sk-temp-secret" not in str(k) for k in engine._client_cache)
