# MarkItDown Web 功能验证与解析报告

- 验证时间：2026-12-30 16:5x（UTC+8）
- 验证对象：`packages/markitdown-web/`，服务 `http://127.0.0.1:8080`（容器 `markitdown-web`，镜像 `markitdown-web:local`，healthy）
- 真实模型凭据：DeepSeek，已脱敏为 `sk-8a44…598a`（仅在本次请求体中临时传入，未落盘、未回显、未写入任何文件）
- 本轮未修改任何代码文件，未执行 commit / push

## 一、结论摘要

**61 项单测全部通过；使用真实 DeepSeek API Key 完成文本解析、扫描件 OCR、图片描述三类模型调用，均返回 200 且内容有效；转换、批量、反向导出、预设、安全拦截与前端构建全链路可用。**

唯一需要知晓的运行前提：服务端未配置默认 `OPENAI_API_KEY`（`/api/health` 显示 `ocr_enabled=false`、`llm_default_configured=false`），因此大模型功能依赖「页面选预设 + 填临时 API Key」或 `compose.yaml` 配置服务端默认凭据。本次已证明**临时密钥路径完整可用**，与设计方案一致，不是缺陷。

## 二、61 项单测复跑

容器镜像只含运行时依赖（`pytest` 未安装），故用同源镜像起临时容器、只读挂载 `tests/` 后安装测试依赖再执行，不影响运行中的服务：

```
docker run --rm --entrypoint sh \
  -v "<repo>/packages/markitdown-web/tests:/app/packages/markitdown-web/tests:ro" \
  markitdown-web:local -c "pip install --quiet pytest pytest-asyncio; cd /app/packages/markitdown-web && python -m pytest -q"
```

结果：

```
.............................................................  [100%]
61 passed, 1 warning in 2.02s
```

`1 warning` 来自临时容器环境，非测试失败：pytest-asyncio 的 `asyncio_default_fixture_loop_scope` 未显式设置，以及只读挂载目录下无法写 `.pytest_cache` 的提示。测试覆盖文件名净化、格式与限额校验、SSRF 阻断、接口契约、批量混合结果、5 种导出格式、HTML 清洗、`文件 → Markdown → PDF` 往返，以及大模型白名单、凭据隔离、Prompt/输出上限、`/api/analyze` 契约、12 家预设完整性、白名单派生与视觉/文本模型分流。

## 三、真实 API 连通性与模型核对

`GET https://api.deepseek.com/models` → HTTP 200（宿主机与容器内均可解析、可访问外网）：

| 模型 ID | 官方名称 | 上下文 | 输入模态 | 输出模态 |
| --- | --- | --- | --- | --- |
| `deepseek-flash` | DeepSeek-V4.1-Flash | 1048576 | `text`, `image` | `text` |
| `deepseek-v4-pro` | DeepSeek-V4-Pro | 1048576 | `text` | `text` |

**关键吻合点**：预设表中 `deepseek` 的 `text_models=("deepseek-v4-pro","deepseek-flash")`、`vision_models=("deepseek-flash",)` 与账号真实模型清单完全一致；且 `deepseek-flash` 官方明确支持 `image` 输入，因此「文本模型走 AI 解析、视觉模型走 OCR」的分流设计在真实厂商侧成立，不是纸面假设。

## 四、真实调用：AI 文本解析

`POST /api/analyze`，`llm={preset:deepseek, model:deepseek-v4-pro, api_key:<临时>}`，输入为 `/api/convert/file` 本地转换 `test.pdf` 得到的 5194 字符 Markdown（AutoGen 论文引言），Prompt 为「用中文分点总结研究问题 / 提出方法 / 关键实验结论」。

- HTTP 200，`model=deepseek-v4-pro`，`elapsed_ms=7669`，`truncated=false`，输出 206 字符
- 输出正确指出提出的是 AutoGen 框架与「对话编程」范式
- 第三点主动说明「提供的文档仅为引言部分，未包含具体实验或评估结果」——说明 `_ANALYSIS_SYSTEM_PROMPT` 将文档内容当作不可信数据、与指令隔离的设计在真实模型上生效，模型没有被正文带偏，也没有虚构结论

## 五、真实调用：OCR（扫描件）

`POST /api/convert/file`，`profile=ocr`，文件 `MEDRPT-2024-PAT-3847_medical_report_scan.pdf`（282554 字节），`llm={preset:deepseek, vision_model:deepseek-flash, prompt:"请提取图片中的所有文字，保持原有排版与顺序，只返回识别出的文字内容。"}`

- HTTP 200，`status=ok`，`elapsed_ms=37998`，Markdown 6327 字符
- 输出含 `## Page 1`、`*[Image OCR]` 标记，以及医院抬头、患者信息、生命体征表格（血压/心率/体温等）、主诉与病史等完整文字
- 自定义中文 `prompt` 经 `LLMConnection.prompt → llm_prompt → LLMVisionOCRService.default_prompt` 链路生效，`vision_model` 正确路由到 `deepseek-flash`
- 该调用是在服务端无默认密钥的前提下，由请求级覆盖按需构造 `MarkItDown` 实例完成的，验证了此前修复的 `PROFILE_UNAVAILABLE` 缺陷确实闭环

## 六、真实调用：LLM 图片描述

`POST /api/convert/file`，`profile=llm_caption`，文件 `test_llm.jpg`，`vision_model=deepseek-flash`

- HTTP 200，`elapsed_ms=4445`，Markdown 584 字符
- 输出 `ImageSize: 1692x948` 与英文描述，正确识别红色圆形、蓝色方形、遮挡关系及图中字符串 `5bda1dd6`
- 图片内文本被当作**待描述内容**处理，未触发任何越权行为

## 七、其余功能面验证

| 功能 | 结果 |
| --- | --- |
| 本地转换 | `test.pdf` → 5194 字符 Markdown，202 ms |
| 批量转换 | 3 文件（`.pdf`/`.json`/`.html`）全部 `status=ok`，205/42/240 ms |
| 反向导出 | 5 种全部 HTTP 200 且文件头正确：PDF `%PDF-1.7`（273599 B）、DOCX/PPTX/XLSX 均为 `PK\x03\x04`、HTML `<!doctype`（9099 B） |
| 导出内容源 | 使用第五节 OCR 结果作为 Markdown 输入，形成「扫描 PDF → OCR → Markdown → PDF/DOCX/PPTX/XLSX/HTML」完整闭环 |
| 健康接口 | `/api/health` 200，`status=ok`，`version=0.1.0`，限额正常下发 |
| 前端页面 | `/` 200，SPA 入口 557 B |
| 插件注册 | `markitdown --list-plugins` 显示 `ocr (markitdown_ocr)` |
| 能力接口 | 12 家预设、18 个放行主机、5 种导出格式；每家含文本/视觉模型候选与控制台链接 |
| 前端构建 | `vue-tsc --noEmit && vite build` 通过，365.18 KB JS / 34.10 KB CSS（与此前一致） |

## 八、安全拦截验证（均返回预期错误码）

| 用例 | 结果 |
| --- | --- |
| 未知预设 `evil-preset` | 400 `LLM_PRESET_UNKNOWN` |
| 未授权主机 `evil.example.com` | 400 `LLM_ENDPOINT_DENIED` |
| 云元数据地址 `169.254.169.254` | 400 `LLM_ENDPOINT_DENIED`（已阻断访问云元数据服务地址） |
| 无临时密钥且服务端无默认密钥 | 400 `LLM_NOT_CONFIGURED` |
| URL 转换（allowlist 为空） | 403 `URL_NOT_ALLOWED` |
| 不支持扩展名 `.bin` | 415 `UNSUPPORTED_TYPE` |

即：预设即白名单、DNS/元数据阻断、密钥隔离、扩展名与文件头校验、出口域名管控在真实请求下均按设计生效；API Key 未出现在任何响应、日志片段或本报告明文里。

## 九、边界与未覆盖项（如实说明）

1. **仅 DeepSeek 做了真实模型调用**。其余 11 家预设（阿里百炼、智谱、Kimi、火山方舟、百度千帆、腾讯混元、MiniMax、阶跃星辰、硅基流动、OpenAI、Ollama）本轮只验证了配置下发、模型候选、控制台链接与白名单派生，未做真实调用——缺少对应账号密钥。其运行时行为由此前容器内的本地 mock OpenAI 兼容服务覆盖。
2. **URL 转换按设计禁用**（`MDW_URL_ALLOWLIST` 为空），本轮只验证拒绝路径，未验证放行后的抓取。
3. **服务端默认大模型档位未启用**，属配置选择而非功能缺失；如需开机即用，在 `compose.yaml` 取消注释 `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `MARKITDOWN_LLM_MODEL` 即可。
4. 本轮为验证任务，**未改动代码、未重建镜像、未 commit / push**；临时容器在测试结束后自动销毁，测试产物落在系统临时目录。

## 十、使用路径（最小步骤）

打开 `http://127.0.0.1:8080` → 高级选项选择「DeepSeek」预设卡片 → 在 Key 输入框填临时 API Key（刷新即清空，不落盘）→ 文本模型的 AI 解析选 `deepseek-v4-pro`，OCR / 图片描述选 `deepseek-flash`（可编辑下拉支持手填自定义）→ 上传文件并选对应档位即可。卡片右上角外链与「获取 API Key →」直达 `https://platform.deepseek.com/api_keys`。
