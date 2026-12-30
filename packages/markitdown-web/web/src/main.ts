/**
 * 前端应用入口：创建 Vue 应用、挂载根组件并引入全局样式。
 */

import { createApp } from 'vue'
import App from './App.vue'
import './styles.css'

createApp(App).mount('#app')
