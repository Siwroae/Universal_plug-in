import type { ChatMessage, ModelInfo } from '../shared/protocol.js'
import {
  type AgentBackend,
  type BackendRunRequest,
  type BackendUsage,
  type RunEvent,
  lastUserText,
  normalizeContent,
  sha256,
} from './backend.js'
import { GatewayError } from './errors.js'
import type { Logger } from './log.js'

export const MOCK_MODELS: ModelInfo[] = [
  {
    id: 'cursor-composer-2',
    object: 'model',
    created: 0,
    owned_by: 'cursor',
    display_name: 'Composer 2 (mock)',
    description: 'Deterministic mock model used when CURSOR_BRIDGE_MOCK=1',
    aliases: ['composer-2'],
  },
  {
    id: 'cursor-auto',
    object: 'model',
    created: 0,
    owned_by: 'cursor',
    display_name: 'Auto (mock)',
    description: 'Deterministic mock model used when CURSOR_BRIDGE_MOCK=1',
    aliases: ['auto'],
  },
]

export const MOCK_TOOL_ID = 'call_mock_1'
export const MOCK_TOOL_ARGUMENTS = '{"path":"/tmp/x"}'

export interface MockBackendOptions {
  logger: Logger
  /** `CURSOR_BRIDGE_MOCK_TOOL_CALLS=1` forces one tool call for any tools[] request. */
  forceToolCalls?: boolean
  /** Silence before a `TRIGGER_TIMEOUT` request fails. */
  timeoutMs?: number
  /** Delay between SSE-visible text chunks (keeps the UI streaming feel). */
  chunkDelayMs?: number
}

/**
 * Deterministic backend used by `CURSOR_BRIDGE_MOCK=1`.
 *
 * Contract (asserted by `test/gateway.test.mjs`):
 *  - text = `MOCK<roleSeq>:<sha256(lastUserMessage)[0..8]>`
 *  - roleSeq = concatenated message roles (`systemuser`, `userassistantuser`, …)
 *  - prompt_tokens = ceil(total message chars / 4)
 *  - completion_tokens = ceil(content chars / 4)
 *  - triggers: TRIGGER_429 / TRIGGER_500 / TRIGGER_TIMEOUT / TRIGGER_TOOL_CALL
 *
 * It never reads `CURSOR_API_KEY` and never performs network I/O.
 */
export class MockBackend implements AgentBackend {
  readonly mode = 'mock' as const
  readonly supportsTools = true

  private readonly logger: Logger
  private readonly forceToolCalls: boolean
  private readonly timeoutMs: number
  private readonly chunkDelayMs: number
  private readonly sessions = new Map<string, number>()
  /** Sessions with an in-flight run — mirrors CursorBackend's SESSION_BUSY (M2). */
  private readonly busy = new Set<string>()

  constructor(options: MockBackendOptions) {
    this.logger = options.logger
    this.forceToolCalls = options.forceToolCalls ?? false
    this.timeoutMs = options.timeoutMs ?? 30_000
    this.chunkDelayMs = options.chunkDelayMs ?? 0
  }

  async listModels(): Promise<ModelInfo[]> {
    return MOCK_MODELS.map((model) => ({ ...model }))
  }

  sessionCount(): number {
    return this.sessions.size
  }

  async clearSessions(): Promise<void> {
    this.sessions.clear()
    this.busy.clear()
  }

  async close(): Promise<void> {
    this.sessions.clear()
    this.busy.clear()
  }

  cancel(sessionKey: string): void {
    this.busy.delete(sessionKey)
  }

  async *run(request: BackendRunRequest): AsyncIterable<RunEvent> {
    if (this.busy.has(request.sessionKey)) {
      throw new GatewayError(
        'SESSION_BUSY',
        'this conversation already has an open stream',
        { hint: 'wait for the previous response to finish, or use a different session_id' },
      )
    }
    this.busy.add(request.sessionKey)
    this.sessions.set(request.sessionKey, Date.now())
    try {
      yield* this.runInner(request)
    } finally {
      this.busy.delete(request.sessionKey)
    }
  }

  private async *runInner(request: BackendRunRequest): AsyncIterable<RunEvent> {
    const lastUser = lastUserText(request.messages)
    const trigger = /TRIGGER_(429|500|TIMEOUT|TOOL_CALL|401)\b/.exec(lastUser)?.[1]
    this.logger.debug('mock', 'run start', {
      model: request.model,
      session: request.sessionKey,
      messages: request.messages.length,
      tools: request.tools.length,
      trigger: trigger ?? null,
    })

    if (trigger === '401') {
      throw new GatewayError('AUTH', 'mock: API key rejected by trigger')
    }
    if (trigger === '429') {
      throw new GatewayError('RATE_LIMIT', 'mock: rate limited by trigger', { retryAfterSeconds: 1 })
    }
    if (trigger === '500') {
      throw new GatewayError('SERVER', 'mock: injected server failure')
    }
    if (trigger === 'TIMEOUT') {
      yield { type: 'text', text: 'MOCK-timeout:' }
      await this.sleepUnlessAborted(this.timeoutMs, request.signal)
      throw new GatewayError('TIMEOUT', 'mock: injected timeout')
    }

    // A trailing tool result means the caller is continuing the conversation,
    // so answer with text instead of asking for another tool call.
    const lastMessage = request.messages[request.messages.length - 1]
    const trailIsToolResult = lastMessage?.role === 'tool'
    const wantsToolCall =
      request.tools.length > 0 &&
      !trailIsToolResult &&
      (this.forceToolCalls || trigger === 'TOOL_CALL')
    if (wantsToolCall) {
      const tool = request.tools[0]
      this.logger.debug('mock', 'emitting tool call', { tool: tool?.function.name })
      yield {
        type: 'tool_call',
        id: MOCK_TOOL_ID,
        name: tool?.function.name ?? 'unknown_tool',
        arguments: MOCK_TOOL_ARGUMENTS,
      }
      return
    }

    const content = mockContent(request.messages)
    for (const chunk of splitIntoChunks(content)) {
      if (request.signal.aborted) return
      yield { type: 'text', text: chunk }
      if (this.chunkDelayMs > 0) await this.sleepUnlessAborted(this.chunkDelayMs, request.signal)
    }
    yield { type: 'usage', usage: mockUsage(request.messages, content) }
  }

  private async sleepUnlessAborted(ms: number, signal: AbortSignal): Promise<void> {
    if (ms <= 0) return
    await new Promise<void>((resolve, reject) => {
      const timer = setTimeout(() => {
        signal.removeEventListener('abort', onAbort)
        resolve()
      }, ms)
      const onAbort = (): void => {
        clearTimeout(timer)
        reject(new GatewayError('TIMEOUT', 'mock: run aborted'))
      }
      if (signal.aborted) {
        clearTimeout(timer)
        resolve()
        return
      }
      signal.addEventListener('abort', onAbort, { once: true })
    }).catch((error: unknown) => {
      if (error instanceof GatewayError) return
      throw error
    })
  }
}

/** `MOCK<roleSeq>:<sha256(lastUserMessage)[0..8]>` — the documented formula. */
export function mockContent(messages: readonly ChatMessage[]): string {
  const roles = messages.map((message) => message.role).join('')
  const lastUser = lastUserText(messages)
  return `MOCK${roles}:${sha256(lastUser).slice(0, 8)}`
}

/** Deterministic usage: input = ceil(chars/4), output = ceil(content chars/4). */
export function mockUsage(messages: readonly ChatMessage[], content: string): BackendUsage {
  const promptChars = messages.reduce((total, message) => {
    const toolCalls = message.tool_calls?.reduce((sum, call) => sum + call.function.arguments.length, 0) ?? 0
    return total + normalizeContent(message.content).length + toolCalls
  }, 0)
  return {
    inputTokens: Math.ceil(promptChars / 4),
    outputTokens: Math.ceil(content.length / 4),
  }
}

function splitIntoChunks(content: string): string[] {
  if (content.length === 0) return []
  const parts = Math.min(4, Math.max(3, Math.ceil(content.length / 8)))
  const size = Math.ceil(content.length / parts)
  const chunks: string[] = []
  for (let index = 0; index < content.length; index += size) {
    chunks.push(content.slice(index, index + size))
  }
  return chunks
}
