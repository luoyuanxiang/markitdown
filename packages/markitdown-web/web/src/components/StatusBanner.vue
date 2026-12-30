<script setup lang="ts">
/**
 * 顶部状态提示条：按 warn / error / info 展示消息，并提供关闭按钮。
 */
/** 提示类型与消息文本。 */
defineProps<{
  type: 'warn' | 'error' | 'info'
  message: string
}>()

/** 关闭时派发 dismiss 事件。 */
const emit = defineEmits<{ (e: 'dismiss'): void }>()
</script>

<template>
  <div class="banner" :class="type" role="status">
    <svg v-if="type === 'error'" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6">
      <circle cx="9" cy="9" r="7" /><path d="M9 5.5v4.5M9 12.5h.01" />
    </svg>
    <svg v-else viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6">
      <circle cx="9" cy="9" r="7" /><path d="M9 8v4.5M9 5.5h.01" />
    </svg>
    <span>{{ message }}</span>
    <button title="关闭" @click="emit('dismiss')">×</button>
  </div>
</template>

<style scoped>
.banner {
  display: flex; align-items: center; gap: 10px;
  padding: 11px 14px; border-radius: 11px; margin-top: 14px;
  font-size: 12.5px; font-weight: 500;
  border: 1px solid var(--border); background: var(--surface-subtle); color: var(--text-secondary);
}
.banner svg { width: 16px; height: 16px; flex: none; }
.banner span { flex: 1; }
.banner button { border: 0; background: transparent; font-size: 17px; line-height: 1; color: inherit; opacity: .6; }
.banner button:hover { opacity: 1; }
.banner.warn, .banner.error { background: var(--danger-soft); border-color: color-mix(in srgb, var(--danger) 30%, transparent); color: var(--danger); }
</style>
