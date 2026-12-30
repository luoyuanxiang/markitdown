# MarkItDown Web UI 方案（packages/markitdown-web）

> 状态：方案待确认，尚未编写任何代码。
> 基于仓库现状：`main` @ `3ad018d`，远端 `git@github.com:microsoft/markitdown.git`。

## 1. 项目现状与可行性评估

### 1.1 现状

| 维度 | 结论 |
|---|---|
| 项目性质 | 微软官方 MarkItDown 上游仓库，纯 Python 库 + CLI + MCP 服务 |
| 子包构成 | `markitdown`（核心/CLI）、`markitdown-mcp`、`markitdown-ocr`、`markitdown-sample-plugin` |
| 前端资产 | 无业务前端；3 个 `.html` 仅为转换测试样本 |
| 运行环境 | 仓库已有 `.venv`（Python 3.14）；根 `Dockerfile` 基于 `python:3.13-slim-trixie`，已装 `ffmpeg` 与 `exiftool`，以 `nobody` 运行 |
| 核心 API | `MarkItDown(enable_plugins, archive_limits, pdf_limits, ...)` 提供 `convert_local()` / `convert_stream()` / `convert_response()` / `convert_uri()` |
| 内置资源限额 | `ArchiveLimits`（`_archive.py:15-32`）、`PdfLimits`（`_pdf_limits.py:20-32`），可实例化时收紧 |
| 测试素材 | `packages/markitdown/tests/test_files/` 下有 21 个 PDF、11 个 PPTX、10 个 DOCX 等现成样本，可直接用于端到端验证 |

### 1.2 约束与评估结论

`README.md:400-408` 明确将 Web 服务与浏览器 UI 列为 **out of scope**，要求此类能力作为独立项目依赖 `markitdown`。本方案采取「**仓库内新增独立子包、零改动核心库**」的折中：

- **可行**：FastAPI 直接 `import markitdown`，无跨进程调用，转换保真度与 CLI 一致；Vue 3 构建产物由 FastAPI 作为静态资源托管，单容器交付。
- **代价**：`packages/markitdown-web/` 属于本地增量，与上游不同步；需通过分支策略和忽略规则保持 `git pull upstream main` 干净。
- **核心风险**：`README.md:459-469` 指出 MarkItDown 以进程权限做 I/O。页面暴露后，上传文件名、ZIP 嵌套条目与用户提交 URL 都成为攻击面；服务端必须自行完成输入净化、资源封顶与出口控制。

### 1.3 已锁定的需求边界

| 项 | 决定 |
|---|---|
| 目标形态 | 多人在线转换服务 |
| 代码归属 | 当前仓库内新增独立子包 `packages/markitdown-web/` |
| 技术栈 | FastAPI + Vue 3（Vite 构建，产物由后端托管） |
| 功能范围 | 单文件转换闭环、批量文件 + ZIP 打包下载、URL 输入转换、高级转换选项面板 |
| 访问控制 | 内网免登录，依赖网络信任 + 大小/并发/速率限制 + 输入白名单 |
| 结果留存 | 不留存，即转即走；无数据库、无服务端历史 |
| 部署形态 | 仅 Docker 容器部署 |

## 2. 总体架构

```
浏览器（内网）
  │  Vue 3 SPA：上传 / 批量 / URL / 选项面板 / Markdown 预览 / 复制 / 下载
  ▼
FastAPI（单容器，nobody 运行）
  ├─ /api/*       校验层：格式白名单、大小限制、SSRF 防护、能力白名单
  ├─ convert 层   asyncio.Semaphore 限流 → 线程池调用 MarkItDown（同步阻塞）
  ├─ 临时层       tmpfs 临时目录，finally 强制清理，响应后不保留
  └─ 静态托管     挂载 Vue dist
       │
       ▼
  markitdown[all]（同仓库 packages/markitdown，可含已启用插件）
       │
       ▼
  转换结果（内存中的 Markdown 字符串 → JSON / 流式下载）
```

**无状态设计**：每个请求独立创建临时工作区与转换结果，请求结束即销毁。不引入数据库、Redis 或持久化卷，不触碰任何已有数据文件。

## 3. 目录结构

```
packages/markitdown-web/
├── PROPOSAL.md                  # 本方案
├── Dockerfile                   # 多阶段构建（构建上下文 = 仓库根）
├── compose.yaml                 # 内网部署编排
├── .dockerignore
├── pyproject.toml               # fastapi / uvicorn / python-multipart / pytest
├── src/markitdown_web/
│   ├── __init__.py
│   ├── main.py                  # FastAPI 入口、生命周期、静态托管
│   ├── config.py                # 环境变量与限额常量（唯一配置入口）
│   ├── schemas.py               # Pydantic 请求/响应模型
│   ├── capabilities.py          # 探测服务端可用能力，供前端渲染选项面板
│   ├── converters/
│   │   ├── __init__.py
│   │   ├── engine.py            # MarkItDown 实例池 + 线程池执行 + 超时
│   │   ├── guard.py             # 文件名净化、扩展名/MIME 白名单、限额校验
│   │   └── url_fetch.py         # 受控 HTTP 抓取（SSRF 防护）
│   └── routers/
│       ├── __init__.py
│       ├── convert.py           # /api/convert/file, /api/convert/url, /api/convert/batch
│       └── system.py            # /api/health, /api/capabilities
├── web/                         # Vue 3 + Vite + TypeScript
│   ├── index.html
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       ├── App.vue
│       ├── api/client.ts
│       ├── components/
│       │   ├── FileDropzone.vue       # 拖拽/选择，显示大小与格式校验
│       │   ├── BatchList.vue          # 批量队列与逐项状态
│       │   ├── UrlInput.vue           # URL 输入与白名单提示
│       │   ├── OptionsPanel.vue       # 高级选项（仅展示服务端开放的能力）
│       │   ├── MarkdownPreview.vue    # 分栏预览 + 复制 + 下载
│       │   └── StatusBanner.vue
│       └── utils/markdown.ts          # markdown-it + DOMPurify
└── tests/
    ├── test_guard.py            # 恶意文件名、伪造扩展名、超限
    ├── test_url_fetch.py        # SSRF 阻断（内网/环回/元数据/重定向）
    ├── test_convert.py          # 用现有 test_files 样本验证转换与清理
    └── test_api.py              # 接口契约、批量与打包下载
```

## 4. 后端 API 契约

### 4.1 端点清单

| 方法 | 路径 | 用途 | 要点 |
|---|---|---|---|
| GET | `/api/health` | 健康检查 | 返回服务状态与当前限额，供容器 healthcheck |
| GET | `/api/capabilities` | 能力探测 | 返回服务端已启用的转换档位，前端据此渲染选项面板 |
| POST | `/api/convert/file` | 单文件转换 | `multipart/form-data`，返回 Markdown 文本与元信息 |
| POST | `/api/convert/batch` | 批量转换 | 多文件，逐项返回结果；单项失败不影响其他项 |
| POST | `/api/convert/url` | URL 转换 | 仅 `http/https`，经出口校验后交 `convert_response()` |
| POST | `/api/download/bundle` | 批量打包下载 | 接收本次会话的结果 ID（仅内存映射，TTL 5 分钟），返回 ZIP |

> 「不留存」与「批量打包」的衔接：结果仅在响应返回后的短时内存窗口内保留，用于当前页面的打包下载；不写磁盘、不写数据库，TTL 到期或进程退出即消失，且容量受总字节上限约束。如希望连这一层内存缓存也不要，可将批量下载改为前端 JSZip 在浏览器侧打包，后端的 `/api/download/bundle` 即可省略（**推荐首版采用前端打包**，后端完全无状态）。

### 4.2 请求与响应示例

```jsonc
// POST /api/convert/file  (multipart: file, options)
// options 为 JSON 字符串，字段受白名单约束
{
  "profile": "local",          // local | plugins | llm_caption | docintel | cu
  "pdf_strict": true           // 是否启用收紧后的 PDF 限额
}

// 200 OK
{
  "filename": "report.pdf",
  "extension": ".pdf",
  "size_bytes": 248192,
  "markdown": "# 标题\n\n...",
  "profile": "local",
  "elapsed_ms": 412
}
```

```jsonc
// POST /api/convert/batch 响应
{
  "results": [
    { "filename": "a.pdf", "status": "ok", "markdown": "...", "elapsed_ms": 412 },
    { "filename": "bad.exe", "status": "error", "error_code": "UNSUPPORTED_TYPE", "message": "不支持的文件类型" }
  ]
}

// 错误统一格式
{ "error_code": "FILE_TOO_LARGE | UNSUPPORTED_TYPE | SSRF_BLOCKED | RESOURCE_LIMIT | CONVERSION_FAILED",
  "message": "面向用户的可读说明" }
```

### 4.3 与核心库的集成方式

| 场景 | 调用接口 | 原因 |
|---|---|---|
| 上传文件 | `convert_stream(stream, stream_info=StreamInfo(filename=..., extension=...))` | 避免把用户输入当路径；不触发本地文件读取（`README.md:465`） |
| 校验通过的 URL | 自行用 `requests` 受控抓取 → `convert_response(response)` | 绕开 `convert()` 对 `file://`、`data://` 的宽松放行 |
| 高级档位 | 预建 `MarkItDown(enable_plugins=..., llm_client=..., llm_model=..., docintel_endpoint=..., cu_endpoint=..., archive_limits=..., pdf_limits=...)` 实例池 | 避免每次请求重建客户端；凭据仅由服务端环境变量注入 |

限额直接复用核心库类型，并比默认值更严格：

```python
from markitdown import MarkItDown
from markitdown._archive import ArchiveLimits
from markitdown._pdf_limits import PdfLimits

LIMITS = ArchiveLimits(
    max_member_bytes=8 * 1024 * 1024,
    max_total_bytes=32 * 1024 * 1024,
    max_entries=200,
    max_depth=4,
    max_compression_ratio=50.0,
)
PDF_LIMITS = PdfLimits(
    max_input_bytes=20 * 1024 * 1024,
    max_chars_per_page=50_000,
    max_total_chars=500_000,
    max_output_chars=2_000_000,
)
```

## 5. 安全与资源边界

这是全方案最关键的部分：内网免登录意味着**没有身份层兜底**，所有防护必须在入口处完成。

| 风险 | 防护措施 |
|---|---|
| 路径穿越 / 恶意文件名 | 一律不使用原始文件名落盘；临时文件由 `tempfile` 生成随机名，展示名仅做 `os.path.basename` + 去控制字符 + 长度 ≤ 128 截断 |
| 伪造扩展名 / 类型混淆 | 扩展名白名单 + `magika` 内容识别（核心库依赖已带）双重校验；不匹配则拒绝 |
| ZIP 炸弹 / 嵌套解压 | 限制单文件 ≤ 20 MB、ZIP 解压总量 ≤ 32 MB、条目数 ≤ 200、深度 ≤ 4、压缩比 ≤ 50；同时传入收紧的 `ArchiveLimits` |
| PDF 资源耗尽 | 传入收紧的 `PdfLimits`；注意 `_pdf_limits.py:3-4` 声明它不约束第三方解析器内存，因此仍需容器 `mem_limit` 与单请求超时兜底 |
| 批量耗尽 | 单次 ≤ 10 个文件、总大小 ≤ 50 MB、并发转换 `Semaphore(2)`、单请求超时 60s、全局内存上限 |
| SSRF（URL 转换） | 仅允许 `http/https`；解析后校验目标 IP 非私有段/环回/链路本地/云元数据 `169.254.169.254`；禁止跟随到非法目标的重定向；启用出口域名白名单 `MARKITDOWN_URL_ALLOWLIST`；容器网络侧默认禁止访问内网段 |
| DNS Rebinding | 校验后的 IP 直连并设置 `Host` 头，或依赖出口代理固定的 DNS 解析结果，避免校验与连接之间 DNS 变化 |
| 凭据滥用 | API Key / Azure 凭据仅存于服务端环境变量，绝不下发前端；`/api/capabilities` 只返回「是否可用」布尔值；开启 LLM/DocIntel/CU 的档位需服务端显式配置 |
| Markdown 预览 XSS | 前端 `markdown-it` 渲染后经 `DOMPurify` 清洗，禁用内联脚本与 `javascript:` 链接 |
| 文件下载注入 | 下载文件名净化 + `Content-Disposition: attachment` + `X-Content-Type-Options: nosniff` |
| 容器提权 | 非 root（`nobody`）、只读根文件系统、`tmpfs /tmp`、`cap_drop: ALL`、`no-new-privileges`、`pids_limit`、内存限制 |

## 6. 前端页面设计

### 6.1 布局

单页三区布局（桌面优先，窄屏自动纵向堆叠）：

```
┌──────────────────────────────────────────────────────────────┐
│  MarkItDown · 文档转 Markdown             [能力档位徽标]      │
├───────────────────────────┬──────────────────────────────────┤
│ 左侧：输入区               │ 右侧：结果区                      │
│  ┌─ 模式切换 ───────────┐  │  ┌─ 文件列表 / 状态 ───────────┐ │
│  │ 单文件 | 批量 | URL  │  │  │ 文件名 · 耗时 · 状态/错误    │ │
│  └──────────────────────┘  │  └──────────────────────────────┘ │
│  [ 拖拽上传区 ]            │  [ Markdown | 源码 ] 切换          │
│  支持格式与大小提示         │  ┌──────────────────────────────┐ │
│  [ 高级选项 ▾ ]            │  │  渲染预览 / 原始 Markdown     │ │
│   档位：本地 / 插件 /      │  │  （DOMPurify 清洗）           │ │
│   LLM / DocIntel / CU      │  └──────────────────────────────┘ │
│  [ 开始转换 ]              │  [ 复制 ] [ 下载 .md ] [ 打包 ZIP ]│
└───────────────────────────┴──────────────────────────────────┘
```

### 6.2 组件与状态机

| 组件 | 职责 |
|---|---|
| `FileDropzone.vue` | 拖拽/点选，前端预判扩展名与大小，超限时阻止提交并提示 |
| `BatchList.vue` | 批量队列，展示每个文件的 `pending / converting / ok / error` |
| `UrlInput.vue` | URL 输入，展示允许域名提示与 SSRF 拒绝原因 |
| `OptionsPanel.vue` | 由 `/api/capabilities` 驱动，服务端未配置的档位置灰并说明原因 |
| `MarkdownPreview.vue` | 渲染/源码双视图，一键复制（含成功反馈）、单个下载、批量前端打包 |

**转换状态机**：`idle → validating → uploading → converting → done | error`；出错时给出 `error_code` 对应的人类可读提示，且不影响批量中的其他文件。

## 7. Docker 交付方案

不改动根 `Dockerfile`，新增 `packages/markitdown-web/Dockerfile`，构建上下文为仓库根目录。

**多阶段构建**：
1. `frontend-builder`：`node:22-alpine`，安装 `web/` 依赖并执行 `npm run build`，产出 `web/dist`。
2. `runtime`：复用根 `Dockerfile` 的基础与系统依赖（`python:3.13-slim-trixie` + `ffmpeg` + `libimage-exiftool-perl`），安装 `packages/markitdown[all]`（或按实际启用档位裁剪 extra）与 web 包依赖，复制 `web/dist` 至 `/app/static`，以 `nobody` 启动 `uvicorn markitdown_web.main:app`。

**compose.yaml 关键约束**：

```yaml
services:
  markitdown-web:
    build:
      context: .
      dockerfile: packages/markitdown-web/Dockerfile
    ports:
      - "127.0.0.1:8080:8080"     # 只绑定本机环回，由内网反代对外暴露
    environment:
      MARKITDOWN_URL_ALLOWLIST: ""   # 出口域名白名单，留空表示禁用 URL 转换
      # OPENAI_API_KEY / MARKITDOWN_DOCINTEL_ENDPOINT 等按启用档位配置
    read_only: true
    tmpfs:
      - /tmp:rw,noexec,nosuid,size=256m
    cap_drop: [ALL]
    security_opt:
      - no-new-privileges:true
    pids_limit: 64
    mem_limit: 2g
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health')"]
      interval: 30s
      timeout: 5s
      retries: 3
```

> 镜像体积提示：`[all]` 包含 pandas、pdfplumber、Azure SDK 等，镜像会偏大。若首版只用本地常见格式，可改为 `[pdf,docx,pptx,xlsx]`，待启用对应云服务时再扩展。

## 8. 与上游仓库的隔离策略

| 措施 | 说明 |
|---|---|
| 目录隔离 | 所有新文件限制在 `packages/markitdown-web/`，不修改核心包、根 `Dockerfile`、根 `README.md` 与 CI 配置 |
| 分支策略 | 在独立分支（如 `feat/markitdown-web`）开发，上游更新只合并进 `main`，再单向合入该分支 |
| 同步检查 | 定期 `git fetch upstream && git diff --stat upstream/main`，确认上游无同名路径冲突 |
| 说明文档 | 子包 `PROPOSAL.md` 与后续 `README.md` 注明「本地增量，非上游接受范围」，避免误提 PR |

## 9. 实施计划（按阶段验收）

| 阶段 | 交付内容 | 验收标准 |
|---|---|---|
| P0 骨架 | FastAPI 入口、`/api/health`、Vue 脚手架、Docker 多阶段构建 | `docker compose up --build` 后页面可打开，健康检查通过 |
| P1 单文件闭环 | `convert_stream`、格式/大小校验、`ArchiveLimits`/`PdfLimits`、预览/复制/下载、临时文件清理 | 用 `tests/test_files/` 中 PDF/DOCX/PPTX/XLSX/HTML 样本转换成功；超限与非法文件返回明确错误；`/tmp` 无残留 |
| P2 批量与打包 | `/api/convert/batch`、逐项状态、前端 JSZip 打包下载 | 10 文件混合（含 1 个非法文件）可完成，单项失败不影响整体 |
| P3 URL 转换 | 出口校验、DNS/IP 防护、重定向限制、域名白名单、`convert_response` | 针对 `127.0.0.1`、`10.x`、`169.254.169.254`、`file://`、跳转到内网的 URL 全部阻断 |
| P4 高级选项 | `/api/capabilities`、档位实例池、服务端凭据注入、前端选项面板 | 未配置密钥时对应档位置灰；配置后可切换并正常转换；前端抓包不出现任何密钥 |
| P5 加固与文档 | 单元测试、接口测试、并发压测、子包 README | `pytest` 全绿；并发 2 下无超时雪崩，内存稳定 |

## 10. 关键取舍与待决项

1. **批量打包位置**：方案默认前端 JSZip 打包，保持后端完全无状态；若希望后端提供 `/api/download/bundle`，需引入短时内存缓存（TTL 5 分钟）。
2. **依赖裁剪**：`[all]` 全量安装 vs 按格式裁剪 extra，影响镜像大小与可用格式。
3. **URL 转换开关**：内网环境下建议默认关闭（`MARKITDOWN_URL_ALLOWLIST` 留空），需要时显式配置域名白名单再开启。
4. **上游同步**：如果长期维护，后续仍可评估把整个子包拆成独立仓库以彻底对齐 `README.md:400-408` 的建议。

## 11. 追加确认：双向转换与 UI 校准

方案已确认并实施后，按参考站 `https://markitdown.tech/zh/pdf-to-markdown` 追加两项调整：

| 调整 | 实现 |
|---|---|
| 转换按钮图标 | 原箭头 SVG 只有 `viewBox` 而无宽高约束，被撑满整个按钮；在全局 `.btn svg` 增加 `15px × 15px` 与 `flex: none` 统一约束 |
| Markdown 反向导出 | 核心库只做「任意文件 → Markdown」，反向能力属本子包增量：`markdown-it-py` + `nh3` 解析清洗 → `python-docx` / `python-pptx` / `openpyxl` / `weasyprint` 分别产出 DOCX / PPTX / XLSX / PDF，HTML 走独立单文件模板；新增 `POST /api/export` 与 2 MB 输入上限 |

新增安全约束：反向导出关闭 markdown-it 原始 HTML 支持，经 nh3 白名单二次清洗，剔除外链与相对路径图片；WeasyPrint 禁用外部资源抓取并内置 Noto CJK 字体，避免 PDF 渲染触发 SSRF 或中文缺字。

## 12. 追加确认：OCR 与可配置大模型解析

方案已确认并实施，详见 [LLM_OCR_PLAN.md](LLM_OCR_PLAN.md)。要点：镜像安装 `packages/markitdown-ocr[llm]` 插件，与服务端默认或页面临时覆盖的 OpenAI 兼容视觉后端共用配置；新增 `ocr` 档位与 `POST /api/analyze`，支持自定义 Prompt 对 Markdown 二次解析并双视图对照；临时凭据仅请求内存使用，endpoint 受主机白名单与元数据地址阻断约束。

---

本文件为设计方案与追加变更记录；实现代码见同目录 `src/`、`web/`、`tests/` 与 `README.md`。
