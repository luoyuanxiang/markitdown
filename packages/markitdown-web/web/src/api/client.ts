/**
 * 前端与后端 HTTP 接口之间的类型契约与请求客户端。
 *
 * 这里集中定义所有数据模型并附带 JSDoc，组件只消费这些类型，
 * 避免各处重复声明造成契约漂移；所有请求失败都会统一转成 {@link ApiError}。
 */

/** 转换档位标识，与后端能力接口的 profiles 一一对应。 */
export type ProfileName = 'local' | 'plugins' | 'ocr' | 'llm_caption' | 'docintel' | 'cu'

/** 反向导出目标格式。 */
export type ExportFormat = 'pdf' | 'docx' | 'pptx' | 'xlsx' | 'html'

/**
 * 单次请求级的大模型覆盖配置。
 *
 * 仅在一次请求中生效，不写入 localStorage、不回显；刷新页面即清空。
 */
export interface LLMOverrides {
  /** 服务商预设 ID，选中后自动带出端点与模型候选。 */
  preset?: string | null
  /** 自定义 OpenAI 兼容端点，须通过服务端主机白名单校验。 */
  base_url?: string | null
  /** 页面填写的临时 API Key。 */
  api_key?: string | null
  /** AI 文本解析使用的模型名。 */
  model?: string | null
  /** OCR 与图片描述使用的视觉模型名。 */
  vision_model?: string | null
  /** 自定义提取或解析提示词。 */
  prompt?: string | null
}

/** 能力接口下发的服务商预设，用于渲染预设卡片、模型下拉与外链。 */
export interface LLMPresetInfo {
  /** 预设唯一标识。 */
  id: string
  /** 卡片上展示的厂商名称。 */
  label: string
  /** 分组名：国内大厂 / 聚合与海外 / 本地。 */
  group: string
  /** OpenAI 兼容端点地址。 */
  base_url: string
  /** 文本模型候选，首项为推荐默认值。 */
  text_models: string[]
  /** 视觉模型候选，首项为推荐默认值。 */
  vision_models: string[]
  /** 该预设放行的主机集合。 */
  hosts: string[]
  /** 控制台或 API Key 申请页地址，只由服务端下发。 */
  console_url: string
  /** 是否需要填写 API Key；本地 Ollama 为 false。 */
  needs_key: boolean
}

/** 高级选项面板提交的转换选项。 */
export interface ConvertOptions {
  /** 转换档位。 */
  profile: ProfileName
  /** 是否启用严格 PDF 限额。 */
  strict_pdf: boolean
  /** 可选的请求级大模型覆盖配置。 */
  llm?: LLMOverrides | null
}

/** 单个转换任务的结果。 */
export interface ConvertResult {
  /** 净化后的文件名。 */
  filename: string
  /** 归一化扩展名。 */
  extension: string
  /** 原始文件字节数。 */
  size_bytes: number
  /** 成功或失败状态。 */
  status: 'ok' | 'error'
  /** 转换得到的 Markdown，失败时为空。 */
  markdown?: string | null
  /** 机器可读的错误码。 */
  error_code?: string | null
  /** 面向用户的错误说明。 */
  message?: string | null
  /** 实际使用的转换档位。 */
  profile: ProfileName
  /** 耗时（毫秒）。 */
  elapsed_ms: number
}

/** 能力接口下发的一个转换档位描述。 */
export interface CapabilityProfile {
  /** 档位标识。 */
  name: ProfileName
  /** 展示名称。 */
  label: string
  /** 功能说明。 */
  description: string
  /** 当前服务端是否可用。 */
  available: boolean
  /** 不可用时的启用条件说明。 */
  requires: string | null
}

/** 一种 Markdown 导出目标的描述。 */
export interface ExportFormatInfo {
  /** 格式标识。 */
  key: ExportFormat
  /** 展示名称。 */
  label: string
  /** 生成文件的扩展名。 */
  extension: string
  /** 下载响应的 MIME 类型。 */
  mime: string
}

/** 服务端大模型配置的非敏感描述，绝不含密钥明文。 */
export interface LLMDefaultsInfo {
  /** 服务端默认模型名。 */
  model: string
  /** 默认端点的主机名。 */
  base_url_host: string | null
  /** 是否配置了服务端默认密钥（仅布尔值）。 */
  has_api_key: boolean
  /** 允许的出站主机清单。 */
  host_allowlist: string[]
  /** 服务端默认 OCR 档位是否可用。 */
  ocr_enabled: boolean
}

/** 二次大模型解析请求。 */
export interface AnalyzeRequest {
  /** 待解析的 Markdown 正文，作为不可信数据交给模型。 */
  markdown: string
  /** 用户自定义解析指令。 */
  prompt: string
  /** 可选的请求级大模型覆盖配置。 */
  llm?: LLMOverrides | null
}

/** 二次大模型解析结果，原始 Markdown 保持不变。 */
export interface AnalyzeResponse {
  /** 模型输出内容。 */
  content: string
  /** 实际使用的文本模型名。 */
  model: string
  /** 模型调用耗时（毫秒）。 */
  elapsed_ms: number
  /** 输出是否因超过上限被截断。 */
  truncated: boolean
}

/** `GET /api/capabilities` 的完整响应，驱动整个页面的能力感知。 */
export interface Capabilities {
  /** 可用转换档位列表。 */
  profiles: CapabilityProfile[]
  /** 允许的上传扩展名。 */
  allowed_extensions: string[]
  /** 格式分类展示数据。 */
  format_groups: Record<string, string[]>
  /** 反向导出格式列表。 */
  export_formats: ExportFormatInfo[]
  /** 各项限额。 */
  limits: Record<string, number>
  /** URL 转换是否开启。 */
  url_enabled: boolean
  /** 出口域名白名单。 */
  url_allowlist: string[]
  /** OCR 插件是否可用。 */
  ocr_enabled: boolean
  /** 服务端大模型默认配置描述。 */
  llm_defaults: LLMDefaultsInfo
  /** 服务商预设列表。 */
  llm_presets: LLMPresetInfo[]
}

/** 统一的 API 错误对象，携带后端返回的稳定错误码与 HTTP 状态码。 */
export class ApiError extends Error {
  /** 机器可读的错误码。 */
  code: string
  /** HTTP 状态码。 */
  status: number

  /**
   * @param code 后端返回的错误码。
   * @param message 面向用户的错误说明。
   * @param status HTTP 状态码。
   */
  constructor(code: string, message: string, status: number) {
    super(message)
    this.code = code
    this.status = status
  }
}

/**
 * 把非 2xx 响应解析为统一的 {@link ApiError} 并抛出。
 *
 * 响应体不是 JSON 时保留默认错误码与说明，避免解析异常掩盖真正的 HTTP 错误。
 *
 * @param response 失败的 fetch 响应。
 * @throws 总是抛出 {@link ApiError}。
 */
async function parseError(response: Response): Promise<never> {
  let code = 'REQUEST_FAILED'
  let message = `请求失败（HTTP ${response.status}）`
  try {
    const body = await response.json()
    if (body?.error_code) code = body.error_code
    if (body?.message) message = body.message
  } catch {
    // 保留默认错误码与说明。
  }
  throw new ApiError(code, message, response.status)
}

/**
 * 拉取服务端能力描述。
 *
 * @returns 完整的能力响应，供页面初始化选项与限额。
 * @throws 请求失败时抛出 {@link ApiError}。
 */
export async function fetchCapabilities(): Promise<Capabilities> {
  const response = await fetch('/api/capabilities')
  if (!response.ok) await parseError(response)
  return response.json()
}

/**
 * 转换单个上传文件。
 *
 * @param file 待转换的文件对象。
 * @param options 转换选项，会以 JSON 字符串放入 multipart 的 options 字段。
 * @returns 单文件转换结果。
 * @throws 请求失败或校验不通过时抛出 {@link ApiError}。
 */
export async function convertFile(file: File, options: ConvertOptions): Promise<ConvertResult> {
  const form = new FormData()
  form.append('file', file)
  form.append('options', JSON.stringify(options))
  const response = await fetch('/api/convert/file', { method: 'POST', body: form })
  if (!response.ok) await parseError(response)
  return response.json()
}

/**
 * 批量转换多个文件。
 *
 * @param files 待转换的文件列表。
 * @param options 整批共用的转换选项。
 * @returns 与上传顺序一致的逐文件结果列表，单项失败不影响其它项。
 * @throws 批量级校验失败时抛出 {@link ApiError}。
 */
export async function convertBatch(files: File[], options: ConvertOptions): Promise<ConvertResult[]> {
  const form = new FormData()
  for (const file of files) form.append('files', file)
  form.append('options', JSON.stringify(options))
  const response = await fetch('/api/convert/batch', { method: 'POST', body: form })
  if (!response.ok) await parseError(response)
  const body = await response.json()
  return body.results
}

/**
 * 抓取并转换一个 URL。
 *
 * @param url 目标地址，须通过服务端出口域名白名单校验。
 * @param options 转换选项。
 * @returns 单文件转换结果。
 * @throws 域名未放行或抓取失败时抛出 {@link ApiError}。
 */
export async function convertUrl(url: string, options: ConvertOptions): Promise<ConvertResult> {
  const response = await fetch('/api/convert/url', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url, options }),
  })
  if (!response.ok) await parseError(response)
  return response.json()
}

/**
 * 对已有 Markdown 做二次大模型解析。
 *
 * @param body 含 Markdown、Prompt 与可选大模型覆盖配置的请求体。
 * @returns 解析结果，用于「AI 解析」视图与原始 Markdown 对照。
 * @throws 未配置密钥、端点被拒或模型调用失败时抛出 {@link ApiError}。
 */
export async function analyzeMarkdown(body: AnalyzeRequest): Promise<AnalyzeResponse> {
  const response = await fetch('/api/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) await parseError(response)
  return response.json()
}

/**
 * 把 Markdown 导出为指定格式的下载文件。
 *
 * @param markdown 待导出的 Markdown 文本。
 * @param format 目标格式。
 * @param filename 客户端原始文件名，用于派生下载文件名。
 * @returns 文件二进制与目标文件名的组合。
 * @throws 内容超限、格式不支持或导出失败时抛出 {@link ApiError}。
 */
export async function exportMarkdown(
  markdown: string,
  format: ExportFormat,
  filename: string = 'document.md',
): Promise<{ blob: Blob; filename: string }> {
  const response = await fetch('/api/export', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ markdown, format, filename }),
  })
  if (!response.ok) await parseError(response)
  const blob = await response.blob()
  const stem = filename.replace(/[\\/]/g, '/').split('/').pop() || 'document'
  return { blob, filename: `${stem.replace(/\.(md|markdown|txt)$/i, '')}.${format}` }
}
