<script setup lang="ts">
import { NAlert, NButton, NCard, NEmpty, NTag } from 'naive-ui'
import { computed, ref } from 'vue'
import { appState, fail, notify, refreshState } from '../store'

const busy = ref(false)
const state = computed(() => appState.value)
const models = computed(() => state.value?.models ?? [])
const defaultModel = computed(() => state.value?.config.defaultModel ?? '')

async function refresh(): Promise<void> {
  busy.value = true
  try {
    const result = await window.cursorBridge.listModels()
    if (result.ok) {
      notify(`已拉取 ${result.data.length} 个模型`)
    } else {
      fail(result.error)
    }
    await refreshState()
  } finally {
    busy.value = false
  }
}

async function setDefault(model: string): Promise<void> {
  busy.value = true
  try {
    const result = await window.cursorBridge.setDefaultModel(model)
    if (result.ok) {
      appState.value = result.data
      notify(`默认模型已设为 ${model}`)
    } else {
      fail(result.error)
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="page">
    <n-card title="模型列表" size="small">
      <template #header-extra>
        <div class="row">
          <n-tag size="small" type="info">来源：{{ state?.config.mockMode ? 'mock 固定列表' : 'Cursor.models.list()' }}</n-tag>
          <n-button size="small" :loading="busy" :disabled="state?.gateway.status !== 'running'" @click="refresh">
            刷新
          </n-button>
        </div>
      </template>

      <n-alert v-if="state?.gateway.status !== 'running'" type="warning" :bordered="false">
        网关未运行，先到「概览」启动网关，再刷新模型列表。
      </n-alert>

      <table v-else-if="models.length > 0" class="model-table mono">
        <thead>
          <tr>
            <th>id</th>
            <th>显示名</th>
            <th>别名</th>
            <th>默认</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="model in models" :key="model.id">
            <td>{{ model.id }}</td>
            <td>{{ model.display_name || '—' }}</td>
            <td>{{ model.aliases?.join(', ') || '—' }}</td>
            <td>
              <n-tag v-if="model.id === defaultModel" size="small" type="success">默认</n-tag>
              <span v-else class="muted">—</span>
            </td>
            <td>
              <n-button size="tiny" quaternary :disabled="model.id === defaultModel" @click="setDefault(model.id)">
                设为默认
              </n-button>
            </td>
          </tr>
        </tbody>
      </table>

      <n-empty v-else description="还没有模型数据，点击右上角「刷新」" />

      <div class="muted" style="margin-top: 10px">
        默认模型用于请求里没有 <span class="mono">model</span> 字段的情况；DeepSeek Harness 会自带模型 id，所以通常直接选列表里的任意一个即可。
      </div>
    </n-card>
  </div>
</template>

<style scoped>
.model-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
}

.model-table th,
.model-table td {
  text-align: left;
  padding: 6px 8px;
  border-bottom: 1px solid #1f2b38;
}

.model-table th {
  color: #8b9bb0;
  font-weight: 500;
}
</style>
