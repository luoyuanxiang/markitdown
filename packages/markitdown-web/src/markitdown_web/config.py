"""MarkItDown Web 工作台的集中配置。

所有限额与凭据都在模块导入时从环境变量读取一次，凭据不会离开服务端进程。
本模块是配置常量与服务商预设的「单一真源」：能力接口、白名单派生与前端卡片
都从这里取值，避免多处硬编码产生不一致。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from markitdown._archive import ArchiveLimits
from markitdown._pdf_limits import PdfLimits

# 包根目录（src/markitdown_web/config.py 向上两级即 packages/markitdown-web）。
PACKAGE_DIR = Path(__file__).resolve().parents[2]
# 容器通过 MDW_STATIC_DIR 指向构建产物；本地开发回退到前端 dist 目录。
STATIC_DIR = Path(os.environ["MDW_STATIC_DIR"]) if os.environ.get("MDW_STATIC_DIR") else (PACKAGE_DIR / "web" / "dist")


def _int_env(name: str, default: int) -> int:
    """读取整型环境变量，缺失或非法时回退到默认值。

    参数:
        name: 环境变量名。
        default: 变量缺失、为空或无法解析为整数时返回的默认值。

    返回:
        解析后的整数，或 ``default``。
    """
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    """读取浮点型环境变量，缺失或非法时回退到默认值。

    参数:
        name: 环境变量名。
        default: 变量缺失、为空或无法解析为浮点数时返回的默认值。

    返回:
        解析后的浮点数，或 ``default``。
    """
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _csv_env(name: str) -> tuple[str, ...]:
    """读取逗号分隔的环境变量并归一化为小写元组。

    参数:
        name: 环境变量名。

    返回:
        去除空白、丢弃空项并转为小写后的主机名元组；变量未设置时为空元组。
    """
    raw = os.environ.get(name, "")
    return tuple(item.strip().lower() for item in raw.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    """启动时解析一次的运行时设置，之后全局只读。

    限额类字段统一由环境变量注入，便于在不改代码的前提下按部署规模调整；
    冻结 dataclass 保证运行期不会被意外改写。
    """

    # 单文件、批量、并发与超时等资源上限。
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

    # 服务端默认凭据与高级档位开关；密钥仅存在于进程内存中。
    enable_plugins: bool = os.environ.get("MDW_ENABLE_PLUGINS", "").lower() in ("1", "true", "yes")
    openai_api_key: str = os.environ.get("OPENAI_API_KEY", "")
    openai_base_url: str = os.environ.get("OPENAI_BASE_URL", "")
    llm_model: str = os.environ.get("MARKITDOWN_LLM_MODEL", "gpt-4o")
    docintel_endpoint: str = os.environ.get("MARKITDOWN_DOCINTEL_ENDPOINT", "")
    docintel_key: str = os.environ.get("AZURE_API_KEY", "")
    cu_endpoint: str = os.environ.get("MARKITDOWN_CU_ENDPOINT", "")

    # 交给核心库的归档与 PDF 限额，用于抵御 ZIP 炸弹与超大 PDF。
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
        """URL 转换是否可用。

        采用显式域名白名单的「默认关闭」策略：只有配置了 MDW_URL_ALLOWLIST 才放行，
        避免服务端被当作任意内网地址的抓取代理。

        返回:
            白名单非空时返回 ``True``。
        """
        return bool(self.url_allowlist)


SETTINGS = Settings()

# 文件上传入口接受的扩展名。除扩展名外，内容嗅探还会拒绝可执行文件与
# 文件头不匹配的载荷，因此该集合只是第一层过滤。
ALLOWED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".pdf", ".docx", ".pptx", ".xlsx", ".xls", ".csv", ".tsv",
        ".json", ".xml", ".yaml", ".yml", ".html", ".htm", ".txt",
        ".md", ".markdown", ".epub", ".zip", ".msg", ".ipynb", ".rss",
        ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff",
        ".wav", ".mp3", ".m4a",
    }
)

# 前端「支持的格式」下拉中展示的名称，沿用 MarkItDown 官网的三列分类法。
FORMAT_GROUPS: dict[str, list[str]] = {
    "文档": ["PDF", "扫描版 PDF", "EPUB", "PPT", "DOC", "Word", "TXT"],
    "数据与表格": ["表格", "Excel", "CSV", "JSON", "IPYNB"],
    "网页与图片": ["URL", "HTML", "图片", "音频"],
    "Markdown 工具": ["在线预览", "格式复制", "源码查看", "AI 解析"],
    "智能解析": ["OCR 文字识别", "自定义 Prompt 解析"],
    "导出 Markdown": ["单文件下载", "批量 ZIP 打包"],
    "Markdown 导出": ["PDF", "Word", "PPT", "Excel", "HTML"],
}

# 反向导出目标：键 -> (展示名称, MIME 类型, 文件扩展名)。
EXPORT_FORMATS: dict[str, tuple[str, str, str]] = {
    "pdf": ("PDF 文档", "application/pdf", ".pdf"),
    "docx": ("Word 文档", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"),
    "pptx": ("PowerPoint 演示", "application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx"),
    "xlsx": ("Excel 表格", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    "html": ("独立 HTML", "text/html; charset=utf-8", ".html"),
}


@dataclass(frozen=True)
class LLMPreset:
    """一家 OpenAI 兼容服务商的预设，是全链路的单一真源。

    ``hosts`` 会被派生进出站白名单，``console_url`` 是唯一交给浏览器的外链，
    两个模型元组的首项即推荐默认值。前端卡片、能力接口与请求校验均以此为准。

    属性:
        id: 预设唯一标识，页面与请求体中使用。
        label: 卡片上展示的厂商名称。
        group: 分组名（国内大厂 / 聚合与海外 / 本地）。
        base_url: OpenAI 兼容端点地址。
        text_models: 可用于 AI 文本解析的模型候选。
        vision_models: 可用于 OCR 与图片描述的视觉模型候选。
        hosts: 该厂商允许访问的主机集合。
        console_url: 控制台或 API Key 申请页地址。
        needs_key: 是否需要 API Key；本地 Ollama 为 ``False``。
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


# 已逐家对照 2026-12-30 的官方文档核实端点与模型名。模型迭代较快，
# 更新某家厂商只需改动本表，无需触碰白名单、能力接口或前端代码。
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
