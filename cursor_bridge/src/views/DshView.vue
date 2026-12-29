<script setup lang="ts">
import { NAlert, NButton, NCard, NTag } from 'naive-ui'
import { computed } from 'vue'
import type { ModelInfo } from '../../shared/protocol'
import { appState, notify } from '../store'

const state = computed(() => appState.value)
const baseUrl = computed(() => {
  const raw = state.value?.gateway.baseUrl
  if (!raw) return 'http://127.0.0.1:<端口>/v1'
  return raw.endsWith('/v1') ? raw : `${raw.replace(/\/$/, '')}/v1`
})
const token = computed(() => state.value?.gateway.token ?? '')
const tokenPreview = computed(() => (token.value ? token.value : '（生成中…）'))
const models = computed<ModelInfo[]>(() => state.value?.models ?? [])
const defaultModel = computed(() => {
  const configured = state.value?.config.defaultModel
  if (configured) return configured
  const listed = models.value[0]?.id
  if (listed) return listed
  // cursor-composer-2 exists only in the mock catalog.
  if (state.value?.config.mockMode) return 'cursor-composer-2'
  return ''
})
const modelText = computed(() => defaultModel.value || '先到模型列表刷新')
const canCopyAll = computed(() => Boolean(token.value && state.value?.gateway.baseUrl))

const steps = computed(() => [
  '确认「概览」里的网关状态是「运行中」，并记下 baseURL（形如 http://127.0.0.1:47821/v1）。',
  '打开 DeepSeek Harness → 设置 → 模型 → 自定义模型 API。',
  `Base URL 填 ${baseUrl.value}。`,
  'API Key 填下方这串本地令牌（64 位十六进制，首次启动生成、之后固定）。',
  defaultModel.value
    ? `模型 id 填 ${defaultModel.value}（也可以填 /v1/models 返回列表里的任意一个）。`
    : '模型 id 先到「模型」页刷新列表，或在「概览」设置默认模型后再填（不要填未经确认的 id）。',
  '保存后发一条消息验证；流式输出、工具调用与 usage 都由本网关转发到 Cursor。',
])

async function copyBundle(): Promise<void> {
  const raw = state.value?.gateway.baseUrl
  if (!raw || !token.value) return
  const url = raw.endsWith('/v1') ? raw : `${raw.replace(/\/$/, '')}/v1`
  const modelLine = defaultModel.value
    ? `\nModel: ${defaultModel.value}`
    : '\nModel: （未设置，请先到模型列表刷新）'
  await copy(`Base URL: ${url}\nAPI Key: ${token.value}${modelLine}`)
}

async function copy(text: string): Promise<void> {
  await window.cursorBridge.copyText(text)
  notify('已复制到剪贴板')
}
</script>

<template>
  <div class="page">
    <n-card title="接入 DeepSeek Harness" size="small">
      <div class="grid" style="grid-template-columns: repeat(auto-fit, minmax(260px, 1fr))">
        <div>
          <div class="muted">Base URL</div>
          <div class="row">
            <span class="mono">{{ baseUrl }}</span>
            <n-button size="tiny" quaternary :disabled="!state?.gateway.baseUrl" @click="copy(baseUrl)">复制</n-button>
          </div>
        </div>
        <div>
          <div class="muted">模型 id</div>
          <div class="row">
            <span class="mono">{{ modelText }}</span>
            <n-button size="tiny" quaternary :disabled="!defaultModel" @click="copy(defaultModel)">复制</n-button>
          </div>
        </div>
      </div>

      <div class="token-box" style="margin-top: 14px">
        <div class="muted">API Key = 本地令牌（<code>Authorization: Bearer &lt;令牌&gt;</code>）</div>
        <div class="row">
          <span class="mono token-value">{{ tokenPreview }}</span>
          <n-button size="tiny" quaternary :disabled="!token" @click="copy(token)">复制</n-button>
        </div>
        <div class="muted" style="margin-top: 6px">
          以 DPAPI 密文保存在 userData\gateway-token.bin，只在本机、只对 /v1/* 生效；<strong>不要</strong>把它贴到公开 issue 或截图里。
        </div>
      </div>

      <div style="margin-top: 14px" class="row">
        <n-button
          size="small"
          type="primary"
          :disabled="!canCopyAll"
          @click="copyBundle"
        >
          一键复制全部
        </n-button>
        <n-tag v-if="state?.config.mockMode" size="small" type="warning">当前是 MOCK 模式，没有真实模型输出</n-tag>
      </div>

      <div class="muted" style="margin: 16px 0 6px">步骤</div>
      <ol class="steps">
        <li v-for="(step, index) in steps" :key="index">{{ step }}</li>
      </ol>

      <n-alert v-if="state?.gateway.tokenError" type="warning" :bordered="false" style="margin-top: 14px" title="令牌未持久化">
        {{ state.gateway.tokenError }}
      </n-alert>

      <n-alert type="info" :bordered="false" style="margin-top: 14px" title="关于会话">
        {{ state?.notes.sessionPersistence }}
      </n-alert>
      <n-alert type="info" :bordered="false" style="margin-top: 10px" title="关于端口">
        默认端口 47821；被占用时自动尝试 47822…47831。实际端口显示在窗口右上角和「概览」里，DSH 的 Base URL 要跟着它走。
      </n-alert>
    </n-card>
  </div>
</template>

<style scoped>
.steps {
  margin: 0;
  padding-left: 20px;
  line-height: 1.9;
  font-size: 13px;
  color: #c8d6e5;
}

.token-box {
  padding: 10px 12px;
  border: 1px solid #25405a;
  border-radius: 8px;
  background: #101a24;
}

.token-value {
  font-size: 12px;
  color: #8ad0ff;
  word-break: break-all;
}
</style>
