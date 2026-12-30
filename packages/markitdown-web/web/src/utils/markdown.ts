/**
 * Markdown 预览渲染、安全文件名与浏览器下载工具。
 *
 * 预览渲染由 markdown-it 生成 HTML 后经 DOMPurify 清洗；下载统一通过
 * 临时 object URL 与锚点触发，并在稍后释放 URL，避免内存泄漏。
 */

import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'

// 关闭原始 HTML 注入，开启自动链接与排版优化；结果仍会再经 DOMPurify 清洗。
const md = new MarkdownIt({
  html: false,
  linkify: true,
  typographer: true,
  breaks: false,
})

/**
 * 把 Markdown 渲染为可安全插入页面的 HTML。
 *
 * @param source 原始 Markdown 文本，空值按空串处理。
 * @returns 经 DOMPurify 清洗后的 HTML 字符串。
 */
export function renderMarkdown(source: string): string {
  return DOMPurify.sanitize(md.render(source || ''), {
    USE_PROFILES: { html: true },
    ADD_ATTR: ['target', 'rel'],
  })
}

/**
 * 把任意文件名净化为可用作下载名的字符串。
 *
 * 替换路径分隔符、Windows 非法字符与控制字符，去掉首尾点号并截断长度。
 *
 * @param name 原始文件名。
 * @returns 安全的下载文件名，空结果回退为 `document`。
 */
export function safeDownloadName(name: string): string {
  const cleaned = (name || 'document')
    .replace(/[\\/:*?"<>|\x00-\x1f]/g, '_')
    .replace(/^\.+|\.+$/g, '')
    .slice(0, 120)
  return cleaned || 'document'
}

/**
 * 以 Markdown 文件形式下载文本内容。
 *
 * @param filename 期望的文件名（不含扩展名也可），会被净化后追加 `.md`。
 * @param content 要写入文件的 Markdown 文本。
 */
export function downloadText(filename: string, content: string): void {
  const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${safeDownloadName(filename)}.md`
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/**
 * 下载任意二进制内容（用于反向导出的文件）。
 *
 * @param filename 下载文件名，会先经净化处理。
 * @param blob 待下载的文件内容。
 */
export function downloadBlob(filename: string, blob: Blob): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = safeDownloadName(filename)
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/**
 * 把字节数格式化为便于阅读的容量文本。
 *
 * @param bytes 原始字节数。
 * @returns B / KB / MB 三档之一的展示字符串。
 */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}
