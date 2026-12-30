# 大模型服务商预设实施方案

> 状态：已确认并实施（2026-12-30）

## 一、已确认的需求边界

| 决策项 | 结论 |
|---|---|
| 预设与白名单关系 | **预设即白名单**：选中预设自动填充 Endpoint 与模型，服务端自动放行该预设主机；用户只需填 API Key；自定义地址仍走 `MDW_LLM_HOST_ALLOWLIST` |
| 模型颗粒度 | **文本模型 + 视觉模型分开**：OCR 档位与图片描述走视觉模型，`/api/analyze` 走文本/推理模型，各自可微调 |
| 厂商范围 | **主流 12 家**：覆盖国内大厂、聚合平台、OpenAI 与本地 Ollama |
| 密钥处理 | **按厂商分别记住**：页面内存按预设 ID 暂存各家临时密钥，切换预设自动带出；不落盘、不回显、刷新即清空 |
| 模型清单 | **每厂 3–5 个主力模型**（以官方当前在售为准，不足 3 个的按实际列出，不虚构）；文本与视觉各一个下拉，默认选中推荐款 |
| 厂商跳转链接 | **控制台 / API Key 申请页**，每厂一个；卡片右上角外链图标 + Key 输入框旁「获取 API Key →」按钮 |
| 模型输入方式 | **下拉选择为主，保留手填**：可从该厂候选模型直接选，也可输入清单外的新模型名或本地 Ollama 模型 |

## 二、厂商预设清单（逐家对照官方文档核实）

> 核实日期：2026-12-30。Endpoint、模型 ID 与控制台地址全部取自各厂当前官方文档，不沿用历史记忆。模型会持续迭代，后续更新只需改 `LLM_PRESETS` 一处。

### 2.1 总览

| ID | 厂商 | Endpoint（OpenAI 兼容） | 默认文本 | 默认视觉 | 控制台 / 获取 Key | 放行主机 |
|---|---|---|---|---|---|---|
| `deepseek` | DeepSeek | `https://api.deepseek.com` | `deepseek-v4-pro` | `deepseek-flash` | https://platform.deepseek.com/api_keys | `api.deepseek.com` |
| `bailian` | 阿里云百炼 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen4-max` | `qwen3.7-plus` | https://bailian.console.aliyun.com/?tab=model/ | `dashscope.aliyuncs.com` |
| `zhipu` | 智谱 AI | `https://open.bigmodel.cn/api/paas/v4/` | `glm-5.4` | `glm-5.3-flash` | https://bigmodel.cn/usercenter/proj-mgmt/apikeys | `open.bigmodel.cn`、`bigmodel.cn` |
| `kimi` | 月之暗面 Kimi | `https://api.moonshot.cn/v1` | `kimi-k3.1-pro` | `kimi-k3.2-flash` | https://platform.kimi.com/console/api-keys | `api.moonshot.cn` |
| `volcengine` | 火山方舟（豆包） | `https://ark.cn-beijing.volces.com/api/v3` | `doubao-seed-2-2-turbo-261215` | `doubao-seed-2-1-pro-260915` | https://ark.volcengine.com/region:cn-beijing/apikey | `ark.cn-beijing.volces.com`、`ark.volcengine.com` |
| `qianfan` | 百度千帆 | `https://qianfan.baidubce.com/v2` | `ernie-5.1` | `ernie-4.5-turbo-vl` | https://qianfan.cloud.baidu.com/ | `qianfan.baidubce.com`、`qianfan.baidu.com`、`api.baiduqianfan.ai` |
| `hunyuan` | 腾讯混元 | `https://tokenhub.tencentmaas.com/v1` | `hy4-flash` | `hy4` | https://console.cloud.tencent.com/tokenhub/apikey | `tokenhub.tencentmaas.com`、`api.hunyuan.cloud.tencent.com` |
| `minimax` | MiniMax | `https://api.minimax.cn/v1` | `MiniMax-M4` | `MiniMax-M3.1-Flash` | https://platform.minimax.cn/user-center/basic-information/interface-key | `api.minimax.cn` |
| `stepfun` | 阶跃星辰 | `https://api.stepfun.com/v1` | `step-5` | `step-3.7-flash` | https://platform.stepfun.com/interface-key | `api.stepfun.com` |
| `siliconflow` | 硅基流动 | `https://api.siliconflow.cn/v1` | `deepseek-ai/DeepSeek-V4-Flash` | `Qwen/Qwen3-VL-32B-Instruct` | https://cloud.siliconflow.cn/models | `api.siliconflow.cn` |
| `openai` | OpenAI | `https://api.openai.com/v1` | `gpt-6.2-sol` | `gpt-6.1-terra` | https://platform.openai.com/api-keys | `api.openai.com` |
| `ollama` | 本地 Ollama | `http://127.0.0.1:11434/v1` | `qwen3:8b`（示例） | `qwen3-vl:8b`（示例） | https://ollama.com/library（模型库，无需 Key） | `127.0.0.1`、`localhost` |

### 2.2 可选模型清单（下拉候选）

> 官方文档明确支持图片输入（原生多模态或专用 VL/OCR）的模型才列入视觉候选；同一模型同时支持文本时，会在两个下拉中同时出现，便于按用途选同一款或分别选。

| ID | 文本 / 推理模型候选 | 视觉模型候选（OCR 用） |
|---|---|---|
| `deepseek` | `deepseek-v4-pro`、`deepseek-flash` | `deepseek-flash` |
| `bailian` | `qwen4-max`、`qwen4-35b-a3b`、`qwen3.8-flash`、`qwen3.7-plus`、`qwen3.8-max` | `qwen4-max`、`qwen3.8-flash`、`qwen3.7-plus`、`qwen3.8-max`、`qwen3.7-flash` |
| `zhipu` | `glm-5.4`、`glm-5.3`、`glm-5.2`、`glm-5.1`、`glm-4.7-flash` | `glm-5.4`、`glm-5.3-flash`、`glm-5v-turbo`、`glm-4.6v`、`glm-ocr` |
| `kimi` | `kimi-k3.1-pro`、`kimi-k3.1-pro-highspeed`、`kimi-k3.2-flash`、`kimi-k3`、`kimi-k2.6` | `kimi-k3.1-pro`、`kimi-k3.1-pro-highspeed`、`kimi-k3.2-flash`、`kimi-k3` |
| `volcengine` | `doubao-seed-2-2-turbo-261215`、`doubao-seed-2-1-pro-260915`、`doubao-seed-2-1-lite-260915`、`coze-2-2-turbo-261215`、`doubao-seed-evolving` | `doubao-seed-2-2-turbo-261215`、`doubao-seed-2-1-pro-260915`、`doubao-seed-2-1-lite-260915`、`doubao-seed-evolving`、`kimi-k3-2-flash-261221` |
| `qianfan` | `ernie-5.1`、`ernie-5.0`、`ernie-5.0-thinking-preview`、`ernie-4.5`、`ernie-x1.1-preview` | `ernie-4.5-turbo-vl`、`DeepSeek-V4.1-Flash-1017`、`Unlimited-OCR-2` |
| `hunyuan` | `hy4-flash`、`hy4`、`hy3` | `hy4` |
| `minimax` | `MiniMax-M4`、`MiniMax-M4-Highspeed`、`MiniMax-M3.1-Flash`、`MiniMax-M3`、`DeepSeek-Flash` | `MiniMax-M4`、`MiniMax-M4-Highspeed`、`MiniMax-M3.1-Flash`、`MiniMax-M3`、`DeepSeek-Flash` |
| `stepfun` | `step-5`、`step-3.7-flash`、`step-3.5-flash-2603`、`step-3.5-flash`、`step-5-preview` | `step-5`、`step-3.7-flash` |
| `siliconflow` | `deepseek-ai/DeepSeek-V4-Flash`、`deepseek-ai/DeepSeek-V4-Pro`、`zai-org/GLM-5.3-Flash`、`moonshotai/Kimi-K2.7-Code`、`Qwen/Qwen3-VL-32B-Instruct` | `Qwen/Qwen3-VL-32B-Instruct`、`moonshotai/Kimi-K2.7-Code` |
| `openai` | `gpt-6.3-astra`、`gpt-6.2-sol`、`gpt-6.1-terra`、`gpt-6-luna` | `gpt-6.3-astra`、`gpt-6.2-sol`、`gpt-6.1-terra`、`gpt-6-luna` |
| `ollama` | `qwen3:8b`、`qwen3:14b`、`llama3.3:8b`、`gemma3:12b`（均为示例） | `qwen3-vl:8b`、`gemma3:12b`、`llama3.2-vision:11b`（均为示例） |

**官方依据**：

- DeepSeek：`https://api-docs.deepseek.com/api/create-chat-completion`、`https://api-docs.deepseek.com/zh-cn/quick_start/your_first_api_call.md`
- 阿里百炼：`https://help.aliyun.com/zh/model-studio/text-generation-model`、`https://alibabacloud.com/help/zh/model-studio/get-api-key`
- 智谱：`https://docs.bigmodel.cn/cn/guide/start/model-overview`、`https://docs.bigmodel.cn/cn/guide/start/quick-start.md`
- Kimi：`https://platform.kimi.com/docs/get-api-key`、`https://platform.kimi.com/docs/api/models-overview`
- 火山方舟：`https://www.volcengine.com/docs/82379/1330310`、`https://www.volcengine.com/docs/82379/1399008`
- 百度千帆：`https://cloud.baidu.com/doc/qianfan-api/s/vmwbl43ut?tab=guide`、`https://cloud.baidu.com/doc/qianfan/s/wmh8l6tnf?tab=guide`、`https://qianfan.cloud.baidu.com/`
- 腾讯混元：`https://cloud.tencent.com/document/product/1823/132252`
- MiniMax：`https://platform.minimax.cn/docs/api-reference/text-openai-api`、`https://platform.minimax.cn/docs/guides/quickstart-preparation`
- 阶跃星辰：`https://platform.stepfun.com/docs/zh/guides/developer/openai`、`https://platform.stepfun.com/docs/zh/step-plan/integrations/reasoning-api`、`https://platform.stepfun.com/interface-key`
- 硅基流动：`https://docs.siliconflow.cn/cn/api-reference/chat-completions/chat-completions`
- OpenAI：`https://platform.openai.com/docs/models`
- Ollama：`https://ollama.com/library`

**四处需要留意的现实差异**：

1. DeepSeek 与腾讯混元官方当前在售模型少于 3 款，按实际能力列出，不虚构凑数。
2. 阿里云百炼当前推荐业务空间专属域名 `https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1`，其中 `{WorkspaceId}` 因账号而异，无法预置进精确主机白名单。预设默认使用仍受支持的 `dashscope.aliyuncs.com`；若要用专属域名，需在 `MDW_LLM_HOST_ALLOWLIST` 中追加完整主机名（保持精确匹配，不引入通配符放宽边界）。
3. 腾讯混元旧兼容入口 `api.hunyuan.cloud.tencent.com/v1` 已逐步迁移，预设默认走新的 TokenHub 入口；同时放行旧主机，兼容存量密钥。
4. 本地 Ollama 没有控制台或 API Key，卡片跳转指向官方模型库 `https://ollama.com/library`，Key 输入框替换为「本地模型无需 API Key」提示；放行 `127.0.0.1` 意味着服务端可访问自身所在网络命名空间，仅在容器隔离且受控内网部署下启用。

## 三、后端改动

### 1. `config.py` — 预设单一真源

新增 `LLMPreset` 数据类与 `LLM_PRESETS: dict[str, LLMPreset]`，字段包含：

| 字段 | 类型 | 用途 |
|---|---|---|
| `id` | `str` | 预设标识，同时作为页面内存密钥 Map 的键 |
| `label` | `str` | 厂商显示名 |
| `base_url` | `str` | OpenAI 兼容 Endpoint |
| `text_models` | `tuple[str, ...]` | 文本/推理下拉候选（首项为默认） |
| `vision_models` | `tuple[str, ...]` | 视觉下拉候选（首项为默认） |
| `hosts` | `tuple[str, ...]` | 该预设放行的出站主机 |
| `console_url` | `str` | 控制台 / 获取 API Key 直达页（https；Ollama 指向模型库） |
| `needs_key` | `bool` | 是否需要 API Key（Ollama 为 `False`） |

前后端共用这一份定义，避免双端漂移；控制台链接只由后端下发，不接受浏览器传入任意 URL。

### 2. `converters/llm_guard.py` — 白名单派生

- `default_llm_hosts()` 在现有「服务端默认主机 + `MDW_LLM_HOST_ALLOWLIST`」基础上，并入 `LLM_PRESETS` 的所有 `hosts`。
- `validate_llm_endpoint()` 的 http(s)、内嵌凭据阻断、云元数据地址阻断、DNS 解析保留网段校验、禁止重定向**全部保持不变**；预设主机同样必须通过 DNS 与元数据校验。
- `LLMConnection` 增加 `vision_model: str` 字段：`resolve_llm()` 以 `overrides.vision_model or selected_preset.vision_models[0] or settings.llm_model` 解析，文本模型仍为 `overrides.model or selected_preset.text_models[0] or settings.llm_model`。
- 自定义模型名沿用 `schemas.py` 既有的 `max_length=128` 与字符限制，不强制落在候选清单内。

### 3. `schemas.py` / `capabilities.py` — 下发预设

- `LLMOverrides` 新增 `vision_model: str | None = Field(None, max_length=128)`。
- 新增 `LLMPresetInfo`（`id`、`label`、`base_url`、`text_models`、`vision_models`、`hosts`、`console_url`、`needs_key` 均为非敏感信息）。
- `CapabilitiesResponse` 新增 `llm_presets: list[LLMPresetInfo]`，由 `/api/capabilities` 下发；`llm_defaults.host_allowlist` 自动反映扩展后的主机集合。

### 4. `converters/engine.py` — 视觉与文本分流

- `_get()` 中 `profile in ("ocr", "llm_caption")` 时，`kwargs["llm_model"] = conn.vision_model`；`llm_prompt` 逻辑不变。
- `analyze_markdown()` 继续用 `conn.model`（文本模型），返回体中 `model` 字段相应为文本模型名。
- 客户端 LRU 缓存键扩展为 `(base_url, model, vision_model, key_hash)`，避免同密钥跨预设时视觉模型串配置。

## 四、前端改动

### 1. `api/client.ts`

`LLMOverrides` 增加 `vision_model?: string | null`；`Capabilities` 增加 `llm_presets: LLMPresetInfo[]`。

### 2. `OptionsPanel.vue` — 预设卡片、模型下拉与控制台直达

在「大模型与 OCR 配置」展开区顶部新增「服务商预设」区块：

- 12 张紧凑卡片按「国内大厂 / 聚合与海外 / 本地」分组，显示厂商名与默认文本模型缩写，选中态用现有青绿强调色；
- **卡片右上角外链图标**：`href` 取自 `preset.console_url`，`target="_blank" rel="noopener noreferrer"`，点击不触发预设选中（`@click.stop`）；
- 选中预设时自动填充 `base_url`、`model`（文本）、`vision_model`（视觉），并从页面内存 `keyByPreset: Record<string, string>` 恢复该厂商密钥；
- **API Key 输入框旁按钮**：「获取 API Key →」，链接为当前预设的 `console_url`；若 `needs_key === false`（Ollama），改为只读提示「本地模型无需 API Key」并附「浏览模型库 →」；
- 两组模型控件采用 **可编辑下拉（combobox）**：`<input list="...">` + 当前厂商的 `<datalist>` 候选，既能直接下拉选 3–5 个主力模型，也能手填清单外的新模型；文本与视觉各自独立；
- API Key 输入框每次输入按当前 `activePresetId` 写回 `keyByPreset`，切换厂商即切换对应密钥，**绝不显示明文回显到其他厂商**，也不写 localStorage/sessionStorage；
- 「清空覆盖」同时清空 `keyByPreset` 与覆盖字段；页面刷新后内存自然释放；
- 下方保留 Endpoint / API Key / 视觉模型 / OCR 提示词四个自由输入框，手工修改视为「自定义覆盖」，仍受 `MDW_LLM_HOST_ALLOWLIST` 校验。

### 3. `MarkdownPreview.vue` / `AiAnalysisPanel.vue`

结果区与 AI 解析面板展示实际生效的模型名（来自后端响应），无需改动交互流程；若当前使用预设，在 AI 解析按钮旁提示所用文本模型。

## 五、安全边界变化（需明确知悉）

| 项 | 变化 |
|---|---|
| 出站主机信任集 | 由「服务端默认 + `MDW_LLM_HOST_ALLOWLIST`」扩展为「+ 12 家预设主机」；这是本方案主动扩大的信任面 |
| 外链安全 | 跳转地址仅由后端预设清单提供（https，Ollama 为 `https://ollama.com/library`），一律 `target="_blank" rel="noopener noreferrer"`；不接受用户传入任意跳转 URL |
| 仍生效的防护 | 仅 http(s)、禁止 URL 内嵌凭据、阻断云元数据地址与解析到保留网段的域名、客户端禁止跟随重定向、Prompt/输出长度上限、密钥不落盘不回显 |
| 自定义主机 | 预设清单之外的任何地址仍须管理员显式加入 `MDW_LLM_HOST_ALLOWLIST`，否则返回 `LLM_ENDPOINT_DENIED` |
| 密钥隔离 | 页面内存按预设 ID 分开保存；服务端按 `(base_url, model, vision_model, key_hash)` 缓存客户端，原始密钥不入缓存键 |

## 六、测试与验收

1. 新增 `tests/test_llm_presets.py`：
   - 12 个预设字段完整，每个 `text_models` / `vision_models` 非空且首项为默认，`console_url` 均为合法 https；
   - 所有预设主机自动进入 `default_llm_hosts()`，且非预设的任意主机仍被 `validate_llm_endpoint()` 拒绝；
   - 选中预设后 `ocr` 档位使用 `vision_models[0]`、`/api/analyze` 使用 `text_models[0]`；手填自定义模型名可正常透传；
   - 元数据地址与内嵌凭据仍被阻断。
2. 保留并复测现有 48 项后端测试。
3. 前端 `vue-tsc --noEmit && vite build` 通过。
4. 重建 `markitdown-web:local` 镜像，容器启动后核对 `/api/capabilities` 返回 12 个预设（含模型清单与控制台链接）及扩展后的主机列表；用容器内 mock OpenAI 兼容服务验证 OCR 视觉模型与 AI 解析文本模型分流正确。
5. 页面截图确认 12 张预设卡片、外链图标、模型下拉与「获取 API Key →」按钮渲染正常且风格一致。

## 七、实施记录

- 后端：`config.py` 新增 `LLMPreset` 与 `LLM_PRESETS`（12 家，含 `group`、`text_models`、`vision_models`、`hosts`、`console_url`、`needs_key`）；`schemas.py` 新增 `LLMPresetInfo` 与 `LLMOverrides.preset` / `vision_model`；`capabilities.py` 通过 `preset_infos()` 下发；`llm_guard.py` 的 `preset_hosts()` / `select_preset()` 派生白名单并拒绝未知预设，`LLMConnection` 增加 `vision_model`。
- 引擎：`_get()` 让 `ocr` / `llm_caption` 走 `conn.vision_model`，`analyze_markdown()` 仍走 `conn.model`；客户端 LRU 缓存键扩展为四元组。
- 前端：`OptionsPanel.vue` 新增按组排列的 12 张预设卡片、卡片外链图标、Key 旁「获取 API Key →」、文本 / 视觉两组 `<input list>` 可编辑下拉与按预设 ID 的内存密钥 Map；Ollama 隐藏 Key 框改为模型库链接；`AiAnalysisPanel.vue` 提示当前文本模型。
- 验收：`tests/test_llm_presets.py` 与既有测试合计 60 项通过；前端构建、镜像重建、端到端接口与页面截图均已核对。

---

方案已实施完毕，详见仓库内代码与 [README.md](README.md)。
