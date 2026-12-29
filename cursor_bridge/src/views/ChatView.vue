<script setup lang="ts">
import { NAlert, NButton, NCard, NInput, NSelect, NTag } from 'naive-ui'
import { computed, nextTick, onUnmounted, ref } from 'vue'
import { appState, fail, notify } from '../store'

interface UiToolCall {
  id: string
  name: string
  arguments: string
}

interface UiMessage {
  role: 'user' | 'assistant' | 'tool'
  content: string
  toolCalls?: UiToolCall[]
  toolCallId?: string
  streaming?: boolean
}

interface Usage {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
}

type ChatRequestMessage =
  | { role: 'user'; content: string }
  | { role: 'assistant'; content: string; tool_calls?: Array<{ id: string; type: 'function'; function: { name: string; arguments: string } }> }
  | { role: 'tool'; content: string; tool_call_id: string }

/** Idle-abort threshold: a stalled stream must not hang the page forever. */
const IDLE_TIMEOUT_MS = 90_000
/** How many tool-call round trips the test page will auto-answer. */
const MAX_TOOL_ROUNDS = 2
const TOOL_STUB = JSON.stringify({
  ok: false,
  error: 'tool execution is not available in the built-in test chat',
})

const messages = ref<UiMessage[]>([])
const input = ref('')
const model = ref<string | null>(null)
const streaming = ref(false)
const usage = ref<Usage | null>(null)
const lastError = ref<string | null>(null)
const scrollRef = ref<HTMLElement | null>(null)
let controller: AbortController | null = null
let idleTimer: number | null = null
let timedOut = false

const modelOptions = computed(() =>
  (appState.value?.models ?? []).map((entry) => ({
    label: entry.display_name ? `${entry.id} · ${entry.display_name}` : entry.id,
    value: entry.id,
  })),
)
const canSend = computed(
  () => input.value.trim().length > 0 && !streaming.value && appState.value?.gateway.status === 'running',
)

async function scrollToBottom(): Promise<void> {
  await nextTick()
  if (scrollRef.value) scrollRef.value.scrollTop = scrollRef.value.scrollHeight
}

function authHeaders(): Record<string, string> {
  const token = appState.value?.gateway.token ?? ''
  return token ? { Authorization: `Bearer ${token}` } : {}
}

function buildHistory(): ChatRequestMessage[] {
  return messages.value
    .filter((message) => !message.streaming)
    .map((message) => {
      if (message.role === 'tool') {
        return {
          role: 'tool' as const,
          content: message.content,
          tool_call_id: message.toolCallId ?? 'call_unknown',
        }
      }
      if (message.role === 'assistant') {
        return {
          role: 'assistant' as const,
          content: message.content,
          ...(message.toolCalls && message.toolCalls.length > 0
            ? {
                tool_calls: message.toolCalls.map((call) => ({
                  id: call.id,
                  type: 'function' as const,
                  function: { name: call.name, arguments: call.arguments },
                })),
              }
            : {}),
        }
      }
      return { role: 'user' as const, content: message.content }
    })
}

function armIdleTimer(): void {
  if (idleTimer !== null) window.clearTimeout(idleTimer)
  idleTimer = window.setTimeout(() => {
    timedOut = true
    controller?.abort()
  }, IDLE_TIMEOUT_MS)
}

function clearIdleTimer(): void {
  if (idleTimer !== null) window.clearTimeout(idleTimer)
  idleTimer = null
}

// Leaving the page destroys this view (<component :is>). Abort so the gateway
// round is not left running with no Stop button on screen.
onUnmounted(() => {
  controller?.abort()
  clearIdleTimer()
})

/** One streaming round trip; appends the assistant message to `messages`. */
async function runTurn(outgoing: ChatRequestMessage[]): Promise<UiToolCall[]> {
  const baseUrl = appState.value?.gateway.baseUrl
  if (!baseUrl) {
    fail('网关未运行，无法测试对话')
    return []
  }

  const assistant: UiMessage = { role: 'assistant', content: '', toolCalls: [], streaming: true }
  messages.value.push(assistant)
  streaming.value = true
  controller = new AbortController()
  timedOut = false
  await scrollToBottom()
  armIdleTimer()

  try {
    const response = await fetch(`${baseUrl}/v1/chat/completions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({
        model: model.value ?? undefined,
        messages: outgoing,
        stream: true,
        stream_options: { include_usage: true },
      }),
      signal: controller.signal,
    })
    if (!response.ok || !response.body) {
      const text = await response.text().catch(() => '')
      lastError.value = `HTTP ${response.status}: ${text}`
      // Do not keep this placeholder: buildHistory() would resend it as a model reply.
      const index = messages.value.indexOf(assistant)
      if (index >= 0) messages.value.splice(index, 1)
      return []
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    outer: for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      armIdleTimer()
      buffer += decoder.decode(value, { stream: true })
      let index = buffer.indexOf('\n\n')
      while (index >= 0) {
        const raw = buffer.slice(0, index).trim()
        buffer = buffer.slice(index + 2)
        index = buffer.indexOf('\n\n')
        if (!raw.startsWith('data:')) continue // SSE comments/heartbeats
        const data = raw.slice(5).trim()
        if (data === '[DONE]') break outer
        try {
          const chunk = JSON.parse(data) as {
            choices?: Array<{
              delta?: {
                content?: string
                tool_calls?: Array<{ id?: string; function?: { name?: string; arguments?: string } }>
              }
            }>
            usage?: Usage
            error?: { code?: string; message?: string }
          }
          if (chunk.error) {
            lastError.value = `${chunk.error.code ?? 'ERROR'}: ${chunk.error.message ?? ''}`
            continue
          }
          const delta = chunk.choices?.[0]?.delta
          if (delta && typeof delta.content === 'string') assistant.content += delta.content
          if (delta?.tool_calls) {
            for (const call of delta.tool_calls) {
              assistant.toolCalls?.push({
                id: call.id ?? `call_${(assistant.toolCalls?.length ?? 0) + 1}`,
                name: call.function?.name ?? '?',
                arguments: call.function?.arguments ?? '',
              })
            }
          }
          if (chunk.usage) usage.value = chunk.usage
        } catch {
          /* keep buffering partial events */
        }
      }
      await scrollToBottom()
    }
  } catch (error) {
    if ((error as Error).name !== 'AbortError') {
      lastError.value = (error as Error).message
    } else if (timedOut) {
      lastError.value = `超过 ${IDLE_TIMEOUT_MS / 1000} 秒没有收到新数据，已中止本次请求（可重试）`
    }
  } finally {
    clearIdleTimer()
    assistant.streaming = false
    streaming.value = false
    controller = null
    await scrollToBottom()
  }

  const toolCalls = assistant.toolCalls ?? []
  if (toolCalls.length > 0) {
    outgoing.push({
      role: 'assistant',
      content: assistant.content,
      tool_calls: toolCalls.map((call) => ({
        id: call.id,
        type: 'function' as const,
        function: { name: call.name, arguments: call.arguments },
      })),
    })
  }
  return toolCalls
}

async function send(): Promise<void> {
  const content = input.value.trim()
  if (!content || streaming.value) return
  if (appState.value?.gateway.status !== 'running') {
    fail('网关未运行，无法测试对话')
    return
  }

  input.value = ''
  lastError.value = null
  usage.value = null
  messages.value.push({ role: 'user', content })
  const outgoing = buildHistory()

  for (let round = 0; round <= MAX_TOOL_ROUNDS; round += 1) {
    const toolCalls = await runTurn(outgoing)
    if (toolCalls.length === 0) break
    if (round === MAX_TOOL_ROUNDS) {
      lastError.value =
        '模型连续请求工具调用，测试页已停止自动回填；请到「概览 → 清空会话」后重试，或改用 DSH（它会真正执行工具）。'
      break
    }
    // P2: a tool call must be answered, otherwise the conversation is wedged
    // until the 300s hold timeout. The test page cannot execute tools, so it
    // answers with an explicit placeholder and lets the model continue.
    for (const call of toolCalls) {
      messages.value.push({ role: 'tool', content: TOOL_STUB, toolCallId: call.id })
      outgoing.push({ role: 'tool', content: TOOL_STUB, tool_call_id: call.id })
    }
    notify('模型请求了工具调用：测试页已回填占位结果并继续（真实工具执行请用 DSH）')
  }
}

function stop(): void {
  controller?.abort()
  notify('已取消本次流式请求')
}

function reset(): void {
  controller?.abort()
  clearIdleTimer()
  messages.value = []
  usage.value = null
  lastError.value = null
}
</script>

<template>
  <div class="page">
    <n-card title="测试对话" size="small">
      <template #header-extra>
        <div class="row">
          <n-select
            v-model:value="model"
            :options="modelOptions"
            placeholder="默认模型"
            size="small"
            clearable
            style="width: 260px"
          />
          <n-button size="small" quaternary :disabled="streaming" @click="reset">清空</n-button>
        </div>
      </template>

      <n-alert v-if="appState?.gateway.status !== 'running'" type="warning" :bordered="false">
        网关未运行：先到「概览」启动网关。
      </n-alert>

      <div ref="scrollRef" class="chat-scroll">
        <div v-if="messages.length === 0" class="muted" style="padding: 12px">
          发一条消息试试。mock 模式下会返回可断言的确定性文本（MOCK&lt;roles&gt;:&lt;hash&gt;）。
        </div>
        <div v-for="(message, index) in messages" :key="index" class="bubble" :class="message.role">
          <div class="who">
            {{ message.role === 'user' ? '你' : message.role === 'tool' ? '工具结果（占位）' : 'Cursor' }}
            <n-tag v-if="message.streaming" size="tiny" type="info" style="margin-left: 6px">流式输出中</n-tag>
          </div>
          <div>{{ message.content || (message.streaming ? '…' : '') }}</div>
          <div v-for="call in message.toolCalls" :key="call.id" class="toolcall">
            tool_call {{ call.name }} {{ call.arguments }}
          </div>
        </div>
      </div>

      <div class="row" style="margin-top: 10px; align-items: flex-end">
        <n-input
          v-model:value="input"
          type="textarea"
          :autosize="{ minRows: 1, maxRows: 5 }"
          placeholder="输入消息，Enter 发送（Shift+Enter 换行）"
          style="flex: 1"
          @keydown.enter.exact.prevent="canSend && send()"
        />
        <n-button type="primary" size="small" :loading="streaming" :disabled="!canSend" @click="send">发送</n-button>
        <n-button size="small" quaternary :disabled="!streaming" @click="stop">停止</n-button>
      </div>

      <div class="row" style="margin-top: 8px">
        <span class="muted">
          请求直达网关的 /v1/chat/completions（不经过主进程），与 DeepSeek Harness 走的是同一条链路；
          连续 {{ IDLE_TIMEOUT_MS / 1000 }} 秒无数据会自动中止。
        </span>
      </div>

      <n-alert v-if="lastError" type="error" :bordered="false" style="margin-top: 8px">{{ lastError }}</n-alert>
      <div v-if="usage" class="muted" style="margin-top: 8px">
        tokens: prompt {{ usage.prompt_tokens }} / completion {{ usage.completion_tokens }} / total
        {{ usage.total_tokens }}
      </div>
      <n-alert type="info" :bordered="false" style="margin-top: 10px">
        {{ appState?.notes.sessionPersistence }}
      </n-alert>
    </n-card>
  </div>
</template>
