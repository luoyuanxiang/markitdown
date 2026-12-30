"""Central configuration for the MarkItDown web workbench.

All limits and credentials are read from environment variables at import time.
Credentials never leave the server process.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from markitdown._archive import ArchiveLimits
from markitdown._pdf_limits import PdfLimits

PACKAGE_DIR = Path(__file__).resolve().parents[2]
STATIC_DIR = Path(os.environ["MDW_STATIC_DIR"]) if os.environ.get("MDW_STATIC_DIR") else (PACKAGE_DIR / "web" / "dist")


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _csv_env(name: str) -> tuple[str, ...]:
    raw = os.environ.get(name, "")
    return tuple(item.strip().lower() for item in raw.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    """Runtime settings resolved once on startup."""

    max_file_bytes: int = _int_env("MDW_MAX_FILE_BYTES", 20 * 1024 * 1024)
    max_batch_files: int = _int_env("MDW_MAX_BATCH_FILES", 10)
    max_batch_total_bytes: int = _int_env("MDW_MAX_BATCH_TOTAL_BYTES", 50 * 1024 * 1024)
    max_concurrent: int = max(1, _int_env("MDW_MAX_CONCURRENT", 2))
    conversion_timeout: float = _float_env("MDW_CONVERSION_TIMEOUT", 60.0)
    max_url_bytes: int = _int_env("MDW_MAX_URL_BYTES", 10 * 1024 * 1024)
    url_timeout: float = _float_env("MDW_URL_TIMEOUT", 10.0)
    max_markdown_bytes: int = _int_env("MDW_MAX_MARKDOWN_BYTES", 2 * 1024 * 1024)
    url_allowlist: tuple[str, ...] = _csv_env("MDW_URL_ALLOWLIST")
    llm_host_allowlist: tuple[str, ...] = _csv_env("MDW_LLM_HOST_ALLOWLIST")
    llm_timeout: float = _float_env("MDW_LLM_TIMEOUT", 45.0)
    llm_max_prompt_chars: int = _int_env("MDW_LLM_MAX_PROMPT_CHARS", 4000)
    llm_max_output_chars: int = _int_env("MDW_LLM_MAX_OUTPUT_CHARS", 100_000)
    llm_override_cache: int = max(1, _int_env("MDW_LLM_OVERRIDE_CACHE", 16))

    enable_plugins: bool = os.environ.get("MDW_ENABLE_PLUGINS", "").lower() in ("1", "true", "yes")
    openai_api_key: str = os.environ.get("OPENAI_API_KEY", "")
    openai_base_url: str = os.environ.get("OPENAI_BASE_URL", "")
    llm_model: str = os.environ.get("MARKITDOWN_LLM_MODEL", "gpt-4o")
    docintel_endpoint: str = os.environ.get("MARKITDOWN_DOCINTEL_ENDPOINT", "")
    docintel_key: str = os.environ.get("AZURE_API_KEY", "")
    cu_endpoint: str = os.environ.get("MARKITDOWN_CU_ENDPOINT", "")

    archive_limits: ArchiveLimits = ArchiveLimits(
        max_member_bytes=8 * 1024 * 1024,
        max_total_bytes=32 * 1024 * 1024,
        max_entries=200,
        max_depth=4,
        max_compression_ratio=50.0,
    )
    pdf_limits: PdfLimits = PdfLimits(
        max_input_bytes=20 * 1024 * 1024,
        max_chars_per_page=50_000,
        max_total_chars=500_000,
        max_output_chars=2_000_000,
    )

    @property
    def url_enabled(self) -> bool:
        """URL conversion is opt-in via an explicit domain allowlist."""
        return bool(self.url_allowlist)


SETTINGS = Settings()

# Extensions accepted by the file entry point. Content sniffing additionally
# rejects executables and mismatched magic headers.
ALLOWED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".pdf", ".docx", ".pptx", ".xlsx", ".xls", ".csv", ".tsv",
        ".json", ".xml", ".yaml", ".yml", ".html", ".htm", ".txt",
        ".md", ".markdown", ".epub", ".zip", ".msg", ".ipynb", ".rss",
        ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff",
        ".wav", ".mp3", ".m4a",
    }
)

# Names displayed in the UI's "supported formats" dropdown, mirroring the
# three-column taxonomy of the MarkItDown website.
FORMAT_GROUPS: dict[str, list[str]] = {
    "文档": ["PDF", "扫描版 PDF", "EPUB", "PPT", "DOC", "Word", "TXT"],
    "数据与表格": ["表格", "Excel", "CSV", "JSON", "IPYNB"],
    "网页与图片": ["URL", "HTML", "图片", "音频"],
    "Markdown 工具": ["在线预览", "格式复制", "源码查看", "AI 解析"],
    "智能解析": ["OCR 文字识别", "自定义 Prompt 解析"],
    "导出 Markdown": ["单文件下载", "批量 ZIP 打包"],
    "Markdown 导出": ["PDF", "Word", "PPT", "Excel", "HTML"],
}

# Reverse conversion targets: key -> (display label, MIME type, file extension)
EXPORT_FORMATS: dict[str, tuple[str, str, str]] = {
    "pdf": ("PDF 文档", "application/pdf", ".pdf"),
    "docx": ("Word 文档", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"),
    "pptx": ("PowerPoint 演示", "application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx"),
    "xlsx": ("Excel 表格", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    "html": ("独立 HTML", "text/html; charset=utf-8", ".html"),
}


@dataclass(frozen=True)
class LLMPreset:
    """One OpenAI-compatible provider preset; the single source of truth.

    ``hosts`` are derived into the outbound allowlist, ``console_url`` is the
    only external link handed to the browser, and the first entry of each model
    tuple is the recommended default.
    """

    id: str
    label: str
    group: str
    base_url: str
    text_models: tuple[str, ...]
    vision_models: tuple[str, ...]
    hosts: tuple[str, ...]
    console_url: str
    needs_key: bool = True


# Verified against each provider's official documentation on 2026-12-30.
# Models iterate quickly: updating a provider only requires editing this table.
LLM_PRESETS: dict[str, LLMPreset] = {
    item.id: item
    for item in (
        LLMPreset(
            id="deepseek", label="DeepSeek", group="国内大厂",
            base_url="https://api.deepseek.com",
            text_models=("deepseek-v4-pro", "deepseek-flash"),
            vision_models=("deepseek-flash",),
            hosts=("api.deepseek.com",),
            console_url="https://platform.deepseek.com/api_keys",
        ),
        LLMPreset(
            id="bailian", label="阿里云百炼", group="国内大厂",
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            text_models=("qwen4-max", "qwen4-35b-a3b", "qwen3.8-flash", "qwen3.7-plus", "qwen3.8-max"),
            vision_models=("qwen4-max", "qwen3.8-flash", "qwen3.7-plus", "qwen3.8-max", "qwen3.7-flash"),
            hosts=("dashscope.aliyuncs.com",),
            console_url="https://bailian.console.aliyun.com/?tab=model/",
        ),
        LLMPreset(
            id="zhipu", label="智谱 AI", group="国内大厂",
            base_url="https://open.bigmodel.cn/api/paas/v4/",
            text_models=("glm-5.4", "glm-5.3", "glm-5.2", "glm-5.1", "glm-4.7-flash"),
            vision_models=("glm-5.4", "glm-5.3-flash", "glm-5v-turbo", "glm-4.6v", "glm-ocr"),
            hosts=("open.bigmodel.cn", "bigmodel.cn"),
            console_url="https://bigmodel.cn/usercenter/proj-mgmt/apikeys",
        ),
        LLMPreset(
            id="kimi", label="月之暗面 Kimi", group="国内大厂",
            base_url="https://api.moonshot.cn/v1",
            text_models=("kimi-k3.1-pro", "kimi-k3.1-pro-highspeed", "kimi-k3.2-flash", "kimi-k3", "kimi-k2.6"),
            vision_models=("kimi-k3.1-pro", "kimi-k3.1-pro-highspeed", "kimi-k3.2-flash", "kimi-k3"),
            hosts=("api.moonshot.cn",),
            console_url="https://platform.kimi.com/console/api-keys",
        ),
        LLMPreset(
            id="volcengine", label="火山方舟", group="国内大厂",
            base_url="https://ark.cn-beijing.volces.com/api/v3",
            text_models=(
                "doubao-seed-2-2-turbo-261215", "doubao-seed-2-1-pro-260915",
                "doubao-seed-2-1-lite-260915", "coze-2-2-turbo-261215", "doubao-seed-evolving",
            ),
            vision_models=(
                "doubao-seed-2-2-turbo-261215", "doubao-seed-2-1-pro-260915",
                "doubao-seed-2-1-lite-260915", "doubao-seed-evolving", "kimi-k3-2-flash-261221",
            ),
            hosts=("ark.cn-beijing.volces.com", "ark.volcengine.com"),
            console_url="https://ark.volcengine.com/region:cn-beijing/apikey",
        ),
        LLMPreset(
            id="qianfan", label="百度千帆", group="国内大厂",
            base_url="https://qianfan.baidubce.com/v2",
            text_models=("ernie-5.1", "ernie-5.0", "ernie-5.0-thinking-preview", "ernie-4.5", "ernie-x1.1-preview"),
            vision_models=("ernie-4.5-turbo-vl", "DeepSeek-V4.1-Flash-1017", "Unlimited-OCR-2"),
            hosts=("qianfan.baidubce.com", "qianfan.baidu.com", "api.baiduqianfan.ai"),
            console_url="https://qianfan.cloud.baidu.com/",
        ),
        LLMPreset(
            id="hunyuan", label="腾讯混元", group="国内大厂",
            base_url="https://tokenhub.tencentmaas.com/v1",
            text_models=("hy4-flash", "hy4", "hy3"),
            vision_models=("hy4",),
            hosts=("tokenhub.tencentmaas.com", "api.hunyuan.cloud.tencent.com"),
            console_url="https://console.cloud.tencent.com/tokenhub/apikey",
        ),
        LLMPreset(
            id="minimax", label="MiniMax", group="国内大厂",
            base_url="https://api.minimax.cn/v1",
            text_models=("MiniMax-M4", "MiniMax-M4-Highspeed", "MiniMax-M3.1-Flash", "MiniMax-M3", "DeepSeek-Flash"),
            vision_models=("MiniMax-M4", "MiniMax-M4-Highspeed", "MiniMax-M3.1-Flash", "MiniMax-M3", "DeepSeek-Flash"),
            hosts=("api.minimax.cn",),
            console_url="https://platform.minimax.cn/user-center/basic-information/interface-key",
        ),
        LLMPreset(
            id="stepfun", label="阶跃星辰", group="国内大厂",
            base_url="https://api.stepfun.com/v1",
            text_models=("step-5", "step-3.7-flash", "step-3.5-flash-2603", "step-3.5-flash", "step-5-preview"),
            vision_models=("step-5", "step-3.7-flash"),
            hosts=("api.stepfun.com",),
            console_url="https://platform.stepfun.com/interface-key",
        ),
        LLMPreset(
            id="siliconflow", label="硅基流动", group="聚合与海外",
            base_url="https://api.siliconflow.cn/v1",
            text_models=(
                "deepseek-ai/DeepSeek-V4-Flash", "deepseek-ai/DeepSeek-V4-Pro",
                "zai-org/GLM-5.3-Flash", "moonshotai/Kimi-K2.7-Code", "Qwen/Qwen3-VL-32B-Instruct",
            ),
            vision_models=("Qwen/Qwen3-VL-32B-Instruct", "moonshotai/Kimi-K2.7-Code"),
            hosts=("api.siliconflow.cn",),
            console_url="https://cloud.siliconflow.cn/models",
        ),
        LLMPreset(
            id="openai", label="OpenAI", group="聚合与海外",
            base_url="https://api.openai.com/v1",
            text_models=("gpt-6.2-sol", "gpt-6.3-astra", "gpt-6.1-terra", "gpt-6-luna"),
            vision_models=("gpt-6.1-terra", "gpt-6.3-astra", "gpt-6.2-sol", "gpt-6-luna"),
            hosts=("api.openai.com",),
            console_url="https://platform.openai.com/api-keys",
        ),
        LLMPreset(
            id="ollama", label="本地 Ollama", group="本地",
            base_url="http://127.0.0.1:11434/v1",
            text_models=("qwen3:8b", "qwen3:14b", "llama3.3:8b", "gemma3:12b"),
            vision_models=("qwen3-vl:8b", "gemma3:12b", "llama3.2-vision:11b"),
            hosts=("127.0.0.1", "localhost"),
            console_url="https://ollama.com/library",
            needs_key=False,
        ),
    )
}
