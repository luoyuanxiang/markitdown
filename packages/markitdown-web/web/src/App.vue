<script setup lang="ts">
/**
 * 工作台根组件：串联模式切换、能力加载、转换/导出请求与结果展示。
 *
 * 负责持有全部页面级状态（能力描述、当前模式、文件与 URL、转换选项、
 * 结果列表与提示条），并把事件分发给各子组件；具体请求由 api/client.ts 完成。
 */
import { ref, computed, onMounted, watch } from 'vue'
import JSZip from 'jszip'
import SiteHeader from './components/SiteHeader.vue'
import FileDropzone from './components/FileDropzone.vue'
import UrlInput from './components/UrlInput.vue'
import OptionsPanel from './components/OptionsPanel.vue'
import ExportInput from './components/ExportInput.vue'
import MarkdownPreview from './components/MarkdownPreview.vue'
import BatchList from './components/BatchList.vue'
import StatusBanner from './components/StatusBanner.vue'
import {
  ApiError,
  fetchCapabilities,
  convertFile,
  convertBatch,
  convertUrl,
  exportMarkdown,
  type Capabilities,
  type ConvertOptions,
  type ConvertResult,
  type ExportFormat,
  type LLMOverrides,
  type ProfileName,
} from './api/client'
import { downloadBlob, formatBytes, safeDownloadName } from './utils/markdown'

/** 页面工作模式：单文件、批量、URL 转换与反向导出。 */
type Mode = 'file' | 'batch' | 'url' | 'export'

const dark = ref(localStorage.getItem('mdw-theme') === 'dark')
watch(dark, value => {
  document.documentElement.dataset.theme = value ? 'dark' : 'light'
  localStorage.setItem('mdw-theme', value ? 'dark' : 'light')
}, { immediate: true })

const caps = ref<Capabilities | null>(null)
const mode = ref<Mode>('file')
const files = ref<File[]>([])
const url = ref('')
const exportText = ref('')
const exportFormat = ref<ExportFormat>('pdf')
const exportFilename = ref('document.md')
const profile = ref<ProfileName>('local')
const strictPdf = ref(true)
const llmOverrides = ref<LLMOverrides>({})
const aiFocus = ref(0)
const busy = ref(false)
const results = ref<ConvertResult[]>([])
const activeIndex = ref(0)
const selectedFormat = ref('PDF')
const notice = ref<{ type: 'warn' | 'error' | 'info'; message: string } | null>(null)
const dropzoneRef = ref<InstanceType<typeof FileDropzone> | null>(null)

/** 聚合当前转换档位、PDF 限额开关与大模型覆盖配置，供各转换接口复用。 */
const options = computed<ConvertOptions>(() => ({
  profile: profile.value,
  strict_pdf: strictPdf.value,
  llm: llmOverrides.value,
}))
/** 当前选中的转换结果，供预览区与导出操作使用。 */
const activeResult = computed(() => results.value[activeIndex.value] || null)
/** 批量结果中转换成功的条目，用于 ZIP 打包下载。 */
const okResults = computed(() => results.value.filter(r => r.status === 'ok' && r.markdown))
/** 服务端下发的 Markdown 大小上限，未加载能力时使用 2 MB 兜底。 */
const maxMarkdownBytes = computed(() => caps.value?.limits.max_markdown_bytes || 2 * 1024 * 1024)
/** 反向导出输入文本的 UTF-8 字节数，用于超限判断。 */
const exportByteSize = computed(() => new TextEncoder().encode(exportText.value).length)
/**
 * 提交按钮是否可用：需能力已加载且未处于请求中，
 * 并按当前模式检查 URL、导出文本或已选文件是否满足前置条件。
 */
const canSubmit = computed(() => {
  if (busy.value || !caps.value) return false
  if (mode.value === 'url') return !!(url.value.trim() && caps.value.url_enabled)
  if (mode.value === 'export') return !!(exportText.value.trim() && exportByteSize.value <= maxMarkdownBytes.value)
  return files.value.length > 0
})

/**
 * 启动时拉取能力描述；连接失败时以提示条给出错误说明。
 */
onMounted(async () => {
  try {
    caps.value = await fetchCapabilities()
  } catch (err) {
    notice.value = { type: 'error', message: err instanceof ApiError ? err.message : '无法连接到转换服务' }
  }
})

/**
 * 切换工作模式，并清空提示与上一次的结果列表。
 *
 * @param next 目标工作模式。
 */
function selectMode(next: Mode) {
  mode.value = next
  notice.value = null
  results.value = []
  activeIndex.value = 0
}

/**
 * 记录导航中选中的格式名称，用于结果区展示。
 *
 * @param label 格式展示名称。
 */
function selectFormat(label: string) {
  selectedFormat.value = label
}

/**
 * 从导航进入反向导出模式并滚动到工作区。
 *
 * @param format 目标导出格式。
 */
function selectExport(format: ExportFormat) {
  selectMode('export')
  exportFormat.value = format
  setTimeout(() => document.getElementById('workbench')?.scrollIntoView({ behavior: 'smooth' }), 30)
}

/**
 * 切换转换档位；档位不可用时提示所需的服务端配置或临时密钥。
 *
 * @param next 目标档位。
 */
function selectProfile(next: ProfileName) {
  const item = caps.value?.profiles.find(p => p.name === next)
  if (item && !item.available) {
    warn(`「${item.label}」尚未启用：需要 ${item.requires || '服务端配置'}，也可在高级选项中填写临时密钥`)
    return
  }
  profile.value = next
  setTimeout(() => document.getElementById('workbench')?.scrollIntoView({ behavior: 'smooth' }), 30)
}

/** 聚焦 AI 解析视图；尚未产生转换结果时先给出提示。 */
function focusAi() {
  if (!activeResult.value?.markdown) {
    warn('请先完成一次转换，再使用 AI 解析')
    setTimeout(() => document.getElementById('workbench')?.scrollIntoView({ behavior: 'smooth' }), 30)
    return
  }
  aiFocus.value += 1
  setTimeout(() => document.getElementById('workbench')?.scrollIntoView({ behavior: 'smooth' }), 30)
}

/**
 * 显示一条警告提示。
 *
 * @param message 提示文本。
 */
function warn(message: string) {
  notice.value = { type: 'warn', message }
}

/**
 * 调用导出接口并触发浏览器下载，同时反馈结果或错误提示。
 *
 * @param markdown 待导出的 Markdown 文本。
 * @param format 目标格式。
 * @param filename 客户端原始文件名，用于派生下载名。
 */
async function performExport(markdown: string, format: ExportFormat, filename: string) {
  busy.value = true
  notice.value = null
  try {
    const out = await exportMarkdown(markdown, format, filename)
    downloadBlob(out.filename, out.blob)
    notice.value = { type: 'info', message: `已导出 ${out.filename}（${formatBytes(out.blob.size)}）` }
  } catch (err) {
    const message = err instanceof ApiError ? `[${err.code}] ${err.message}` : '导出失败，请检查服务是否正常运行'
    notice.value = { type: 'error', message }
  } finally {
    busy.value = false
  }
}

/**
 * 把当前选中的转换结果直接导出为指定格式。
 *
 * @param format 目标格式。
 */
function exportFromResult(format: ExportFormat) {
  const md = activeResult.value?.markdown
  if (!md) return
  void performExport(md, format, activeResult.value?.filename || 'document.md')
}

/**
 * 主提交入口：按当前模式执行导出、单文件、批量或 URL 转换，
 * 并自动把选中结果定位到第一个成功项。
 */
async function run() {
  if (!canSubmit.value) return
  if (mode.value === 'export') {
    await performExport(exportText.value, exportFormat.value, exportFilename.value)
    return
  }
  busy.value = true
  notice.value = null
  results.value = []
  activeIndex.value = 0
  try {
    if (mode.value === 'file') {
      results.value = [await convertFile(files.value[0], options.value)]
    } else if (mode.value === 'batch') {
      results.value = await convertBatch(files.value, options.value)
      if (results.value.every(r => r.status === 'error')) {
        notice.value = { type: 'error', message: '所有文件均未转换成功，请查看下方队列中的错误原因' }
      }
    } else {
      results.value = [await convertUrl(url.value.trim(), options.value)]
    }
    const firstOk = results.value.findIndex(r => r.status === 'ok')
    if (firstOk >= 0) activeIndex.value = firstOk
  } catch (err) {
    const message = err instanceof ApiError ? `[${err.code}] ${err.message}` : '请求失败，请检查服务是否正常运行'
    notice.value = { type: 'error', message }
  } finally {
    busy.value = false
  }
}

/**
 * 从批量队列中选中指定结果。
 *
 * @param result 被点击的结果项。
 */
function pickResult(result: ConvertResult) {
  const index = results.value.findIndex(r => r.filename === result.filename && r.markdown === result.markdown)
  if (index >= 0) activeIndex.value = index
}

/** 把批量转换成功的 Markdown 结果打包成 ZIP 并下载，同名文件自动追加序号。 */
async function downloadBundle() {
  if (!okResults.value.length) return
  const zip = new JSZip()
  for (const [i, item] of okResults.value.entries()) {
    const stem = safeDownloadName(item.filename.replace(/\.[^.]+$/, ''))
    let name = `${stem}.md`
    if (zip.file(name)) name = `${stem}-${i + 1}.md`
    zip.file(name, item.markdown || '')
  }
  const blob = await zip.generateAsync({ type: 'blob' })
  const href = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = href
  a.download = 'markitdown-bundle.zip'
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(href), 1000)
}
</script>

<template>
  <div id="top">
    <SiteHeader
      :dark="dark"
      :format-groups="caps?.format_groups || {}"
      @toggle-theme="dark = !dark"
      @select-mode="selectMode"
      @select-format="selectFormat"
      @select-export="selectExport"
      @select-profile="selectProfile"
      @select-ai="focusAi"
    />

    <main class="page">
      <section class="hero fade-up">
        <div class="breadcrumb">
          <span>MarkItDown</span><span class="sep">/</span>
          <span>{{ mode === 'export' ? `Markdown 转 ${exportFormat.toUpperCase()}` : `Markdown 转 ${selectedFormat}` }}</span>
        </div>
        <h1>{{ mode === 'export' ? '把干净的 Markdown，转回任意文档' : '把任意文档，转成干净的 Markdown' }}</h1>
        <p class="hero-sub">双向结构化转换与智能解析：文件 → Markdown 支持视觉 OCR 识别扫描件与内嵌图片，Markdown → PDF / Word / PPT / Excel / HTML 一键导出，并可配大模型按自定义 Prompt 二次解析；全部在内网完成，文件即转即走。</p>
        <div class="eyebrow">// 双向转换 · OCR 与可配大模型 · 内网私有 · 不留存任何文件</div>
      </section>

      <section id="workbench" class="workbench">
        <div class="panel input-panel card fade-up delay-1">
          <div class="panel-head">
            <div>
              <div class="panel-title">转换输入</div>
              <div class="panel-desc">{{ mode === 'export' ? '粘贴 Markdown 并选目标格式' : '选择文件类型与处理档位' }}</div>
            </div>
            <span class="step-index">01</span>
          </div>

          <div class="mode-tabs" role="tablist">
            <button :class="{ active: mode === 'file' }" @click="selectMode('file')">单文件</button>
            <button :class="{ active: mode === 'batch' }" @click="selectMode('batch')">批量文件</button>
            <button :class="{ active: mode === 'url' }" @click="selectMode('url')">URL 链接</button>
            <button :class="{ active: mode === 'export' }" @click="selectMode('export')">反向导出</button>
          </div>

          <div class="input-body">
            <ExportInput
              v-if="mode === 'export'"
              v-model="exportText"
              v-model:format="exportFormat"
              v-model:filename="exportFilename"
              :formats="caps?.export_formats || []"
              :max-bytes="maxMarkdownBytes"
              :disabled="busy"
              @warn="warn"
            />
            <FileDropzone
              v-else-if="mode !== 'url'"
              ref="dropzoneRef"
              :multiple="mode === 'batch'"
              :max-bytes="caps?.limits.max_file_bytes || 20 * 1024 * 1024"
              :max-files="caps?.limits.max_batch_files || 10"
              :max-total-bytes="caps?.limits.max_batch_total_bytes || 50 * 1024 * 1024"
              :allowed-extensions="caps?.allowed_extensions || []"
              :disabled="busy"
              @update:files="files = $event"
              @warn="warn"
            />
            <UrlInput
              v-else
              v-model="url"
              :enabled="!!caps?.url_enabled"
              :allowlist="caps?.url_allowlist || []"
              :disabled="busy"
            />

            <OptionsPanel
              v-if="mode !== 'export'"
              v-model="profile"
              v-model:strict-pdf="strictPdf"
              v-model:llm="llmOverrides"
              :profiles="caps?.profiles || []"
              :llm-defaults="caps?.llm_defaults || null"
              :presets="caps?.llm_presets || []"
            />

            <button class="btn btn-primary submit-btn" :disabled="!canSubmit" @click="run">
              <svg v-if="!busy" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                <path d="M3 9h12m0 0l-4.5-4.5M15 9l-4.5 4.5" />
              </svg>
              <span v-else class="spinner"></span>
              {{ busy ? (mode === 'export' ? '正在导出…' : '正在转换…') : (mode === 'export' ? `导出 ${exportFormat.toUpperCase()}` : '开始转换') }}
            </button>

            <button v-if="okResults.length > 1" class="btn bundle-btn" @click="downloadBundle">
              <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"><path d="M8 2v8m0 0l-3-3m3 3l3-3M3 13h10"/></svg>
              打包下载全部 .md（{{ okResults.length }} 个）
            </button>

            <StatusBanner v-if="notice" :type="notice.type" :message="notice.message" @dismiss="notice = null" />
          </div>
        </div>

        <div class="panel output-panel card fade-up delay-2">
          <div class="panel-head">
            <div>
              <div class="panel-title">转换结果</div>
              <div class="panel-desc">预览、复制与导出 Markdown</div>
            </div>
            <span class="step-index">02</span>
          </div>
          <BatchList
            v-if="mode === 'batch' && results.length"
            :results="results"
            :active-filename="activeResult?.filename || ''"
            @select="pickResult"
          />
          <MarkdownPreview
            :result="activeResult"
            :formats="caps?.export_formats || []"
            :exporting="busy"
            :llm="llmOverrides"
            :ai-focus="aiFocus"
            @export="exportFromResult"
            @notice="notice = $event"
          />
        </div>
      </section>

      <footer class="footer fade-up delay-3">
        <span class="eyebrow">// MarkItDown Web Workbench</span>
        <span>基于 <a href="https://github.com/microsoft/markitdown" target="_blank" rel="noopener">microsoft/markitdown</a> 构建 · 本地增量子包 · 无数据库、无历史留存</span>
      </footer>
    </main>
  </div>
</template>

<style scoped>
.page { max-width: 1280px; margin: 0 auto; padding: 56px 32px 72px; }
.hero { max-width: 720px; margin-bottom: 40px; }
.breadcrumb {
  display: flex; align-items: center; gap: 9px;
  font-size: 12.5px; color: var(--text-muted); margin-bottom: 18px;
}
.breadcrumb span:first-child { text-decoration: underline; text-underline-offset: 3px; }
.breadcrumb .sep { opacity: .45; }
.hero h1 {
  font-size: clamp(30px, 4vw, 44px); line-height: 1.22;
  letter-spacing: -.035em; font-weight: 700; margin: 0 0 16px; color: var(--text);
}
.hero-sub { font-size: 15px; color: var(--text-secondary); margin: 0 0 20px; max-width: 620px; }

.workbench { display: grid; grid-template-columns: minmax(340px, 430px) minmax(0, 1fr); gap: 22px; align-items: start; }
.panel { overflow: hidden; }
.panel-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 20px 22px 16px; border-bottom: 1px solid var(--border);
}
.panel-title { font-size: 15px; font-weight: 700; color: var(--text); }
.panel-desc { font-size: 12px; color: var(--text-muted); margin-top: 2px; }
.step-index {
  font-family: var(--font-mono); font-size: 12px; font-weight: 600;
  color: var(--accent); background: var(--accent-soft);
  padding: 4px 9px; border-radius: 7px;
}

.mode-tabs {
  display: flex; gap: 4px; margin: 16px 20px 0; padding: 4px;
  background: var(--surface-subtle); border: 1px solid var(--border); border-radius: 11px;
}
.mode-tabs button {
  flex: 1; border: 0; background: transparent; padding: 8px 6px;
  border-radius: 8px; font-size: 12.5px; font-weight: 600; color: var(--text-muted);
  transition: all .16s;
}
.mode-tabs button.active { background: var(--surface); color: var(--text); box-shadow: var(--shadow-sm); }

.input-body { padding: 16px 20px 22px; }
.submit-btn { width: 100%; margin-top: 16px; }
.bundle-btn { width: 100%; margin-top: 9px; }
.bundle-btn svg { width: 14px; height: 14px; }
.spinner {
  width: 14px; height: 14px; border-radius: 50%;
  border: 2px solid color-mix(in srgb, var(--bg) 30%, transparent);
  border-top-color: var(--bg); animation: spin .7s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

.footer {
  margin-top: 48px; padding-top: 22px; border-top: 1px solid var(--border);
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px;
  font-size: 12px; color: var(--text-muted);
}
.footer a { color: var(--accent-hover); text-decoration: underline; text-underline-offset: 3px; }

@media (max-width: 980px) {
  .page { padding: 36px 18px 56px; }
  .workbench { grid-template-columns: 1fr; }
}
</style>
