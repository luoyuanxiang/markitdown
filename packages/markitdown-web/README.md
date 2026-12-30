# MarkItDown Web Workbench

基于 [MarkItDown](../../README.md) 的内网在线转换工作台，作为仓库内的**本地增量子包**，不修改核心库与上游构建配置。

> 上游 `README.md` 将 Web 服务与浏览器 UI 列为 out of scope；本子包仅供自托管使用，请勿作为上游 PR 提交。

## 能力

- **正向**：单文件、批量文件、URL 三种输入，统一输出 Markdown
- **反向（互转）**：Markdown 可导出为 PDF / Word（DOCX）/ PPT（PPTX）/ Excel（XLSX）/ 独立 HTML；既可在「反向导出」页粘贴或拖入 `.md`，也可在转换结果区一键点选目标格式，形成 `PDF → Markdown → PDF / Word / ...` 往返
- 实时预览 / 源码切换、一键复制、下载 `.md`、批量打包 ZIP
- **OCR 与智能解析**：安装仓库自带 `markitdown-ocr` 插件，识别扫描版 PDF 与 Office 内嵌图片文字；可在页面临时配置 OpenAI 兼容 endpoint / API Key / 视觉模型 / OCR 提示词；转换后可二次触发「AI 解析」按自定义 Prompt 处理，原 Markdown 与 AI 结果双视图对照
- **12 家服务商预设**：DeepSeek、阿里百炼、智谱、Kimi、火山方舟、百度千帆、腾讯混元、MiniMax、阶跃星辰、硅基流动、OpenAI、本地 Ollama；选中即自动填入 Endpoint 与推荐模型，文本 / 视觉模型各有可编辑下拉（每厂 3–5 款主力模型，也可手填），卡片与 Key 输入框旁提供官方控制台直达链接
- 高级转换选项面板（本地 / 视觉 OCR / 插件 / LLM 图片描述 / Azure 文档智能 / Azure Content Understanding），由服务端能力探测驱动，凭据不下发浏览器
- 即转即走：文件全程在内存中处理，不写磁盘、不写数据库、无历史留存
- 浅色 / 深色主题，参考 MarkItDown 官网视觉语言

## 快速启动（Docker）

在仓库根目录执行：

```bash
docker compose -f packages/markitdown-web/compose.yaml up --build -d
```

访问 `http://127.0.0.1:8080`。容器仅绑定本机环回地址，由内网反向代理对外暴露。

单独构建镜像：

```bash
docker build -f packages/markitdown-web/Dockerfile -t markitdown-web:local .
```

## 配置

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `MDW_URL_ALLOWLIST` | 空（禁用 URL 转换） | 允许抓取的出口域名，逗号分隔；需同时能解析到公网 IP |
| `MDW_MAX_FILE_BYTES` | `20971520`（20 MB） | 单文件大小上限 |
| `MDW_MAX_BATCH_FILES` | `10` | 单次批量文件数上限 |
| `MDW_MAX_BATCH_TOTAL_BYTES` | `52428800`（50 MB） | 批量总大小上限 |
| `MDW_MAX_CONCURRENT` | `2` | 并发转换数 |
| `MDW_CONVERSION_TIMEOUT` | `60` | 单请求转换超时（秒） |
| `MDW_MAX_MARKDOWN_BYTES` | `2097152`（2 MB） | 反向导出的 Markdown 输入上限 |
| `MDW_STATIC_DIR` | 源码树 `web/dist` | 前端静态产物目录，镜像内为 `/app/static` |
| `MDW_ENABLE_PLUGINS` | `false` | 是否启用第三方插件 |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `MARKITDOWN_LLM_MODEL` | 空 | 视觉 OCR、图片描述与 AI 解析的默认后端；未配置时可在页面选服务商预设并填临时 API Key 使用 |
| `MDW_LLM_HOST_ALLOWLIST` | 空 | 预设之外的自定义大模型 endpoint 主机白名单（逗号分隔）；12 家预设主机与服务端默认 endpoint 主机自动放行，可加入专属域名（如百炼业务空间域名）或额外的自建模型主机 |
| `MDW_LLM_TIMEOUT` | `45` | 单次大模型调用超时（秒） |
| `MDW_LLM_MAX_PROMPT_CHARS` | `4000` | 自定义 Prompt 字符上限 |
| `MDW_LLM_MAX_OUTPUT_CHARS` | `100000` | AI 解析输出字符上限 |
| `MDW_LLM_OVERRIDE_CACHE` | `16` | 请求级 LLM 客户端内存缓存上限 |
| `MARKITDOWN_DOCINTEL_ENDPOINT` / `AZURE_API_KEY` | 空 | Azure 文档智能档位 |
| `MARKITDOWN_CU_ENDPOINT` | 空 | Azure Content Understanding 档位 |

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/health` | 健康检查与限额 |
| `GET` | `/api/capabilities` | 转换档位、正向格式、反向导出格式、限额、`llm_presets`（12 家预设含模型候选与控制台链接）与非敏感默认配置 |
| `POST` | `/api/convert/file` | 单文件转 Markdown（multipart） |
| `POST` | `/api/convert/batch` | 批量转 Markdown（multipart） |
| `POST` | `/api/convert/url` | URL 转 Markdown（JSON，受白名单约束） |
| `POST` | `/api/export` | Markdown 转指定格式（JSON：`markdown`、`format`、`filename`） |
| `POST` | `/api/analyze` | 按自定义 Prompt 对 Markdown 做大模型二次解析（JSON：`markdown`、`prompt`、`llm`） |

## 安全边界

内网免登录模式下，安全依赖网络信任与入口防护：

- 扩展名白名单 + 文件头特征校验，拦截可执行文件与伪造扩展名
- 复用并收紧核心库 `ArchiveLimits` 与 `PdfLimits`，防止 ZIP 炸弹与 PDF 资源耗尽
- URL 转换默认关闭；开启时校验域名白名单、端口、DNS 解析后的公网 IP 与重定向目标，禁用代理环境以防绕过
- 容器以 `nobody` 运行、只读根文件系统、`/tmp` 使用 `tmpfs`、丢弃全部 capabilities、内存与进程数受限
- Markdown 预览经 `DOMPurify` 清洗；文件名净化后用于展示与下载
- 反向导出在服务端以 `markdown-it-py`（关闭原始 HTML）+ `nh3` 白名单清洗，剔除外链与相对路径图片；PDF 渲染禁用外部资源抓取并内置 Noto CJK 字体，避免 SSRF 与中文字体缺字
- 页面临时大模型配置仅本次请求内存使用，密钥不落盘、不回显、不进日志；endpoint 仅允许 http(s) 且命中主机白名单，阻断云元数据地址、内嵌凭据与重定向跳转；OCR 复用 `markitdown-ocr` 的图像字节/像素限额
- 预设主机自动进入出站信任集（这是主动扩大的信任面）；跳转链接只来自服务端预设清单，统一 `target="_blank" rel="noopener noreferrer"`，不接受浏览器传入任意 URL；页面按预设 ID 在内存中分别暂存各家密钥，切换自动带出、刷新即清空

详见 [PROPOSAL.md](PROPOSAL.md)、[LLM_OCR_PLAN.md](LLM_OCR_PLAN.md) 与 [LLM_PRESETS_PLAN.md](LLM_PRESETS_PLAN.md)。

## 服务商预设

预设定义在 `src/markitdown_web/config.py` 的 `LLM_PRESETS`，是**前后端共用的单一真源**：`/api/capabilities` 下发 `llm_presets`，出站白名单由 `preset_hosts()` 自动派生，模型候选与控制台链接同源下发。新增厂商或换模型只需改这一处。

使用方式：展开「高级转换选项 → 大模型与 OCR 配置」，点选服务商卡片（右上角外链图标可直达官方控制台），页面会自动填好 Endpoint 与推荐模型；填入自己的 API Key 后即可使用 OCR 档位或「AI 解析」。文本 / 视觉模型各自独立下拉，OCR 与图片描述走视觉模型，AI 解析走文本模型，互不串配置。本地 Ollama 无需 API Key。

模型名与控制台地址按 2026-12-30 各厂官方文档核实，会持续迭代；若官方新增模型，可直接在下拉输入框中手填，无需改代码。阿里云百炼的业务空间专属域名含 `{WorkspaceId}`，无法预置进精确白名单，需要时把完整主机名加入 `MDW_LLM_HOST_ALLOWLIST`。

## 开发联调

```bash
# 后端（需先安装 markitdown[all] 与本子包依赖）
cd packages/markitdown-web
pip install -e ".[dev]"
uvicorn markitdown_web.main:app --reload --port 8000

# 前端（Vite 自动代理 /api 到 127.0.0.1:8000）
cd web
npm ci
npm run dev
```

## 测试

```bash
cd packages/markitdown-web
pytest
cd web && npm run build
```

后端测试复用 `packages/markitdown/tests/test_files/` 的现成样本，覆盖文件名净化、格式与限额校验、SSRF 阻断、接口契约、批量混合结果、5 种导出格式、HTML 清洗、超限拦截与 `文件 → Markdown → PDF` 往返，以及大模型 endpoint 白名单、凭据隔离、Prompt/输出上限、`/api/analyze` 契约、12 家预设完整性、白名单派生与视觉 / 文本模型分流。
