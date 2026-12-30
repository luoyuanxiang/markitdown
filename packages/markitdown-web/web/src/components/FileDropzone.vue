<script setup lang="ts">
/**
 * 文件拖拽/选择区：在前端做扩展名、空文件、单文件与批量总量的预校验。
 *
 * 服务端仍会独立执行完整校验，此处仅用于减少无效请求并即时反馈。
 */
import { ref, computed } from 'vue'
import { formatBytes } from '../utils/markdown'

const props = defineProps<{
  multiple: boolean
  maxBytes: number
  maxFiles: number
  maxTotalBytes: number
  allowedExtensions: string[]
  disabled: boolean
}>()

const emit = defineEmits<{
  (e: 'update:files', files: File[]): void
  (e: 'warn', message: string): void
}>()

const dragging = ref(false)
const files = ref<File[]>([])
const input = ref<HTMLInputElement | null>(null)

/** 允许扩展名的展示文案，用于拖放区提示。 */
const extLabel = computed(() => props.allowedExtensions.join(' · ').replaceAll('.', '').toUpperCase())

/**
 * 校验并合并一批待上传文件：过滤不支持类型、空文件与超限文件，
 * 多文件模式下按文件名与大小去重，并检查数量与总大小预算。
 *
 * @param filesIn 来自 input 或拖拽的文件集合。
 */
function accept(filesIn: FileList | File[]) {
  const incoming = Array.from(filesIn)
  const warned: string[] = []
  const accepted: File[] = []

  for (const file of incoming) {
    const ext = '.' + (file.name.split('.').pop() || '').toLowerCase()
    if (!props.allowedExtensions.includes(ext)) {
      warned.push(`${file.name}：不支持的类型 ${ext || '无扩展名'}`)
      continue
    }
    if (file.size === 0) {
      warned.push(`${file.name}：文件为空`)
      continue
    }
    if (file.size > props.maxBytes) {
      warned.push(`${file.name}：超过 ${formatBytes(props.maxBytes)} 上限`)
      continue
    }
    accepted.push(file)
  }

  if (warned.length) emit('warn', warned.slice(0, 2).join('；'))
  if (!accepted.length) return

  const merged = props.multiple ? [...files.value, ...accepted] : [accepted[0]]
  const unique = props.multiple
    ? merged.filter((f, i, arr) => arr.findIndex(x => x.name === f.name && x.size === f.size) === i)
    : merged

  if (props.multiple && unique.length > props.maxFiles) {
    emit('warn', `单次最多 ${props.maxFiles} 个文件，已保留前 ${props.maxFiles} 个`)
    unique.splice(props.maxFiles)
  }
  const total = unique.reduce((sum, f) => sum + f.size, 0)
  if (props.multiple && total > props.maxTotalBytes) {
    emit('warn', `批量总大小超过 ${formatBytes(props.maxTotalBytes)}，请减少文件`)
    return
  }

  files.value = unique
  emit('update:files', unique)
}

/**
 * 处理拖拽投放。
 *
 * @param event 拖拽事件，禁用状态下直接忽略。
 */
function onDrop(event: DragEvent) {
  dragging.value = false
  if (props.disabled || !event.dataTransfer?.files.length) return
  accept(event.dataTransfer.files)
}

/**
 * 处理文件选择框变更，读取后立即清空 value 以便重复选择同一文件。
 *
 * @param event 输入框变更事件。
 */
function onPick(event: Event) {
  const target = event.target as HTMLInputElement
  if (target.files) accept(target.files)
  target.value = ''
}

/**
 * 从已选列表中移除指定位置的文件并同步给父组件。
 *
 * @param index 待移除项的下标。
 */
function remove(index: number) {
  files.value.splice(index, 1)
  emit('update:files', [...files.value])
}

/** 清空已选文件列表并同步给父组件。 */
function clear() {
  files.value = []
  emit('update:files', [])
}

/** 向父组件暴露 clear 方法，便于切换模式或提交后重置。 */
defineExpose({ clear })
</script>

<template>
  <div class="dropzone-wrap">
    <div
      class="dropzone"
      :class="{ dragging, disabled }"
      @dragover.prevent="dragging = !disabled"
      @dragleave.prevent="dragging = false"
      @drop.prevent="onDrop"
      @click="!disabled && input?.click()"
    >
      <input
        ref="input"
        type="file"
        hidden
        :multiple="multiple"
        :accept="allowedExtensions.join(',')"
        @change="onPick"
      />
      <div class="dz-icon" aria-hidden="true">
        <svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <path d="M14 18V5m0 0l-4.5 4.5M14 5l4.5 4.5" />
          <path d="M4 17v4a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-4" />
        </svg>
      </div>
      <div class="dz-title">拖拽文件到这里，或 <span>点击选择</span></div>
      <div class="dz-sub">支持 {{ multiple ? `最多 ${maxFiles} 个文件 · 总大小 ${formatBytes(maxTotalBytes)}` : `单文件 ${formatBytes(maxBytes)}` }}</div>
      <div class="dz-tags">{{ extLabel }}</div>
    </div>

    <ul v-if="files.length" class="picked">
      <li v-for="(file, index) in files" :key="`${file.name}-${file.size}`">
        <span class="file-dot"></span>
        <span class="file-name" :title="file.name">{{ file.name }}</span>
        <span class="file-size">{{ formatBytes(file.size) }}</span>
        <button class="remove-btn" :disabled="disabled" title="移除" @click.stop="remove(index)">×</button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.dropzone {
  border: 1.5px dashed var(--border-strong);
  border-radius: var(--radius);
  background: var(--surface-subtle);
  padding: 30px 20px;
  text-align: center;
  transition: border-color .2s, background .2s, transform .2s, box-shadow .2s;
  cursor: pointer;
}
.dropzone:hover:not(.disabled), .dropzone.dragging {
  border-color: var(--accent);
  background: var(--accent-soft);
  transform: translateY(-2px);
  box-shadow: 0 10px 28px rgba(10, 155, 116, .09);
}
.dropzone.disabled { opacity: .55; cursor: not-allowed; }
.dz-icon {
  width: 48px; height: 48px; margin: 0 auto 12px;
  border-radius: 14px; display: grid; place-items: center;
  background: var(--surface); color: var(--accent);
  border: 1px solid var(--border); box-shadow: var(--shadow-sm);
}
.dz-icon svg { width: 24px; height: 24px; }
.dz-title { font-size: 14.5px; font-weight: 600; color: var(--text); }
.dz-title span { color: var(--accent-hover); }
.dz-sub { font-size: 12px; color: var(--text-muted); margin-top: 4px; }
.dz-tags {
  margin-top: 14px; font-family: var(--font-mono); font-size: 10.5px;
  letter-spacing: .03em; color: var(--text-muted); line-height: 1.8;
  max-width: 100%;
}
.picked { list-style: none; margin: 12px 0 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.picked li {
  display: flex; align-items: center; gap: 9px;
  padding: 8px 11px; border-radius: 9px;
  background: var(--surface-subtle); border: 1px solid var(--border);
  font-size: 12.5px;
}
.file-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--accent); flex: none; }
.file-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }
.file-size { color: var(--text-muted); font-family: var(--font-mono); font-size: 11px; flex: none; }
.remove-btn {
  border: 0; background: transparent; color: var(--text-muted);
  font-size: 17px; line-height: 1; padding: 0 3px;
}
.remove-btn:hover { color: var(--danger); }
</style>
