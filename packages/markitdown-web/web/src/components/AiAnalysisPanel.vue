<script setup lang="ts">
/**
 * AI 解析面板：对已有 Markdown 发起二次大模型解析，并提供渲染/源码双视图与复制下载。
 *
 * 通过 llm 属性接收页面临时大模型配置，解析结果以 notice 事件上报给根组件。
 */
import { ref, computed, watch } from 'vue'
import { ApiError, analyzeMarkdown, type LLMOverrides } from '../api/client'
import { renderMarkdown, downloadText, safeDownloadName } from '../utils/markdown'

const props = defineProps<{
  markdown: string
  filename: string
  llm: LLMOverrides
}>()

const emit = defineEmits<{
  (e: 'notice', value: { type: 'warn' | 'error' | 'info'; message: string }): void
}>()

const DEFAULT_PROMPT = '请将以下内容整理为结构化要点，保留关键数据、标题层级与表格信息。'
const prompt = ref(DEFAULT_PROMPT)
const busy = ref(false)
const content = ref('')
const model = ref('')
const elapsedMs = ref(0)
const truncated = ref(false)
const view = ref<'rendered' | 'source'>('rendered')
const copied = ref(false)

/** 原始 Markdown 变化时清空上一次解析结果，避免展示过期内容。 */
watch(
  () => props.markdown,
  () => {
    content.value = ''
    model.value = ''
    elapsedMs.value = 0
    truncated.value = false
  },
)

/** 把解析结果渲染为清洗后的 HTML，用于渲染视图。 */
const html = computed(() => renderMarkdown(content.value))
/** 由当前文件名派生的 AI 解析结果下载文件名。 */
const aiName = computed(() => `${safeDownloadName(props.filename.replace(/\.[^.]+$/, ''))}.ai`)

/** 发起一次 AI 解析请求，成功后回填内容、模型、耗时与截断标记并上报通知。 */
async function run() {
  if (!props.markdown || !prompt.value.trim() || busy.value) return
  busy.value = true
  content.value = ''
  try {
    const result = await analyzeMarkdown({
      markdown: props.markdown,
      prompt: prompt.value.trim(),
      llm: props.llm,
    })
    content.value = result.content
    model.value = result.model
    elapsedMs.value = result.elapsed_ms
    truncated.value = result.truncated
    emit('notice', {
      type: truncated.value ? 'warn' : 'info',
      message: truncated.value
        ? `AI 解析完成，输出超过上限已截断（模型 ${result.model}）`
        : `AI 解析完成（模型 ${result.model}，${result.elapsed_ms} ms）`,
    })
  } catch (err) {
    const message = err instanceof ApiError ? `[${err.code}] ${err.message}` : 'AI 解析失败，请检查服务与模型配置'
    emit('notice', { type: 'error', message })
  } finally {
    busy.value = false
  }
}

/** 复制解析结果；剪贴板 API 不可用时降级为 textarea 选中复制。 */
async function copy() {
  if (!content.value) return
  try {
    await navigator.clipboard.writeText(content.value)
  } catch {
    const area = document.createElement('textarea')
    area.value = content.value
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
  <div class="ai-panel">
    <div class="ai-compose">
      <div class="ai-label">
        <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
          <path d="M8 1.8l1.7 3.5 3.8.5-2.8 2.6.7 3.8L8 11l-3.4 1.2.7-3.8L2.5 5.8l3.8-.5z" />
        </svg>
        AI 解析指令
      </div>
      <textarea
        v-model="prompt"
        rows="2"
        :disabled="busy"
        placeholder="告诉模型如何处理当前 Markdown，例如：摘要、提取字段、转成 JSON"
      ></textarea>
      <div class="ai-actions">
        <span class="ai-hint">
          基于左侧转换结果二次处理，原文始终保留<span v-if="llm.model"> · 文本模型 {{ llm.model }}</span>
        </span>
        <button class="btn btn-accent" :disabled="busy || !prompt.trim()" @click="run">
          <svg v-if="!busy" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
            <path d="M8 2v10m0 0l-3.5-3.5M8 12l3.5-3.5" />
          </svg>
          <span v-else class="spinner"></span>
          {{ busy ? '解析中…' : content ? '重新解析' : '开始 AI 解析' }}
        </button>
      </div>
    </div>

    <template v-if="content">
      <div class="ai-bar">
        <span class="ai-meta">
          <span class="ai-chip">AI 结果</span>
          <span class="stat">{{ model }}</span>
          <span class="stat">{{ elapsedMs }} ms</span>
          <span v-if="truncated" class="stat warn">已截断</span>
        </span>
        <div class="preview-actions">
          <div class="view-switch">
            <button :class="{ active: view === 'rendered' }" @click="view = 'rendered'">预览</button>
            <button :class="{ active: view === 'source' }" @click="view = 'source'">源码</button>
          </div>
          <button class="btn" @click="copy">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><rect x="5" y="5" width="8" height="9" rx="1.5"/><path d="M11 5V3.5A1.5 1.5 0 0 0 9.5 2h-6A1.5 1.5 0 0 0 2 3.5v8A1.5 1.5 0 0 0 3.5 13H5"/></svg>
            {{ copied ? '已复制' : '复制' }}
          </button>
          <button class="btn btn-accent" @click="downloadText(aiName, content)">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"><path d="M8 2v8m0 0l-3-3m3 3l3-3M3 13h10"/></svg>
            下载 .md
          </button>
        </div>
      </div>
      <div v-if="view === 'rendered'" class="markdown-body" v-html="html"></div>
      <pre v-else class="markdown-source"><code>{{ content }}</code></pre>
    </template>

    <div v-else class="ai-empty">
      <span class="eyebrow">// 二次解析</span>
      <p>填写上方指令并点击「开始 AI 解析」，模型输出会与原 Markdown 并列对照，可复制或单独下载。</p>
    </div>
  </div>
</template>

<style scoped>
.ai-panel { flex: 1; display: flex; flex-direction: column; min-height: 0; }
.ai-compose { padding: 16px 18px; border-bottom: 1px solid var(--border); background: var(--surface-subtle); }
.ai-label { display: inline-flex; align-items: center; gap: 7px; font-size: 12px; font-weight: 700; color: var(--text); margin-bottom: 8px; }
.ai-label svg { width: 15px; height: 15px; color: var(--accent); }
.ai-compose textarea {
  width: 100%; box-sizing: border-box; padding: 9px 11px; border-radius: 9px;
  border: 1px solid var(--border); background: var(--surface); color: var(--text);
  font-size: 12.5px; line-height: 1.6; resize: vertical;
}
.ai-compose textarea:focus { outline: none; border-color: var(--accent); }
.ai-actions { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 10px; }
.ai-hint { font-size: 11px; color: var(--text-muted); }
.ai-actions .btn { flex: none; }
.ai-actions svg { width: 14px; height: 14px; }
.spinner {
  width: 14px; height: 14px; border-radius: 50%;
  border: 2px solid color-mix(in srgb, var(--bg) 30%, transparent);
  border-top-color: var(--bg); animation: spin .7s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

.ai-bar {
  display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
  padding: 10px 18px; border-bottom: 1px solid var(--border); background: var(--surface);
}
.ai-meta { display: flex; align-items: center; gap: 9px; }
.ai-chip {
  font-size: 10.5px; font-weight: 700; padding: 3px 8px; border-radius: 999px;
  background: var(--accent-soft); color: var(--accent-hover);
}
.stat { font-family: var(--font-mono); font-size: 11px; color: var(--text-muted); }
.stat.warn { color: #b45309; }
.preview-actions { display: flex; align-items: center; gap: 7px; }
.preview-actions svg { width: 14px; height: 14px; }
.view-switch { display: inline-flex; padding: 3px; border-radius: 9px; background: var(--surface-subtle); border: 1px solid var(--border); }
.view-switch button {
  border: 0; background: transparent; padding: 5px 11px; border-radius: 6px;
  font-size: 12px; font-weight: 600; color: var(--text-muted);
}
.view-switch button.active { background: var(--text); color: var(--bg); }

.markdown-body, .markdown-source {
  flex: 1; overflow: auto; padding: 24px 32px;
  font-size: 14px; line-height: 1.85; color: var(--text-secondary);
}
.markdown-body :deep(h1) { font-size: 1.6em; color: var(--text); margin: 0 0 16px; }
.markdown-body :deep(h2) { font-size: 1.3em; color: var(--text); margin: 22px 0 10px; }
.markdown-body :deep(table) { border-collapse: collapse; width: 100%; margin: 14px 0; font-size: 13px; }
.markdown-body :deep(th), .markdown-body :deep(td) { border: 1px solid var(--border); padding: 8px 12px; text-align: left; }
.markdown-body :deep(th) { background: var(--surface-subtle); color: var(--text); }
.markdown-body :deep(code) { font-family: var(--font-mono); font-size: .88em; padding: 2px 6px; border-radius: 5px; background: var(--surface-subtle); }
.markdown-source { font-family: var(--font-mono); font-size: 12.5px; line-height: 1.7; white-space: pre-wrap; word-break: break-word; margin: 0; }

.ai-empty { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; padding: 28px; gap: 10px; }
.ai-empty p { font-size: 12.5px; color: var(--text-muted); max-width: 380px; margin: 0; line-height: 1.7; }
</style>
