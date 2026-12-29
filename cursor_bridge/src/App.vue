<script setup lang="ts">
import {
  NAlert,
  NConfigProvider,
  NLayout,
  NLayoutContent,
  NLayoutHeader,
  NLayoutSider,
  NMenu,
  NTag,
  darkTheme,
  dateZhCN,
  zhCN,
} from 'naive-ui'
import type { MenuOption } from 'naive-ui'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import ChatView from './views/ChatView.vue'
import DshView from './views/DshView.vue'
import LogsView from './views/LogsView.vue'
import ModelsView from './views/ModelsView.vue'
import OverviewView from './views/OverviewView.vue'
import { appState, clearMessages, disposeStore, errorMessage, initStore, noticeMessage } from './store'

type ViewKey = 'overview' | 'models' | 'chat' | 'logs' | 'dsh'

const view = ref<ViewKey>('overview')

const menuOptions: MenuOption[] = [
  { label: '概览', key: 'overview' },
  { label: '模型列表', key: 'models' },
  { label: '测试对话', key: 'chat' },
  { label: '日志', key: 'logs' },
  { label: '接入 DSH', key: 'dsh' },
]

const views: Record<ViewKey, unknown> = {
  overview: OverviewView,
  models: ModelsView,
  chat: ChatView,
  logs: LogsView,
  dsh: DshView,
}

const currentView = computed(() => views[view.value])

const status = computed(() => appState.value?.gateway.status ?? 'stopped')
const statusLabel = computed(() => {
  switch (status.value) {
    case 'running':
      return '运行中'
    case 'starting':
      return '启动中'
    case 'stopping':
      return '停止中'
    case 'error':
      return '异常'
    default:
      return '已停止'
  }
})
const statusType = computed(() => {
  switch (status.value) {
    case 'running':
      return 'success' as const
    case 'starting':
    case 'stopping':
      return 'info' as const
    case 'error':
      return 'error' as const
    default:
      return 'default' as const
  }
})

function onMenu(value: string): void {
  view.value = value as ViewKey
}

onMounted(() => initStore())
onUnmounted(() => disposeStore())
</script>

<template>
  <n-config-provider :theme="darkTheme" :locale="zhCN" :date-locale="dateZhCN">
    <n-layout has-sider class="app-shell">
      <n-layout-sider bordered :width="200" content-style="padding-top: 14px;">
        <div class="brand">Cursor Bridge</div>
        <n-menu :value="view" :options="menuOptions" @update:value="onMenu" />
        <div class="muted" style="padding: 18px 18px 0">
          本地 OpenAI 兼容网关<br />
          仅绑定 127.0.0.1
        </div>
      </n-layout-sider>

      <n-layout>
        <n-layout-header bordered class="app-header">
          <span class="title">
            本地网关
            <span v-if="appState?.gateway.baseUrl" class="mono"> · {{ appState.gateway.baseUrl }}</span>
          </span>
          <div class="tags">
            <n-tag v-if="appState?.config.mockMode" type="warning" size="small">MOCK 模式</n-tag>
            <n-tag v-if="appState?.key.masked" size="small" type="info">{{ appState.key.masked }}</n-tag>
            <n-tag v-if="appState?.gateway.port" type="info" size="small" strong>
              端口 {{ appState.gateway.port }}
            </n-tag>
            <n-tag :type="statusType" size="small">{{ statusLabel }}</n-tag>
          </div>
        </n-layout-header>

        <n-layout-content content-style="padding: 16px; height: calc(100vh - 56px); overflow-y: auto;">
          <n-alert v-if="errorMessage" type="error" closable style="margin-bottom: 12px" @close="clearMessages">
            {{ errorMessage }}
          </n-alert>
          <n-alert v-if="noticeMessage" type="success" closable style="margin-bottom: 12px" @close="clearMessages">
            {{ noticeMessage }}
          </n-alert>
          <component :is="currentView" />
        </n-layout-content>
      </n-layout>
    </n-layout>
  </n-config-provider>
</template>
