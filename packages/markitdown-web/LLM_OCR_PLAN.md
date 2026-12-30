# OCR 与可配置大模型解析 — 实施方案

> 状态：已确认并实施；验证结果见文末「实施验收」
> 适用范围：`packages/markitdown-web/`，核心库 `packages/markitdown` 与 `packages/markitdown-ocr` 保持零改动

## 1. 已确认的需求边界

| 决策项 | 确认结果 |
|---|---|
| OCR 引擎 | 复用仓库自带 `packages/markitdown-ocr` 插件（LLM Vision），与大模型共用视觉后端 |
| 大模型能力 | 视觉后端配置 + 自定义解析 Prompt（OCR/图片描述 + 转换后二次解析） |
| 配置方式 | 服务端环境变量设默认，页面可临时覆盖，仅本次请求内存使用、不落盘、不回显密钥 |
| 解析交互 | 转换后二次触发「AI 解析」，结果区双视图对照，原始 Markdown 始终保留可下载 |
| 出站策略 | 仅允许 http(s) 且命中 `MDW_LLM_HOST_ALLOWLIST` 的主机，可选放行 `127.0.0.1` / `localhost` 供 Ollama 使用，阻断云元数据地址与跳转 |

## 2. 现状核对

- `packages/markitdown-ocr/src/markitdown_ocr/_plugin.py:19-77` 通过 `markitdown.plugin` 入口点注册 4 个优先级 `-1.0` 的转换器（PDF / DOCX / PPTX / XLSX），从 `MarkItDown(...)` 的 kwargs 读取 `llm_client`、`llm_model`、`llm_prompt`、`ocr_limits`。
- `packages/markitdown-ocr/src/markitdown_ocr/_ocr_service.py:26-112` 以 `data:` URI 发送图片到 `client.chat.completions.create(...)`，兼容任意 OpenAI 协议客户端；扫描版 PDF 会整页渲染后识别。
- `packages/markitdown-web/src/markitdown_web/converters/engine.py:38-90` 已预留 `llm_caption` 档位（用 `OPENAI_API_KEY` + `OPENAI_BASE_URL` + `MARKITDOWN_LLM_MODEL`），但未安装 OCR 插件，也未提供请求级模型覆盖或 Prompt 解析接口。
- `packages/markitdown-web/Dockerfile:37-40` 已装 `openai`，但未装 `markitdown-ocr`。
- 现有安全模型：内网免登录、即转即走、无数据库、限额与白名单兜底。本方案延续该模型，不引入持久化状态。

## 3. 后端改动

### 3.1 `config.py`

新增环境变量（均可选，未配置时相关能力标记为不可用）：

| 变量 | 默认值 | 用途 |
|---|---|---|
| `MDW_LLM_HOST_ALLOWLIST` | 空 | 页面可覆盖的 endpoint 主机白名单（逗号分隔）；服务端默认 endpoint 的主机自动放行 |
| `MDW_LLM_TIMEOUT` | `45.0` | 单次大模型调用超时（秒） |
| `MDW_LLM_MAX_PROMPT_CHARS` | `4000` | 自定义 Prompt 长度上限 |
| `MDW_LLM_MAX_OUTPUT_CHARS` | `100000` | AI 解析输出长度上限 |
| `MDW_LLM_OVERRIDE_CACHE` | `16` | 请求级客户端实例 LRU 上限（仅内存，进程退出即失效） |
| `MDW_OCR_MAX_IMAGE_BYTES` | 沿用 `OCRLimits()` | 传给 `markitdown_ocr._limits.OCRLimits` 做单图/像素封顶 |

`CapabilitiesResponse` 增加不暴露密钥的公开信息：`ocr_enabled`、`llm_defaults = { model, base_url_host, has_api_key }`。

### 3.2 `schemas.py` / `capabilities.py`

- `LLMOverrides`：`base_url: str | None`、`api_key: str | None`、`model: str | None`（均为可选，留空继承服务端默认）。
- `AnalyzeRequest`：`markdown: str`、`prompt: str`、`llm: LLMOverrides | None`。
- `AnalyzeResponse`：`content: str`、`model: str`、`elapsed_ms: int`、`truncated: bool`。
- 能力档位新增 `ocr`（label「视觉 OCR 解析」，可用性取决于服务端是否配置 `OPENAI_API_KEY` 且 OCR 插件已安装；提示 `OPENAI_API_KEY` + 安装 `markitdown-ocr`）。
- 原有 `llm_caption` 档位保留，避免破坏既有行为；选择 `ocr` 时 `enable_plugins=True` 并传 `llm_prompt`（若页面填了自定义 Prompt）。

### 3.3 `converters/llm_guard.py`（新增）

请求级 endpoint 校验，防止「可配置」变成服务端任意出站请求：

1. 仅允许 `http://` 与 `https://`，拒绝 `file://`、`gopher://` 等协议。
2. 解析主机名，必须在 `MDW_LLM_HOST_ALLOWLIST` 或服务端默认 endpoint 的主机集合内（大小写无关、去端口比对）。
3. 显式阻断云元数据地址 `169.254.169.254`、`metadata.google.internal` 及 IPv6 等价形式。
4. OpenAI 客户端设置 `max_retries=0`、`timeout=MDW_LLM_TIMEOUT`，禁止跟随重定向（在 `default_headers` / httpx client 层配置 `follow_redirects=False`）。
5. 校验失败返回 `WebError("LLM_ENDPOINT_DENIED", ..., 400)`。

### 3.4 `converters/engine.py`

- `build_llm_client(llm: LLMOverrides | None) -> tuple[OpenAI, str]`：合并服务端默认与请求级覆盖，按 `(base_url, model, api_key_hash)` 缓存客户端实例（LRU，仅内存；不记录密钥明文）。
- `_get(profile, *, strict_pdf=True, llm=None)`：
  - `ocr` 档位：`MarkItDown(enable_plugins=True, llm_client=client, llm_model=model, llm_prompt=..., ocr_limits=..., **common)`；
  - 当页面覆盖配置时构建请求级实例（走缓存），不修改预建实例池，避免并发串配置。
- `analyze_markdown(markdown, prompt, llm)`：调用 `client.chat.completions.create(model=..., messages=[system, user])`，返回文本、模型名与耗时；输出超过上限时截断并标记 `truncated`。
- 错误映射：`openai.APIError` / `httpx` 异常 → `WebError("LLM_ERROR", "...", 502)`；超时 → `WebError("LLM_TIMEOUT", "...", 504)`；OCR 插件内部对单图失败已有降级，不阻塞主转换。

### 3.5 `routers/analyze.py`（新增）与 `main.py`

- `POST /api/analyze`：`200` 返回 `AnalyzeResponse`；请求体大小受 `MDW_MAX_MARKDOWN_BYTES` 约束。
- `main.py` 注册路由，并把异常处理器路径覆盖扩展到 `/api/analyze`。
- `/api/health` 附带 `ocr_enabled`、`llm_default_configured`。

## 4. 前端改动

| 文件 | 改动 |
|---|---|
| `web/src/api/client.ts` | `ProfileName` 增加 `'ocr'`；新增 `LLMOverrides`、`AnalyzeRequest`、`AnalyzeResponse` 类型与 `analyzeMarkdown()`；`Capabilities` 增加 `ocr_enabled`、`llm_defaults` |
| `web/src/components/OptionsPanel.vue` | 增加「大模型与 OCR 配置」折叠区：Endpoint、API Key（password，不回显）、模型名、自定义 OCR/解析 Prompt；展示服务端默认模型与「已配置」状态；留空即继承服务端默认；选择 `ocr` 档位时自动提示需视觉模型 |
| `web/src/components/AiAnalysisPanel.vue`（新增） | 结果区双视图切换「原始 Markdown / AI 解析」，「AI 解析」触发按钮、显示所用模型与耗时、复制与下载 `.md`；失败时原文不受影响 |
| `web/src/components/MarkdownPreview.vue` | 集成 `AiAnalysisPanel`，保持既有「渲染 / 源码」切换 |
| `web/src/components/SiteHeader.vue` | 「功能」下拉补充「OCR 文字识别」「AI 解析」入口 |
| `web/src/App.vue` | 管理 `llmOverrides` 状态，透传给转换与解析请求；能力探测不可用时禁用对应入口并说明原因 |

视觉继续沿用现有浅色极简风与紧凑按钮图标（`.btn svg { width: 15px; height: 15px; }`），不引入外部 CDN。

## 5. 容器与文档

- `Dockerfile`：`COPY packages/markitdown-ocr /app/packages/markitdown-ocr`，安装 `"/app/packages/markitdown-ocr[llm]"` 使 entry point 被 discovery；其余安全设置（只读根、`nobody`、tmpfs）不变。
- `compose.yaml`：补充 `MDW_LLM_HOST_ALLOWLIST`、`MDW_LLM_TIMEOUT` 等可选环境变量注释示例，默认不填密钥。
- `README.md` / `PROPOSAL.md` / 本方案文档：同步 OCR 与大模型配置项、使用方式和出站白名单说明。

## 6. 测试与验收

| 层级 | 验证项 |
|---|---|
| 单测 `tests/test_llm_guard.py` | 协议白名单、主机白名单、元数据地址阻断、默认 endpoint 自动放行、重定向禁止 |
| 单测 `tests/test_ocr_llm.py` | `ocr` 档位能力探测、请求级覆盖不污染全局实例、Prompt 长度上限、`/api/analyze` 用 mock OpenAI 客户端验证输出/耗时/截断与错误码 |
| 既有测试 | 30 项 pytest 全部保持通过 |
| 前端 | `vue-tsc --noEmit && vite build` 通过 |
| 容器 | 重建 `markitdown-web:local`，确认 `markitdown --list-plugins` 可见 `ocr`，服务健康与静态产物哈希一致 |
| 端到端 | 未配置密钥时 OCR/AI 入口显示未启用且主链路正常；配置 mock endpoint 后完成一次「扫描 PDF → OCR → AI 解析」全链路（端点命中白名单） |

## 7. 明确不做的事

- 不写数据库、不持久化任何配置或转换结果、不在响应或日志中回显 API Key。
- 不修改 `packages/markitdown` 与 `packages/markitdown-ocr` 源码，只作为依赖装入镜像。
- 不引入本地 Tesseract / PaddleOCR 模型，不扩大镜像体积。
- 不开放任意 endpoint 出站；页面配置的主机必须命中白名单。

---

## 实施验收

- 后端 48 项 pytest 全部通过（原 30 项 + 新增 18 项，覆盖 endpoint 白名单、元数据阻断、凭据隔离、Prompt/输出上限、`/api/analyze` 契约与请求级客户端隔离）。
- 前端 `vue-tsc --noEmit && vite build` 通过，产物 `index-CT2ohZYR.js`（361.48 KB）+ `index-BI30xX4N.css`（32.02 KB），与容器内 `/app/static` 哈希一致。
- 容器 `markitdown-web:local` 重建成功，`markitdown --list-plugins` 显示 `ocr` 插件已发现；服务运行于 `http://127.0.0.1:8080`。
- 真实客户端端到端（容器内本地 mock OpenAI 兼容服务）：`ocr` 档位可用、`/api/analyze` 返回 200、`ocr` 档位转换 `test.json` 返回 200；服务端拦截 `169.254.169.254` 与未配置密钥场景均返回预期错误码。
- 实施期间修复真实缺陷：`resolve_llm()` 在无页面覆盖时漏用了服务端 `OPENAI_BASE_URL`，导致默认端点退回 `api.openai.com`；修正后增加回归单测。
