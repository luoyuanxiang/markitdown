<script setup lang="ts">
/**
 * 高级选项面板：转换档位、PDF 限额开关与大模型服务商预设配置。
 *
 * 预设即白名单：选中卡片后自动带出端点、文本/视觉模型候选与控制台链接；
 * 临时 API Key 只按预设 ID 存在内存 Map 中，刷新页面即清空。
 */
import { computed, ref } from 'vue'
import type {
  CapabilityProfile,
  LLMDefaultsInfo,
  LLMOverrides,
  LLMPresetInfo,
  ProfileName,
} from '../api/client'

const props = defineProps<{
  profiles: CapabilityProfile[]
  modelValue: ProfileName
  strictPdf: boolean
  llm: LLMOverrides
  llmDefaults: LLMDefaultsInfo | null
  presets: LLMPresetInfo[]
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: ProfileName): void
  (e: 'update:strictPdf', value: boolean): void
  (e: 'update:llm', value: LLMOverrides): void
}>()

/** 预设卡片的分组展示顺序。 */
const GROUP_ORDER = ['国内大厂', '聚合与海外', '本地']
const expanded = ref(false)
const llmOpen = ref(false)
const activePresetId = ref(props.llm.preset || '')
// 仅存内存：密钥不写入任何持久化存储，刷新页面即清空。
const keyByPreset = ref<Record<string, string>>({})
/** 取当前选中档位的能力描述。 */
const current = () => props.profiles.find(p => p.name === props.modelValue)

/** 按预设分组顺序整理卡片数据，未归入已知分组的收敛到「其他」。 */
const groupedPresets = computed(() => {
  const known = GROUP_ORDER.map(group => ({
    group,
    items: props.presets.filter(p => p.group === group),
  }))
  const rest = props.presets.filter(p => !GROUP_ORDER.includes(p.group))
  return [...known, ...(rest.length ? [{ group: '其他', items: rest }] : [])].filter(g => g.items.length)
})
/** 当前选中的服务商预设。 */
const activePreset = computed(() => props.presets.find(p => p.id === activePresetId.value) || null)
/** 文本模型候选：优先取预设，未选预设时回退到服务端默认模型。 */
const textModels = computed(() => activePreset.value?.text_models || (props.llmDefaults?.model ? [props.llmDefaults.model] : []))
/** 视觉模型候选：优先取预设，未选预设时回退到服务端默认模型。 */
const visionModels = computed(() => activePreset.value?.vision_models || (props.llmDefaults?.model ? [props.llmDefaults.model] : []))

/** 切换预设前把当前密钥按预设 ID 暂存到内存 Map。 */
function saveCurrentKey() {
  const id = activePresetId.value
  if (!id) return
  const key = props.llm.api_key || ''
  if (key) keyByPreset.value[id] = key
  else delete keyByPreset.value[id]
}

/**
 * 选中服务商预设，一次性带出端点、推荐文本/视觉模型与该预设已存的临时密钥。
 *
 * @param preset 被选中的预设信息。
 */
function selectPreset(preset: LLMPresetInfo) {
  saveCurrentKey()
  activePresetId.value = preset.id
  emit('update:llm', {
    ...props.llm,
    preset: preset.id,
    base_url: preset.base_url,
    model: preset.text_models[0] || null,
    vision_model: preset.vision_models[0] || null,
    api_key: keyByPreset.value[preset.id] || null,
  })
}

/**
 * 更新大模型覆盖配置中的某个字段；api_key 同时同步到内存 Map。
 *
 * @param field 待更新的字段名。
 * @param value 字段值，空串归一化为 null。
 */
function setField(field: keyof LLMOverrides, value: string) {
  if (field === 'api_key' && activePresetId.value) {
    if (value) keyByPreset.value[activePresetId.value] = value
    else delete keyByPreset.value[activePresetId.value]
  }
  emit('update:llm', { ...props.llm, [field]: value || null })
}

/** 清空全部请求级覆盖配置与内存中的临时密钥。 */
function clearOverrides() {
  keyByPreset.value = {}
  activePresetId.value = ''
  emit('update:llm', {})
}
</script>

<template>
  <div class="options">
    <button class="options-toggle" @click="expanded = !expanded">
      <span class="opt-left">
        <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
          <path d="M3 5h12M3 9h12M3 13h12" />
          <circle cx="6.5" cy="5" r="1.6" fill="var(--surface)" />
          <circle cx="11.5" cy="9" r="1.6" fill="var(--surface)" />
          <circle cx="7.5" cy="13" r="1.6" fill="var(--surface)" />
        </svg>
        <span>高级转换选项</span>
        <span class="opt-current">{{ current()?.label || '本地转换' }}</span>
      </span>
      <svg class="chev" :class="{ up: expanded }" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6">
        <path d="M4 6l4 4 4-4" />
      </svg>
    </button>

    <div v-if="expanded" class="options-body">
      <div class="profile-grid">
        <button
          v-for="item in profiles"
          :key="item.name"
          class="profile-card"
          :class="{ selected: modelValue === item.name, unavailable: !item.available }"
          :disabled="!item.available"
          :title="item.available ? item.description : `需要服务端配置 ${item.requires}`"
          @click="emit('update:modelValue', item.name)"
        >
          <span class="profile-name">{{ item.label }}</span>
          <span class="profile-desc">{{ item.available ? item.description : `未启用 · 需配置 ${item.requires}` }}</span>
        </button>
      </div>
      <label class="strict-row">
        <input type="checkbox" :checked="strictPdf" @change="emit('update:strictPdf', ($event.target as HTMLInputElement).checked)" />
        <span>启用 PDF 严格资源限额（推荐，防止超大 PDF 占满内存）</span>
      </label>

      <div class="llm-section">
        <button class="llm-toggle" @click="llmOpen = !llmOpen">
          <span class="llm-title">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
              <path d="M8 1.8l1.7 3.5 3.8.5-2.8 2.6.7 3.8L8 11l-3.4 1.2.7-3.8L2.5 5.8l3.8-.5z" />
            </svg>
            大模型与 OCR 配置
          </span>
          <span class="llm-status">
            {{ activePreset?.label || (llmDefaults?.has_api_key ? `默认 ${llmDefaults.model}` : '未配置默认密钥') }}
          </span>
          <svg class="chev" :class="{ up: llmOpen }" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6">
            <path d="M4 6l4 4 4-4" />
          </svg>
        </button>

        <div v-if="llmOpen" class="llm-body">
          <div class="llm-note">
            选择服务商即自动填好地址与推荐模型，只需填自己的 API Key；临时配置仅本次请求内存使用，不保存、不回显。
          </div>

          <div v-if="groupedPresets.length" class="preset-groups">
            <div v-for="section in groupedPresets" :key="section.group" class="preset-group">
              <div class="preset-group-title">{{ section.group }}</div>
              <div class="preset-grid">
                <div v-for="preset in section.items" :key="preset.id" class="preset-wrap">
                  <button
                    class="preset-card"
                    :class="{ selected: activePresetId === preset.id }"
                    :title="`${preset.label} · ${preset.base_url}`"
                    @click="selectPreset(preset)"
                  >
                    <span class="preset-name">{{ preset.label }}</span>
                    <span class="preset-model">{{ preset.text_models[0] || '自定义模型' }}</span>
                  </button>
                  <a
                    class="preset-link"
                    :href="preset.console_url"
                    target="_blank"
                    rel="noopener noreferrer"
                    :title="`打开 ${preset.label} ${preset.needs_key ? '控制台 / 获取 API Key' : '模型库'}`"
                    @click.stop
                  >
                    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                      <path d="M9 3h4v4M13 3l-6 6M11 10v2.5a.5.5 0 0 1-.5.5h-7a.5.5 0 0 1-.5-.5v-7a.5.5 0 0 1 .5-.5H6" />
                    </svg>
                  </a>
                </div>
              </div>
            </div>
          </div>

          <div class="llm-defaults">
            <span :title="llmDefaults?.host_allowlist.join('、') || ''">
              允许主机 {{ llmDefaults?.host_allowlist.length || 0 }} 个（预设已自动放行）
            </span>
            <button class="link-btn" @click="clearOverrides">清空覆盖</button>
          </div>

          <label class="field">
            <span>Endpoint（OpenAI 兼容）</span>
            <input
              type="url"
              :value="llm.base_url || ''"
              placeholder="选择上方预设自动填入，或填写自定义地址"
              autocomplete="off"
              @input="setField('base_url', ($event.target as HTMLInputElement).value)"
            />
          </label>
          <label v-if="activePreset?.needs_key !== false" class="field">
            <span>
              API Key（临时）
              <a
                v-if="activePreset"
                class="get-key"
                :href="activePreset.console_url"
                target="_blank"
                rel="noopener noreferrer"
              >获取 API Key →</a>
            </span>
            <input
              type="password"
              :value="llm.api_key || ''"
              placeholder="留空使用服务端默认密钥"
              autocomplete="off"
              @input="setField('api_key', ($event.target as HTMLInputElement).value)"
            />
          </label>
          <div v-else class="no-key-hint">
            <span>本地模型无需 API Key</span>
            <a v-if="activePreset" :href="activePreset.console_url" target="_blank" rel="noopener noreferrer">浏览模型库 →</a>
          </div>
          <label class="field">
            <span>文本 / 推理模型（AI 解析用）</span>
            <input
              type="text"
              list="mdw-text-models"
              :value="llm.model || ''"
              :placeholder="textModels[0] || llmDefaults?.model || 'gpt-4o'"
              autocomplete="off"
              @input="setField('model', ($event.target as HTMLInputElement).value)"
            />
            <datalist id="mdw-text-models">
              <option v-for="model in textModels" :key="model" :value="model"></option>
            </datalist>
          </label>
          <label class="field">
            <span>视觉模型（OCR / 图片描述用）</span>
            <input
              type="text"
              list="mdw-vision-models"
              :value="llm.vision_model || ''"
              :placeholder="visionModels[0] || llmDefaults?.model || 'gpt-4o'"
              autocomplete="off"
              @input="setField('vision_model', ($event.target as HTMLInputElement).value)"
            />
            <datalist id="mdw-vision-models">
              <option v-for="model in visionModels" :key="model" :value="model"></option>
            </datalist>
          </label>
          <label class="field">
            <span>OCR 提取提示词（可选）</span>
            <textarea
              rows="2"
              :value="llm.prompt || ''"
              placeholder="例如：提取图中全部文字，保留表格结构，不要添加说明"
              @input="setField('prompt', ($event.target as HTMLTextAreaElement).value)"
            ></textarea>
          </label>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.options { border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; background: var(--surface); }
.options-toggle {
  width: 100%; display: flex; align-items: center; justify-content: space-between;
  border: 0; background: transparent; padding: 12px 15px;
  font-size: 13px; font-weight: 600; color: var(--text-secondary);
}
.options-toggle:hover { background: var(--surface-subtle); }
.opt-left { display: inline-flex; align-items: center; gap: 9px; }
.opt-left svg { width: 16px; height: 16px; color: var(--accent); }
.opt-current {
  font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px;
  background: var(--accent-soft); color: var(--accent-hover);
}
.chev { width: 14px; height: 14px; transition: transform .2s; flex: none; }
.chev.up { transform: rotate(180deg); }
.options-body { padding: 0 15px 15px; border-top: 1px solid var(--border); }
.profile-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; margin-top: 14px; }
.profile-card {
  text-align: left; padding: 10px 12px; border-radius: 10px;
  border: 1px solid var(--border); background: var(--surface-subtle);
  display: flex; flex-direction: column; gap: 3px; transition: all .15s;
}
.profile-card:hover:not(:disabled) { border-color: var(--accent-border); }
.profile-card.selected { border-color: var(--accent); background: var(--accent-soft); }
.profile-card.unavailable { opacity: .5; cursor: not-allowed; }
.profile-name { font-size: 12.5px; font-weight: 600; color: var(--text); }
.profile-desc { font-size: 11px; color: var(--text-muted); line-height: 1.45; }
.strict-row {
  display: flex; align-items: center; gap: 8px; margin-top: 13px;
  font-size: 12px; color: var(--text-secondary); cursor: pointer;
}
.strict-row input { accent-color: var(--accent); }

.llm-section { margin-top: 12px; border: 1px solid var(--border); border-radius: 10px; overflow: hidden; }
.llm-toggle {
  width: 100%; display: flex; align-items: center; gap: 8px;
  border: 0; background: var(--surface-subtle); padding: 10px 12px;
  font-size: 12.5px; font-weight: 600; color: var(--text-secondary);
}
.llm-toggle:hover { background: var(--surface-hover); }
.llm-title { display: inline-flex; align-items: center; gap: 7px; flex: none; }
.llm-title svg { width: 15px; height: 15px; color: var(--accent); }
.llm-status {
  margin-left: auto; font-family: var(--font-mono); font-size: 10.5px;
  color: var(--text-muted); max-width: 155px; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;
}
.llm-body { padding: 12px; border-top: 1px solid var(--border); display: flex; flex-direction: column; gap: 9px; }
.llm-note { font-size: 11px; color: var(--text-muted); line-height: 1.5; }

.preset-groups { display: flex; flex-direction: column; gap: 10px; }
.preset-group-title { font-size: 10.5px; font-weight: 700; letter-spacing: .04em; color: var(--text-muted); margin-bottom: 5px; }
.preset-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.preset-wrap { position: relative; min-width: 0; }
.preset-card {
  width: 100%; box-sizing: border-box; text-align: left; padding: 8px 20px 8px 9px;
  border-radius: 8px; border: 1px solid var(--border); background: var(--surface-subtle);
  display: flex; flex-direction: column; gap: 2px; min-width: 0; transition: all .15s;
}
.preset-card:hover { border-color: var(--accent-border); }
.preset-card.selected { border-color: var(--accent); background: var(--accent-soft); }
.preset-name {
  font-size: 11.5px; font-weight: 600; color: var(--text);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.preset-model {
  font-family: var(--font-mono); font-size: 9.5px; color: var(--text-muted);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.preset-link {
  position: absolute; top: 5px; right: 5px; width: 18px; height: 18px;
  display: inline-flex; align-items: center; justify-content: center;
  border-radius: 5px; color: var(--text-muted);
}
.preset-link:hover { color: var(--accent-hover); background: var(--surface); }
.preset-link svg { width: 11px; height: 11px; }

.llm-defaults {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  font-size: 10.5px; font-family: var(--font-mono); color: var(--text-muted);
}
.link-btn { border: 0; background: transparent; color: var(--accent-hover); font-size: 11px; cursor: pointer; flex: none; }
.field { display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; color: var(--text-secondary); font-weight: 600; }
.field > span { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.get-key, .no-key-hint a { font-size: 10.5px; font-weight: 600; color: var(--accent-hover); text-decoration: none; }
.get-key:hover, .no-key-hint a:hover { text-decoration: underline; }
.field input, .field textarea {
  width: 100%; box-sizing: border-box; padding: 7px 9px;
  border: 1px solid var(--border); border-radius: 8px; background: var(--surface);
  color: var(--text); font-size: 12px; font-family: var(--font-mono); font-weight: 400;
  resize: vertical;
}
.field input:focus, .field textarea:focus { outline: none; border-color: var(--accent); }
.field input::placeholder, .field textarea::placeholder { color: var(--text-muted); }
.no-key-hint {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding: 8px 10px; border: 1px dashed var(--border); border-radius: 8px;
  font-size: 11px; color: var(--text-muted); background: var(--surface-subtle);
}
@media (max-width: 560px) { .profile-grid { grid-template-columns: 1fr; } .preset-grid { grid-template-columns: repeat(2, 1fr); } }
</style>
