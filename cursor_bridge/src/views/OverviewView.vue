<script setup lang="ts">
import { NAlert, NButton, NCard, NInput, NInputNumber, NStatistic, NTag } from 'naive-ui'
import { computed, ref, watch } from 'vue'
import { appState, fail, notify, refreshState } from '../store'

const keyInput = ref('')
const portInput = ref<number | null>(null)
const busy = ref<string | null>(null)

const state = computed(() => appState.value)
const status = computed(() => state.value?.gateway.status ?? 'stopped')
const running = computed(() => status.value === 'running')
/** starting/stopping still have a child, but the gateway is not up yet. */
const canStart = computed(
  () => status.value !== 'running' && status.value !== 'starting' && status.value !== 'stopping',
)
/** Child may still be alive while status is error (failed health checks). */
const canStop = computed(
  () =>
    status.value === 'running' ||
    status.value === 'starting' ||
    (status.value === 'error' && Boolean(state.value?.gateway.pid)),
)
const stats = computed(() => state.value?.stats ?? null)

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

async function run(label: string, action: () => Promise<void>): Promise<void> {
  busy.value = label
  try {
    await action()
  } catch (error) {
    fail((error as Error).message)
  } finally {
    busy.value = null
    await refreshState()
  }
}

async function start(): Promise<void> {
  await run('start', async () => {
    const result = await window.cursorBridge.startGateway()
    if (result.ok) {
      appState.value = result.data
      notify('网关已启动')
    } else {
      fail(result.error)
    }
  })
}

async function stop(): Promise<void> {
  await run('stop', async () => {
    const result = await window.cursorBridge.stopGateway()
    if (result.ok) {
      appState.value = result.data
      notify('网关已停止')
    } else {
      fail(result.error)
    }
  })
}

async function restart(): Promise<void> {
  await run('restart', async () => {
    const result = await window.cursorBridge.restartGateway()
    if (result.ok) {
      appState.value = result.data
      notify('网关已重启（会话已重置）')
    } else {
      fail(result.error)
    }
  })
}

async function saveKey(): Promise<void> {
  await run('key', async () => {
    const result = await window.cursorBridge.setApiKey(keyInput.value)
    if (result.ok) {
      keyInput.value = ''
      appState.value = result.data
      notify('API Key 已使用 DPAPI 加密保存')
    } else {
      fail(result.error)
    }
  })
}

async function clearKey(): Promise<void> {
  await run('key', async () => {
    const result = await window.cursorBridge.clearApiKey()
    if (result.ok) {
      appState.value = result.data
      notify('API Key 已清除，网关已停止')
    } else {
      fail(result.error)
    }
  })
}

async function savePort(): Promise<void> {
  await run('port', async () => {
    const result = await window.cursorBridge.setPort(portInput.value ?? 0)
    if (result.ok) {
      appState.value = result.data
      notify('端口偏好已保存')
    } else {
      fail(result.error)
    }
  })
}

async function clearSessions(): Promise<void> {
  await run('sessions', async () => {
    const result = await window.cursorBridge.clearSessions()
    if (result.ok) notify('会话已清空，下一次请求会重新创建 Cursor agent')
    else fail(result.error)
  })
}

async function copy(text: string | null | undefined): Promise<void> {
  if (!text) return
  await window.cursorBridge.copyText(text)
  notify('已复制到剪贴板')
}

function syncPortInput(): void {
  portInput.value = state.value?.gateway.portPreference ?? 0
}
syncPortInput()
watch(
  () => state.value?.gateway.portPreference,
  (value) => {
    if (typeof value === 'number') portInput.value = value
  },
)
</script>

<template>
  <div class="page">
    <n-alert type="warning" :bordered="false" style="margin-bottom: 12px">
      关闭窗口只会隐藏到系统托盘，网关继续运行；要彻底停止请在托盘菜单选「退出（停止网关）」，或点本页的「停止」。
    </n-alert>
    <div class="grid">
      <n-card title="网关状态" size="small">
        <div class="row" style="margin-bottom: 10px">
          <n-tag :type="statusType" size="small">{{ statusLabel }}</n-tag>
          <n-tag v-if="state?.config.mockMode" type="warning" size="small">MOCK</n-tag>
          <span class="muted">PID {{ state?.gateway.pid ?? '-' }}</span>
        </div>
        <div class="muted">监听地址</div>
        <div class="row">
          <span class="mono">{{ state?.gateway.baseUrl ?? '未启动' }}</span>
          <n-button size="tiny" quaternary :disabled="!state?.gateway.baseUrl" @click="copy(state?.gateway.baseUrl)">
            复制
          </n-button>
        </div>
        <div class="muted" style="margin-top: 8px">默认模型</div>
        <div class="mono">{{ state?.config.defaultModel || '（未设置，使用 /v1/models 第一个）' }}</div>
        <div class="row" style="margin-top: 12px">
          <n-button size="small" type="primary" :loading="busy === 'start'" :disabled="!canStart" @click="start">
            启动
          </n-button>
          <n-button size="small" :loading="busy === 'stop'" :disabled="!canStop" @click="stop">停止</n-button>
          <n-button size="small" quaternary :loading="busy === 'restart'" :disabled="!canStop" @click="restart">
            重启
          </n-button>
          <n-button size="small" quaternary :disabled="!running" @click="clearSessions">清空会话</n-button>
        </div>
        <n-alert v-if="state?.gateway.error" type="error" :bordered="false" style="margin-top: 10px">
          {{ state.gateway.error }}
        </n-alert>
      </n-card>

      <n-card title="计数" size="small">
        <div class="grid" style="grid-template-columns: repeat(2, minmax(90px, 1fr))">
          <n-statistic label="请求" :value="stats?.requests ?? 0" />
          <n-statistic label="错误" :value="stats?.errors ?? 0" />
          <n-statistic label="活跃运行" :value="stats?.activeRuns ?? 0" />
          <n-statistic label="会话" :value="stats?.sessions ?? 0" />
          <n-statistic label="工具调用" :value="stats?.toolCalls ?? 0" />
          <n-statistic label="已取消" :value="stats?.cancelledRuns ?? 0" />
        </div>
        <div v-if="stats?.lastError" class="muted" style="margin-top: 10px">
          最近错误：{{ stats.lastError.code }} — {{ stats.lastError.message }}
        </div>
      </n-card>

      <n-card title="Cursor API Key" size="small">
        <div class="row" style="margin-bottom: 8px">
          <n-tag v-if="state?.key.configured" type="success" size="small">已保存 {{ state.key.masked }}</n-tag>
          <n-tag v-else type="default" size="small">未配置</n-tag>
          <n-tag :type="state?.key.storageAvailable ? 'info' : 'error'" size="small">
            {{ state?.key.storageAvailable ? 'DPAPI 可用' : 'DPAPI 不可用' }}
          </n-tag>
        </div>
        <n-input
          v-model:value="keyInput"
          type="password"
          show-password-on="click"
          placeholder="粘贴 Cursor API Key（sk-... / key_...）"
          size="small"
          :disabled="!!state?.config.mockMode"
        />
        <div class="row" style="margin-top: 8px">
          <n-button
            size="small"
            type="primary"
            :loading="busy === 'key'"
            :disabled="!keyInput || !!state?.config.mockMode"
            @click="saveKey"
          >
            保存
          </n-button>
          <n-button size="small" quaternary :loading="busy === 'key'" :disabled="!state?.key.configured" @click="clearKey">
            清除
          </n-button>
        </div>
        <div class="muted" style="margin-top: 8px">
          仅显示末 4 位；明文只存在于主进程内存与网关子进程环境，日志已脱敏。
        </div>
        <n-alert v-if="state?.key.error" type="warning" :bordered="false" style="margin-top: 8px">
          {{ state.key.error }}
        </n-alert>
        <n-alert v-if="state?.config.mockMode" type="info" :bordered="false" style="margin-top: 8px">
          MOCK 模式不会读取 Cursor API Key，也不需要联网。
        </n-alert>
      </n-card>

      <n-card title="端口" size="small">
        <div class="muted">首选端口。默认 47821，被占用时自动向后回退；填 0 才交给系统分配。</div>
        <div class="row" style="margin-top: 8px">
          <n-input-number v-model:value="portInput" :min="0" :max="65535" size="small" style="width: 140px" />
          <n-button size="small" :loading="busy === 'port'" @click="savePort">保存</n-button>
        </div>
        <div class="muted" style="margin-top: 8px">
          当前实际端口：{{ state?.gateway.port ?? '—' }}；保存后如网关在运行会自动重启。
        </div>
      </n-card>
    </div>

    <n-alert type="info" :bordered="false" title="会话与重启">
      {{ state?.notes.sessionPersistence }}
    </n-alert>
    <n-alert type="default" :bordered="false" title="密钥存储">
      {{ state?.notes.security }}
    </n-alert>
    <n-alert type="info" :bordered="false" title="接入 DeepSeek Harness">
      {{ state?.notes.dsh }}
    </n-alert>
  </div>
</template>
