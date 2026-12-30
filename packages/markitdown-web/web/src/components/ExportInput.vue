<script setup lang="ts">
/**
 * 反向导出输入区：支持粘贴或拖入 Markdown 文本、选择目标格式与文件名。
 */
import { computed, ref } from 'vue'
import type { ExportFormat, ExportFormatInfo } from '../api/client'
import { formatBytes } from '../utils/markdown'

const props = defineProps<{
  modelValue: string
  format: ExportFormat
  formats: ExportFormatInfo[]
  filename: string
  maxBytes: number
  disabled: boolean
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'update:format', value: ExportFormat): void
  (e: 'update:filename', value: string): void
  (e: 'warn', message: string): void
}>()

const fileRef = ref<HTMLInputElement | null>(null)
const dragging = ref(false)

/** 当前输入文本的 UTF-8 字节数。 */
const byteSize = computed(() => new TextEncoder().encode(props.modelValue).length)
/** 输入是否超过服务端下发的 Markdown 大小上限。 */
const overLimit = computed(() => byteSize.value > props.maxBytes)

/** 各导出格式的说明文案与扩展名标签，用于格式卡片展示。 */
const formatMeta: Record<ExportFormat, { desc: string; ext: string }> = {
  pdf: { desc: 'A4 排版 · 中文与表格', ext: 'PDF' },
  docx: { desc: '标题 / 列表 / 表格', ext: 'DOCX' },
  pptx: { desc: '按标题自动分页', ext: 'PPTX' },
  xlsx: { desc: '表格与大纲分表', ext: 'XLSX' },
  html: { desc: '独立单文件 · 可打印', ext: 'HTML' },
}

/**
 * 读取用户选择的 Markdown 文本文件并回填输入内容与文件名。
 *
 * @param file 待读取的文件；仅接受 .md / .markdown / .txt 且不超过上限。
 */
async function readFile(file: File) {
  if (!/\.(md|markdown|txt)$/i.test(file.name)) {
    emit('warn', '请选择 .md、.markdown 或 .txt 文件')
    return
  }
  if (file.size > props.maxBytes) {
    emit('warn', `文件超过 ${formatBytes(props.maxBytes)} 上限`)
    return
  }
  emit('update:filename', file.name)
  emit('update:modelValue', await file.text())
}

/**
 * 处理拖拽投放，取第一个文件交给 readFile。
 *
 * @param event 拖拽事件。
 */
function onDrop(event: DragEvent) {
  dragging.value = false
  const file = event.dataTransfer?.files?.[0]
  if (file && !props.disabled) void readFile(file)
}
</script>

<template>
  <div class="export-input">
    <div class="field-label">目标格式</div>
    <div class="format-grid">
      <button
        v-for="item in formats"
        :key="item.key"
        type="button"
        class="format-card"
        :class="{ active: format === item.key }"
        :disabled="disabled"
        @click="emit('update:format', item.key)"
      >
        <span class="format-ext">{{ formatMeta[item.key]?.ext || item.extension.toUpperCase().slice(1) }}</span>
        <span class="format-desc">{{ formatMeta[item.key]?.desc || item.label }}</span>
      </button>
    </div>

    <div
      class="editor-wrap"
      :class="{ dragging, over: overLimit }"
      @dragover.prevent="dragging = true"
      @dragleave.prevent="dragging = false"
      @drop.prevent="onDrop"
    >
      <div class="editor-head">
        <span class="editor-title">Markdown 源码</span>
        <button type="button" class="file-btn" :disabled="disabled" @click="fileRef?.click()">
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
            <path d="M9.5 2H4a1.5 1.5 0 0 0-1.5 1.5v9A1.5 1.5 0 0 0 4 14h8a1.5 1.5 0 0 0 1.5-1.5V6z" />
            <path d="M9.5 2v4h4" />
          </svg>
          打开 .md 文件
        </button>
        <input
          ref="fileRef"
          type="file"
          accept=".md,.markdown,.txt,text/markdown,text/plain"
          hidden
          @change="(e) => { const f = (e.target as HTMLInputElement).files?.[0]; if (f) void readFile(f); (e.target as HTMLInputElement).value = '' }"
        />
      </div>
      <textarea
        :value="modelValue"
        :disabled="disabled"
        spellcheck="false"
        placeholder="# 在这里粘贴 Markdown，或将 .md / .txt 文件拖入此处…&#10;&#10;支持标题、列表、代码块、GFM 表格与引用。"
        @input="emit('update:modelValue', ($event.target as HTMLTextAreaElement).value)"
      ></textarea>
      <div class="editor-foot">
        <span>{{ formatBytes(byteSize) }} / {{ formatBytes(maxBytes) }}</span>
        <span v-if="overLimit" class="limit-warn">已超出上限</span>
        <span v-else>拖入文件可直接读取</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.export-input { display: flex; flex-direction: column; gap: 14px; }
.field-label {
  font-family: var(--font-mono); font-size: 11px; letter-spacing: .08em;
  text-transform: uppercase; color: var(--text-muted); font-weight: 600;
}
.format-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 7px; }
.format-card {
  display: flex; flex-direction: column; align-items: flex-start; gap: 4px;
  padding: 9px 10px; border-radius: 10px; border: 1px solid var(--border);
  background: var(--surface); text-align: left; transition: all .15s;
}
.format-card:hover:not(:disabled) { border-color: var(--accent-border); background: var(--accent-soft); }
.format-card.active {
  border-color: var(--accent); background: var(--accent-soft);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 14%, transparent);
}
.format-ext { font-family: var(--font-mono); font-size: 12px; font-weight: 700; color: var(--text); }
.format-card.active .format-ext { color: var(--accent-hover); }
.format-desc { font-size: 10.5px; color: var(--text-muted); line-height: 1.3; }

.editor-wrap {
  border: 1px solid var(--border); border-radius: 12px; overflow: hidden;
  background: var(--surface); transition: border-color .15s, box-shadow .15s;
}
.editor-wrap.dragging { border-color: var(--accent); box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 12%, transparent); }
.editor-wrap.over { border-color: #dc2626; }
.editor-head {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding: 9px 13px; border-bottom: 1px solid var(--border); background: var(--surface-subtle);
}
.editor-title { font-size: 12px; font-weight: 600; color: var(--text-secondary); }
.file-btn {
  display: inline-flex; align-items: center; gap: 6px;
  border: 1px solid var(--border); background: var(--surface); color: var(--text-secondary);
  border-radius: 8px; padding: 5px 10px; font-size: 11.5px; font-weight: 600; cursor: pointer;
}
.file-btn:hover:not(:disabled) { border-color: var(--accent-border); color: var(--accent-hover); }
.file-btn svg { width: 13px; height: 13px; }
textarea {
  display: block; width: 100%; min-height: 240px; resize: vertical;
  border: 0; outline: 0; padding: 15px 16px;
  font-family: var(--font-mono); font-size: 12.5px; line-height: 1.7;
  color: var(--text); background: var(--surface);
}
textarea::placeholder { color: var(--text-muted); }
.editor-foot {
  display: flex; justify-content: space-between; gap: 8px;
  padding: 8px 13px; border-top: 1px solid var(--border); background: var(--surface-subtle);
  font-family: var(--font-mono); font-size: 11px; color: var(--text-muted);
}
.limit-warn { color: #dc2626; font-weight: 600; }
@media (max-width: 640px) { .format-grid { grid-template-columns: repeat(3, 1fr); } }
</style>
