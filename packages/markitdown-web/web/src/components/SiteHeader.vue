<script setup lang="ts">
/**
 * 站点头部：主题切换与「功能 / 转换工具」两组下拉导航。
 *
 * 导航项通过事件派发给根组件，由根组件决定切换模式、档位或导出格式。
 */
import { ref, onMounted, onUnmounted } from 'vue'
import type { ExportFormat, ProfileName } from '../api/client'

const props = defineProps<{
  dark: boolean
  formatGroups: Record<string, string[]>
}>()

const emit = defineEmits<{
  (e: 'toggle-theme'): void
  (e: 'select-mode', mode: 'file' | 'batch' | 'url' | 'export'): void
  (e: 'select-format', label: string): void
  (e: 'select-export', format: ExportFormat): void
  (e: 'select-profile', profile: ProfileName): void
  (e: 'select-ai'): void
}>()

const openMenu = ref<'features' | 'tools' | null>(null)
const header = ref<HTMLElement | null>(null)

/**
 * 点击头部以外区域时收起下拉菜单。
 *
 * @param event 文档点击事件。
 */
function onDocClick(event: MouseEvent) {
  if (header.value && !header.value.contains(event.target as Node)) openMenu.value = null
}
/** 挂载时注册文档点击监听，卸载时移除，避免监听器泄漏。 */
onMounted(() => document.addEventListener('click', onDocClick))
onUnmounted(() => document.removeEventListener('click', onDocClick))

const primaryGroups = ['文档', '数据与表格', '网页与图片']
const secondaryGroups = ['Markdown 工具', '导出 Markdown', '智能解析']
const exportGroups = ['Markdown 导出']

/** 导航展示名到导出格式标识的映射。 */
const exportFormatMap: Record<string, ExportFormat> = {
  PDF: 'pdf',
  Word: 'docx',
  PPT: 'pptx',
  Excel: 'xlsx',
  HTML: 'html',
}

/**
 * 从导航选择导出格式并派发 select-export 事件。
 *
 * @param label 格式展示名称。
 */
function pickExport(label: string) {
  openMenu.value = null
  const format = exportFormatMap[label]
  if (format) emit('select-export', format)
}

/**
 * 从导航选择功能项：按名称切换模式、档位或聚焦 AI 解析，并上报格式名称。
 *
 * @param label 功能项展示名称。
 */
function pick(label: string) {
  openMenu.value = null
  if (label === 'OCR 文字识别') {
    emit('select-mode', 'file')
    emit('select-profile', 'ocr')
  } else if (label === '自定义 Prompt 解析' || label === 'AI 解析') {
    emit('select-ai')
  } else if (label === 'URL') emit('select-mode', 'url')
  else if (label === '批量 ZIP 打包') emit('select-mode', 'batch')
  else if (!['在线预览', '格式复制', '源码查看', '单文件下载'].includes(label)) emit('select-mode', 'file')
  emit('select-format', label)
}
</script>

<template>
  <header ref="header" class="site-header">
    <div class="header-inner">
      <a class="brand" href="#top" @click.prevent="openMenu = null">
        <span class="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
            <path d="M14 3v5h5" />
            <path d="M9 13h6M9 16.5h4" />
          </svg>
        </span>
        <span class="brand-name">MarkItDown</span>
      </a>

      <nav class="nav" aria-label="主导航">
        <button class="nav-link" :class="{ active: openMenu === 'features' }" @click.stop="openMenu = openMenu === 'features' ? null : 'features'">
          功能
          <svg class="chev" :class="{ up: openMenu === 'features' }" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6">
            <path d="M4 6l4 4 4-4" />
          </svg>
        </button>
        <button class="nav-link" :class="{ active: openMenu === 'tools' }" @click.stop="openMenu = openMenu === 'tools' ? null : 'tools'">
          转换工具
          <svg class="chev" :class="{ up: openMenu === 'tools' }" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6">
            <path d="M4 6l4 4 4-4" />
          </svg>
        </button>
        <a class="nav-link" href="#workbench">工作台</a>
        <a class="nav-link" href="https://github.com/luoyuanxiang/markitdown" target="_blank" rel="noopener">GitHub</a>
      </nav>

      <div class="header-actions">
        <span class="intranet-pill"><span class="dot"></span>内网部署</span>
        <button class="icon-btn" :title="dark ? '切换浅色主题' : '切换深色主题'" @click="emit('toggle-theme')">
          <svg v-if="!dark" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">
            <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
          </svg>
          <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
          </svg>
        </button>
      </div>
    </div>

    <transition name="menu">
      <div v-if="openMenu === 'features'" class="mega-menu" @click.stop>
        <div class="mega-grid">
          <div v-for="group in primaryGroups" :key="group" class="mega-col">
            <div class="mega-title">{{ group }}</div>
            <button v-for="item in props.formatGroups[group] || []" :key="item" class="mega-item" @click="pick(item)">
              <span class="mega-icon" aria-hidden="true">
                <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M9.5 2H4a1.5 1.5 0 0 0-1.5 1.5v9A1.5 1.5 0 0 0 4 14h8a1.5 1.5 0 0 0 1.5-1.5V6z" />
                  <path d="M9.5 2v4h4" />
                </svg>
              </span>
              <span>{{ item }}转 Markdown</span>
            </button>
          </div>
        </div>
        <div class="mega-divider"></div>
        <div class="mega-grid">
          <div v-for="group in secondaryGroups" :key="group" class="mega-col">
            <div class="mega-title">{{ group }}</div>
            <button v-for="item in props.formatGroups[group] || []" :key="item" class="mega-item" @click="pick(item)">
              <span class="mega-icon" aria-hidden="true">
                <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M3 4h10M3 8h7M3 12h10" />
                </svg>
              </span>
              <span>{{ item }}</span>
            </button>
          </div>
          <div class="mega-col">
            <div class="mega-title">更多资源</div>
            <a class="mega-item" href="https://github.com/luoyuanxiang/markitdown" target="_blank" rel="noopener">
              <span class="mega-icon" aria-hidden="true">
                <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><circle cx="8" cy="8" r="6"/><path d="M2 8h12M8 2c2 2 2 10 0 12M8 2c-2 2-2 10 0 12"/></svg>
              </span>
              <span>Fork 仓库</span>
            </a>
            <button class="mega-item" @click="pick('单文件下载')">
              <span class="mega-icon" aria-hidden="true">
                <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"><path d="M8 2v8m0 0l-3-3m3 3l3-3M3 13h10"/></svg>
              </span>
              <span>使用指南</span>
            </button>
          </div>
        </div>
        <div class="mega-divider"></div>
        <div class="mega-grid">
          <div v-for="group in exportGroups" :key="group" class="mega-col">
            <div class="mega-title">{{ group }}（反向转换）</div>
            <button v-for="item in props.formatGroups[group] || []" :key="item" class="mega-item" @click="pickExport(item)">
              <span class="mega-icon" aria-hidden="true">
                <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M3 5h8m0 0L8.5 2.5M11 5L8.5 7.5M13 11H5m0 0l2.5-2.5M5 11l2.5 2.5" />
                </svg>
              </span>
              <span>Markdown 转 {{ item }}</span>
            </button>
          </div>
          <div class="mega-col">
            <div class="mega-title">双向工作流</div>
            <button class="mega-item" @click="pick('PDF')">
              <span class="mega-icon" aria-hidden="true">
                <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M3 8h10m0 0l-3.5-3.5M13 8l-3.5 3.5"/></svg>
              </span>
              <span>PDF → Markdown → PDF / Word</span>
            </button>
          </div>
        </div>
      </div>

      <div v-else-if="openMenu === 'tools'" class="mini-menu" @click.stop>
        <div class="mini-title">转为 Markdown</div>
        <button class="mini-item" @click="pick('PDF')">PDF 转 Markdown</button>
        <button class="mini-item" @click="pick('Word')">Word 转 Markdown</button>
        <button class="mini-item" @click="pick('表格')">Excel 转 Markdown</button>
        <button class="mini-item" @click="pick('图片')">图片转 Markdown</button>
        <button class="mini-item" @click="pick('URL')">URL 转 Markdown</button>
        <div class="mini-divider"></div>
        <div class="mini-title">Markdown 导出</div>
        <button class="mini-item" @click="pickExport('PDF')">Markdown 转 PDF</button>
        <button class="mini-item" @click="pickExport('Word')">Markdown 转 Word</button>
        <button class="mini-item" @click="pickExport('PPT')">Markdown 转 PPT</button>
        <button class="mini-item" @click="pickExport('Excel')">Markdown 转 Excel</button>
        <button class="mini-item" @click="pickExport('HTML')">Markdown 转 HTML</button>
        <div class="mini-divider"></div>
        <div class="mini-title">智能解析</div>
        <button class="mini-item" @click="pick('OCR 文字识别')">OCR 文字识别</button>
        <button class="mini-item" @click="pick('AI 解析')">自定义 Prompt 解析</button>
      </div>
    </transition>
  </header>
</template>

<style scoped>
.site-header {
  position: sticky;
  top: 0;
  z-index: 50;
  background: color-mix(in srgb, var(--surface) 88%, transparent);
  backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--border);
}
.header-inner {
  max-width: 1280px;
  margin: 0 auto;
  height: 64px;
  padding: 0 32px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 28px;
}
.brand { display: inline-flex; align-items: center; gap: 10px; font-weight: 700; letter-spacing: -.02em; }
.brand-mark {
  width: 30px; height: 30px; border-radius: 9px;
  display: grid; place-items: center;
  background: var(--accent-soft); color: var(--accent);
  border: 1px solid var(--accent-border);
}
.brand-mark svg { width: 18px; height: 18px; }
.brand-name { font-size: 17px; }

.nav { display: flex; align-items: center; gap: 4px; margin-right: auto; }
.nav-link {
  display: inline-flex; align-items: center; gap: 4px;
  border: 0; background: transparent; padding: 8px 13px;
  border-radius: 8px; font-size: 13.5px; font-weight: 500;
  color: var(--text-secondary); transition: background .15s, color .15s;
}
.nav-link:hover, .nav-link.active { background: var(--surface-subtle); color: var(--text); }
.chev { width: 13px; height: 13px; transition: transform .2s; }
.chev.up { transform: rotate(180deg); }

.header-actions { display: flex; align-items: center; gap: 12px; }
.intranet-pill {
  display: inline-flex; align-items: center; gap: 7px;
  padding: 5px 11px; border-radius: 999px;
  background: var(--accent-soft); color: var(--accent-hover);
  font-size: 11.5px; font-weight: 600; letter-spacing: .02em;
}
.intranet-pill .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--accent); }
.icon-btn {
  width: 34px; height: 34px; border-radius: 9px;
  border: 1px solid var(--border); background: var(--surface);
  display: grid; place-items: center; color: var(--text-secondary);
  transition: background .15s, color .15s;
}
.icon-btn:hover { background: var(--surface-subtle); color: var(--text); }
.icon-btn svg { width: 17px; height: 17px; }

.mega-menu, .mini-menu {
  position: absolute; left: 50%; top: calc(100% + 8px);
  transform: translateX(-50%);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 16px;
  box-shadow: var(--shadow-lg);
  padding: 22px 26px;
}
.mega-menu { width: min(920px, calc(100vw - 48px)); }
.mega-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px 28px; }
.mega-title {
  font-family: var(--font-mono); font-size: 11px; letter-spacing: .08em;
  text-transform: uppercase; color: var(--text-muted); margin-bottom: 10px; font-weight: 600;
}
.mega-item {
  width: 100%; display: flex; align-items: center; gap: 10px;
  border: 0; background: transparent; text-align: left;
  padding: 7px 9px; border-radius: 8px; font-size: 13px; color: var(--text-secondary);
  transition: background .14s, color .14s;
}
.mega-item:hover { background: var(--surface-hover); color: var(--text); }
.mega-icon { width: 16px; height: 16px; color: var(--accent); flex: none; }
.mega-icon svg { width: 16px; height: 16px; }
.mega-divider { height: 1px; background: var(--border); margin: 18px 0; }
.mini-menu { width: 220px; padding: 8px; max-height: 70vh; overflow: auto; }
.mini-title {
  font-family: var(--font-mono); font-size: 10.5px; letter-spacing: .06em;
  text-transform: uppercase; color: var(--text-muted); padding: 6px 12px 4px; font-weight: 600;
}
.mini-divider { height: 1px; background: var(--border); margin: 6px 4px; }
.mini-item {
  width: 100%; text-align: left; border: 0; background: transparent;
  padding: 9px 12px; border-radius: 8px; font-size: 13px; color: var(--text-secondary);
}
.mini-item:hover { background: var(--surface-hover); color: var(--text); }

.menu-enter-active, .menu-leave-active { transition: opacity .16s ease, transform .16s ease; }
.menu-enter-from, .menu-leave-to { opacity: 0; transform: translate(-50%, -6px); }

@media (max-width: 860px) {
  .header-inner { padding: 0 18px; gap: 12px; }
  .nav-link { padding: 7px 9px; font-size: 12.5px; }
  .intranet-pill { display: none; }
  .mega-grid { grid-template-columns: repeat(2, 1fr); }
}
</style>
