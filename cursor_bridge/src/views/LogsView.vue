<script setup lang="ts">
import { NAlert, NButton, NCard, NSelect } from 'naive-ui'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import type { LogEntry } from '../../shared/protocol'
import { notify } from '../store'

const entries = ref<LogEntry[]>([])
const level = ref<'all' | LogEntry['level']>('all')
const autoRefresh = ref(true)
let timer: number | null = null

const levelOptions = [
  { label: '全部', value: 'all' },
  { label: 'debug', value: 'debug' },
  { label: 'info', value: 'info' },
  { label: 'warn', value: 'warn' },
  { label: 'error', value: 'error' },
]

const visible = computed(() =>
  entries.value.filter((entry) => level.value === 'all' || entry.level === level.value),
)

const text = computed(() =>
  visible.value
    .map((entry) => {
      const time = new Date(entry.ts).toLocaleTimeString()
      const detail = entry.detail ? ` ${entry.detail}` : ''
      return `${time} [${entry.level.toUpperCase().padEnd(5)}] ${entry.scope.padEnd(7)} ${entry.message}${detail}`
    })
    .join('\n'),
)

async function load(): Promise<void> {
  entries.value = await window.cursorBridge.getLogs()
}

async function clear(): Promise<void> {
  const result = await window.cursorBridge.clearLogs()
  if (result.ok) {
    entries.value = []
    notify('日志已清空（内存缓冲；磁盘日志保留）')
  }
}

async function copy(): Promise<void> {
  await window.cursorBridge.copyText(text.value)
  notify('日志已复制到剪贴板')
}

function openFile(): void {
  void window.cursorBridge.openLogFile()
}

onMounted(() => {
  void load()
  timer = window.setInterval(() => {
    if (autoRefresh.value) void load()
  }, 2000)
})

onUnmounted(() => {
  if (timer !== null) window.clearInterval(timer)
})
</script>

<template>
  <div class="page">
    <n-card title="日志（已脱敏）" size="small">
      <template #header-extra>
        <div class="row">
          <n-select v-model:value="level" :options="levelOptions" size="small" style="width: 110px" />
          <n-button size="small" quaternary @click="openFile">打开日志文件</n-button>
          <n-button size="small" quaternary @click="copy">复制</n-button>
          <n-button size="small" quaternary @click="clear">清空</n-button>
        </div>
      </template>

      <n-alert type="info" :bordered="false">
        API Key、Authorization 头与 token 都在落盘前被替换为 ***；这里显示的是网关（子进程）与壳进程的合并日志。
      </n-alert>

      <div class="log-view" style="margin-top: 10px">
        <div v-if="!text" class="muted">暂无日志</div>
        <template v-else>
          <div v-for="(entry, index) in visible" :key="index" class="log-line" :class="entry.level">
            {{ new Date(entry.ts).toLocaleTimeString() }} [{{ entry.level.toUpperCase() }}]
            {{ entry.scope.padEnd(7) }} {{ entry.message }}
            <span v-if="entry.detail" class="muted"> {{ entry.detail }}</span>
          </div>
        </template>
      </div>
      <div class="row" style="margin-top: 8px">
        <label class="muted">
          <input v-model="autoRefresh" type="checkbox" /> 每 2 秒自动刷新（{{ entries.length }} 行）
        </label>
      </div>
    </n-card>
  </div>
</template>
