<script setup lang="ts">
/**
 * 批量转换结果队列：列出每项的文件名、大小与状态，点击可切换选中项。
 */
import type { ConvertResult } from '../api/client'
import { formatBytes } from '../utils/markdown'

/** 结果列表与当前选中项文件名。 */
defineProps<{
  results: ConvertResult[]
  activeFilename: string
}>()

/** 选中某项结果时向外派发 select 事件。 */
const emit = defineEmits<{ (e: 'select', result: ConvertResult): void }>()
</script>

<template>
  <div v-if="results.length" class="batch-list">
    <div class="batch-head">
      <span>转换队列</span>
      <span class="count">{{ results.filter(r => r.status === 'ok').length }} / {{ results.length }} 成功</span>
    </div>
    <button
      v-for="(item, index) in results"
      :key="`${item.filename}-${index}`"
      class="batch-row"
      :class="{ selected: activeFilename === item.filename, failed: item.status === 'error' }"
      @click="item.status === 'ok' && emit('select', item)"
    >
      <span class="badge" :class="item.status">
        <svg v-if="item.status === 'ok'" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 7.5l2.6 2.6L11 4.5"/></svg>
        <svg v-else viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 4l6 6M10 4l-6 6"/></svg>
      </span>
      <span class="name" :title="item.filename">{{ item.filename }}</span>
      <span class="detail">
        {{ item.status === 'ok' ? `${formatBytes(item.size_bytes)} · ${item.elapsed_ms} ms` : (item.message || item.error_code) }}
      </span>
    </button>
  </div>
</template>

<style scoped>
.batch-list { border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; margin-top: 14px; background: var(--surface); }
.batch-head {
  display: flex; justify-content: space-between; align-items: center;
  padding: 10px 14px; background: var(--surface-subtle);
  font-size: 12px; font-weight: 700; color: var(--text-secondary);
  border-bottom: 1px solid var(--border);
}
.count { font-family: var(--font-mono); font-weight: 500; color: var(--accent-hover); }
.batch-row {
  width: 100%; display: flex; align-items: center; gap: 9px;
  padding: 9px 14px; border: 0; border-bottom: 1px solid var(--border);
  background: transparent; text-align: left; transition: background .14s;
}
.batch-row:last-child { border-bottom: 0; }
.batch-row:hover { background: var(--surface-subtle); }
.batch-row.selected { background: var(--accent-soft); }
.batch-row.failed { cursor: default; }
.badge { width: 18px; height: 18px; border-radius: 50%; display: grid; place-items: center; flex: none; }
.badge svg { width: 12px; height: 12px; }
.badge.ok { background: var(--accent-soft); color: var(--accent-hover); }
.badge.error { background: var(--danger-soft); color: var(--danger); }
.name { font-size: 12.5px; font-weight: 600; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.detail { font-family: var(--font-mono); font-size: 10.5px; color: var(--text-muted); max-width: 52%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.batch-row.failed .detail { color: var(--danger); font-family: var(--font-sans); }
</style>
