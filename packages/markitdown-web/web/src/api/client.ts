export type ProfileName = 'local' | 'plugins' | 'ocr' | 'llm_caption' | 'docintel' | 'cu'
export type ExportFormat = 'pdf' | 'docx' | 'pptx' | 'xlsx' | 'html'

export interface LLMOverrides {
  preset?: string | null
  base_url?: string | null
  api_key?: string | null
  model?: string | null
  vision_model?: string | null
  prompt?: string | null
}

export interface LLMPresetInfo {
  id: string
  label: string
  group: string
  base_url: string
  text_models: string[]
  vision_models: string[]
  hosts: string[]
  console_url: string
  needs_key: boolean
}

export interface ConvertOptions {
  profile: ProfileName
  strict_pdf: boolean
  llm?: LLMOverrides | null
}

export interface ConvertResult {
  filename: string
  extension: string
  size_bytes: number
  status: 'ok' | 'error'
  markdown?: string | null
  error_code?: string | null
  message?: string | null
  profile: ProfileName
  elapsed_ms: number
}

export interface CapabilityProfile {
  name: ProfileName
  label: string
  description: string
  available: boolean
  requires: string | null
}

export interface ExportFormatInfo {
  key: ExportFormat
  label: string
  extension: string
  mime: string
}

export interface LLMDefaultsInfo {
  model: string
  base_url_host: string | null
  has_api_key: boolean
  host_allowlist: string[]
  ocr_enabled: boolean
}

export interface AnalyzeRequest {
  markdown: string
  prompt: string
  llm?: LLMOverrides | null
}

export interface AnalyzeResponse {
  content: string
  model: string
  elapsed_ms: number
  truncated: boolean
}

export interface Capabilities {
  profiles: CapabilityProfile[]
  allowed_extensions: string[]
  format_groups: Record<string, string[]>
  export_formats: ExportFormatInfo[]
  limits: Record<string, number>
  url_enabled: boolean
  url_allowlist: string[]
  ocr_enabled: boolean
  llm_defaults: LLMDefaultsInfo
  llm_presets: LLMPresetInfo[]
}

export class ApiError extends Error {
  code: string
  status: number
  constructor(code: string, message: string, status: number) {
    super(message)
    this.code = code
    this.status = status
  }
}

async function parseError(response: Response): Promise<never> {
  let code = 'REQUEST_FAILED'
  let message = `请求失败（HTTP ${response.status}）`
  try {
    const body = await response.json()
    if (body?.error_code) code = body.error_code
    if (body?.message) message = body.message
  } catch {
    // keep defaults
  }
  throw new ApiError(code, message, response.status)
}

export async function fetchCapabilities(): Promise<Capabilities> {
  const response = await fetch('/api/capabilities')
  if (!response.ok) await parseError(response)
  return response.json()
}

export async function convertFile(file: File, options: ConvertOptions): Promise<ConvertResult> {
  const form = new FormData()
  form.append('file', file)
  form.append('options', JSON.stringify(options))
  const response = await fetch('/api/convert/file', { method: 'POST', body: form })
  if (!response.ok) await parseError(response)
  return response.json()
}

export async function convertBatch(files: File[], options: ConvertOptions): Promise<ConvertResult[]> {
  const form = new FormData()
  for (const file of files) form.append('files', file)
  form.append('options', JSON.stringify(options))
  const response = await fetch('/api/convert/batch', { method: 'POST', body: form })
  if (!response.ok) await parseError(response)
  const body = await response.json()
  return body.results
}

export async function convertUrl(url: string, options: ConvertOptions): Promise<ConvertResult> {
  const response = await fetch('/api/convert/url', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url, options }),
  })
  if (!response.ok) await parseError(response)
  return response.json()
}

export async function analyzeMarkdown(body: AnalyzeRequest): Promise<AnalyzeResponse> {
  const response = await fetch('/api/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) await parseError(response)
  return response.json()
}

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
