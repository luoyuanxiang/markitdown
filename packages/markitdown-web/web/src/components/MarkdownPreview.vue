<script setup lang="ts">
/**
 * Markdown 结果预览：原始 Markdown / AI 解析双视图、渲染与源码切换、
 * 复制、下载及反向导出格式条，并内嵌 AI 解析面板。
 */
import { ref, computed, watch } from 'vue'
import type { ConvertResult, ExportFormat, ExportFormatInfo, LLMOverrides } from '../api/client'
import { renderMarkdown, downloadText, formatBytes } from '../utils/markdown'
import AiAnalysisPanel from './AiAnalysisPanel.vue'

const props = defineProps<{
  result: ConvertResult | null
  formats?: ExportFormatInfo[]
  exporting?: boolean
  llm?: LLMOverrides
  aiFocus?: number
}>()

const emit = defineEmits<{
  (e: 'export', format: ExportFormat): void
  (e: 'notice', value: { type: 'warn' | 'error' | 'info'; message: string }): void
}>()

const view = ref<'rendered' | 'source'>('rendered')
const mainView = ref<'markdown' | 'ai'>('markdown')
const copied = ref(false)

/** 结果变更时回到 Markdown 主视图；aiFocus 变化时切到 AI 解析视图。 */
watch(() => props.result?.markdown, () => { mainView.value = 'markdown' })
watch(() => props.aiFocus, () => { mainView.value = 'ai' })

/** 清洗后的结果 HTML，用于渲染视图。 */
const html = computed(() => renderMarkdown(props.result?.markdown || ''))
/** 当前结果的 Markdown 文本，空结果按空串处理。 */
const markdown = computed(() => props.result?.markdown || '')
/** 结果字符数，用于状态栏展示。 */
const charCount = computed(() => markdown.value.length)
/** 结果行数，用于状态栏展示。 */
const lineCount = computed(() => (markdown.value.match(/\n/g) || []).length + 1)

/** 复制当前 Markdown；剪贴板 API 不可用时降级为 textarea 选中复制。 */
async function copy() {
  if (!markdown.value) return
  try {
    await navigator.clipboard.writeText(markdown.value)
  } catch {
    const area = document.createElement('textarea')
    area.value = markdown.value
    document.body.appendChild(area)
    area.select()
    document.execCommand('copy')
    area.remove()
  }
  copied.value = true
  setTimeout(() => { copied.value = false }, 1800)
}
</script>

<template>
  <div class="preview">
    <template v-if="result && result.status === 'ok'">
      <div class="preview-bar">
        <div class="preview-meta">
          <span class="doc-icon" aria-hidden="true">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M9.5 2H4a1.5 1.5 0 0 0-1.5 1.5v9A1.5 1.5 0 0 0 4 14h8a1.5 1.5 0 0 0 1.5-1.5V6z"/><path d="M9.5 2v4h4"/></svg>
          </span>
          <span class="doc-name" :title="result.filename">{{ result.filename }}</span>
          <span class="stat">{{ formatBytes(result.size_bytes) }}</span>
          <span class="stat">{{ charCount.toLocaleString() }} 字 · {{ lineCount }} 行</span>
          <span class="stat">{{ result.elapsed_ms }} ms</span>
        </div>
        <div class="preview-actions">
          <div class="view-switch">
            <button :class="{ active: view === 'rendered' }" @click="view = 'rendered'">预览</button>
            <button :class="{ active: view === 'source' }" @click="view = 'source'">源码</button>
          </div>
          <button class="btn" @click="copy">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><rect x="5" y="5" width="8" height="9" rx="1.5"/><path d="M11 5V3.5A1.5 1.5 0 0 0 9.5 2h-6A1.5 1.5 0 0 0 2 3.5v8A1.5 1.5 0 0 0 3.5 13H5"/></svg>
            {{ copied ? '已复制' : '复制' }}
          </button>
          <button class="btn btn-accent" @click="downloadText(result.filename, markdown)">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"><path d="M8 2v8m0 0l-3-3m3 3l3-3M3 13h10"/></svg>
            下载 .md
          </button>
        </div>
      </div>

      <div class="result-tabs">
        <button :class="{ active: mainView === 'markdown' }" @click="mainView = 'markdown'">原始 Markdown</button>
        <button :class="{ active: mainView === 'ai' }" @click="mainView = 'ai'">AI 解析</button>
      </div>

      <template v-if="mainView === 'markdown'">
      <div v-if="formats?.length" class="export-strip">
        <span class="export-label">反向导出</span>
        <button
          v-for="item in formats"
          :key="item.key"
          class="export-pill"
          :disabled="exporting"
          :title="item.label"
          @click="emit('export', item.key)"
        >
          {{ item.extension.slice(1).toUpperCase() }}
        </button>
        <span class="export-hint">把当前 Markdown 转回目标格式</span>
      </div>

      <div v-if="view === 'rendered'" class="markdown-body" v-html="html"></div>
      <pre v-else class="markdown-source"><code>{{ markdown }}</code></pre>
      </template>

      <AiAnalysisPanel
        v-else
        :markdown="markdown"
        :filename="result.filename"
        :llm="llm || {}"
        @notice="emit('notice', $event)"
      />
    </template>

    <div v-else class="preview-empty">
      <div class="empty-visual" aria-hidden="true">
        <span class="line l1"></span><span class="line l2"></span><span class="line l3"></span>
        <span class="line l4"></span><span class="line l5"></span>
      </div>
      <div class="empty-title">Markdown 结果将在这里呈现</div>
      <p class="empty-sub">选择左侧的文件或链接并点击「开始转换」，支持实时预览、一键复制与 .md 下载。</p>
      <div class="empty-hint"><span class="eyebrow">// 结构优先</span> 保留标题、列表、表格与链接，专为 LLM 管道优化</div>
    </div>
  </div>
</template>

<style scoped>
.preview { display: flex; flex-direction: column; min-height: 560px; max-height: 720px; }
.preview-bar {
  display: flex; align-items: center; justify-content: space-between; gap: 14px;
  flex-wrap: wrap; padding: 14px 18px; border-bottom: 1px solid var(--border);
  background: var(--surface-subtle); border-radius: var(--radius-lg) var(--radius-lg) 0 0;
}
.preview-meta { display: flex; align-items: center; gap: 10px; min-width: 0; flex-wrap: wrap; }
.doc-icon { width: 18px; height: 18px; color: var(--accent); flex: none; }
.doc-icon svg { width: 18px; height: 18px; }
.doc-name { font-size: 13px; font-weight: 700; max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.stat { font-family: var(--font-mono); font-size: 11px; color: var(--text-muted); }
.preview-actions { display: flex; align-items: center; gap: 7px; }
.preview-actions svg { width: 14px; height: 14px; }
.view-switch {
  display: inline-flex; padding: 3px; border-radius: 9px;
  background: var(--surface); border: 1px solid var(--border);
}
.view-switch button {
  border: 0; background: transparent; padding: 5px 11px; border-radius: 6px;
  font-size: 12px; font-weight: 600; color: var(--text-muted);
}
.view-switch button.active { background: var(--text); color: var(--bg); }

.result-tabs {
  display: flex; gap: 4px; padding: 8px 18px; border-bottom: 1px solid var(--border);
  background: var(--surface-subtle);
}
.result-tabs button {
  border: 0; background: transparent; padding: 5px 12px; border-radius: 7px;
  font-size: 12px; font-weight: 600; color: var(--text-muted); cursor: pointer;
}
.result-tabs button.active { background: var(--accent-soft); color: var(--accent-hover); }

.export-strip {
  display: flex; align-items: center; flex-wrap: wrap; gap: 6px;
  padding: 9px 18px; border-bottom: 1px solid var(--border);
  background: var(--surface);
}
.export-label {
  font-family: var(--font-mono); font-size: 11px; font-weight: 600;
  color: var(--text-muted); margin-right: 4px;
}
.export-pill {
  border: 1px solid var(--border); background: var(--surface-subtle);
  color: var(--text-secondary); border-radius: 7px; padding: 4px 9px;
  font-family: var(--font-mono); font-size: 11px; font-weight: 700; cursor: pointer;
  transition: all .14s;
}
.export-pill:hover:not(:disabled) {
  border-color: var(--accent); background: var(--accent-soft); color: var(--accent-hover);
}
.export-pill:disabled { opacity: .5; cursor: not-allowed; }
.export-hint { font-size: 11px; color: var(--text-muted); margin-left: auto; }

.markdown-body, .markdown-source {
  flex: 1; overflow: auto; padding: 26px 32px;
  font-size: 14px; line-height: 1.85; color: var(--text-secondary);
}
.markdown-body :deep(h1) { font-size: 1.7em; letter-spacing: -.02em; color: var(--text); margin: 0 0 18px; }
.markdown-body :deep(h2) { font-size: 1.35em; color: var(--text); margin: 26px 0 12px; padding-bottom: 7px; border-bottom: 1px solid var(--border); }
.markdown-body :deep(h3) { font-size: 1.12em; color: var(--text); margin: 20px 0 8px; }
.markdown-body :deep(a) { color: var(--accent-hover); text-decoration: underline; text-underline-offset: 3px; }
.markdown-body :deep(code) {
  font-family: var(--font-mono); font-size: .88em; padding: 2px 6px;
  border-radius: 5px; background: var(--surface-subtle); border: 1px solid var(--border);
}
.markdown-body :deep(pre) {
  padding: 16px 18px; border-radius: 11px; overflow-x: auto;
  background: var(--surface-subtle); border: 1px solid var(--border);
}
.markdown-body :deep(pre code) { padding: 0; border: 0; background: transparent; }
.markdown-body :deep(table) { border-collapse: collapse; width: 100%; margin: 16px 0; font-size: 13px; }
.markdown-body :deep(th), .markdown-body :deep(td) { border: 1px solid var(--border); padding: 8px 12px; text-align: left; }
.markdown-body :deep(th) { background: var(--surface-subtle); color: var(--text); font-weight: 600; }
.markdown-body :deep(blockquote) {
  margin: 16px 0; padding: 8px 16px; border-left: 3px solid var(--accent);
  background: var(--accent-soft); border-radius: 0 8px 8px 0;
}
.markdown-body :deep(img) { max-width: 100%; border-radius: 8px; }
.markdown-source { font-family: var(--font-mono); font-size: 12.5px; line-height: 1.7; white-space: pre-wrap; word-break: break-word; margin: 0; }

.preview-empty {
  flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; padding: 40px 28px;
}
.empty-visual {
  width: 108px; height: 92px; border-radius: 12px; padding: 18px 16px;
  background: var(--surface-subtle); border: 1px solid var(--border);
  display: flex; flex-direction: column; gap: 8px; margin-bottom: 22px;
  box-shadow: var(--shadow-sm);
}
.line { height: 6px; border-radius: 4px; background: var(--border-strong); }
.line.l1 { width: 58%; background: var(--accent); height: 8px; }
.line.l2 { width: 92%; }
.line.l3 { width: 82%; }
.line.l4 { width: 90%; }
.line.l5 { width: 64%; }
.empty-title { font-size: 16px; font-weight: 700; color: var(--text); }
.empty-sub { font-size: 13px; color: var(--text-muted); max-width: 360px; margin: 8px 0 22px; }
.empty-hint { font-size: 12px; color: var(--text-muted); display: flex; align-items: center; gap: 8px; }
</style>
