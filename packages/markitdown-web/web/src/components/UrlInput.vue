<script setup lang="ts">
/**
 * URL 转换输入区：展示出口域名白名单与启用状态，能力未开启时禁用输入。
 */
/** 输入值、URL 转换启用状态、出口域名白名单与禁用标记。 */
defineProps<{
  modelValue: string
  enabled: boolean
  allowlist: string[]
  disabled: boolean
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
}>()
</script>

<template>
  <div class="url-box">
    <div v-if="!enabled" class="url-disabled">
      <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="10" cy="10" r="8"/><path d="M10 6v5M10 14h.01"/></svg>
      <span>服务端未配置出口域名白名单，URL 转换已关闭（防 SSRF 策略）</span>
    </div>
    <template v-else>
      <label class="field-label" for="url-input">输入网页或文档链接</label>
      <div class="url-row">
        <svg class="link-icon" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
          <path d="M8.5 11.5a3.5 3.5 0 0 0 5 0l2.5-2.5a3.5 3.5 0 0 0-5-5L10 5" />
          <path d="M11.5 8.5a3.5 3.5 0 0 0-5 0L4 11a3.5 3.5 0 0 0 5 5L10 15" />
        </svg>
        <input
          id="url-input"
          type="url"
          :value="modelValue"
          :disabled="disabled"
          placeholder="https://example.com/article"
          @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
        />
      </div>
      <div class="allowlist">
        <span class="allow-label">允许的出口域名</span>
        <code v-for="domain in allowlist" :key="domain">{{ domain }}</code>
        <span v-if="!allowlist.length" class="muted">无</span>
      </div>
    </template>
  </div>
</template>

<style scoped>
.url-box { padding: 8px 0; }
.url-disabled {
  display: flex; align-items: center; gap: 10px;
  padding: 18px 16px; border-radius: var(--radius);
  background: var(--surface-subtle); border: 1px solid var(--border);
  font-size: 12.5px; color: var(--text-muted);
}
.url-disabled svg { width: 18px; height: 18px; flex: none; color: var(--text-muted); }
.field-label { display: block; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); margin-bottom: 8px; }
.url-row {
  display: flex; align-items: center; gap: 10px;
  border: 1px solid var(--border-strong); border-radius: var(--radius);
  background: var(--surface); padding: 0 14px;
  transition: border-color .15s, box-shadow .15s;
}
.url-row:focus-within { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
.link-icon { width: 17px; height: 17px; color: var(--text-muted); flex: none; }
.url-row input {
  flex: 1; border: 0; outline: 0; background: transparent;
  padding: 13px 0; font-size: 13.5px; font-family: var(--font-mono);
}
.url-row input::placeholder { color: var(--text-muted); }
.allowlist { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 12px; }
.allow-label { font-size: 11.5px; color: var(--text-muted); margin-right: 2px; }
.allowlist code {
  font-family: var(--font-mono); font-size: 11px;
  padding: 2px 7px; border-radius: 6px;
  background: var(--accent-soft); color: var(--accent-hover);
}
.muted { font-size: 11.5px; color: var(--text-muted); }
</style>
