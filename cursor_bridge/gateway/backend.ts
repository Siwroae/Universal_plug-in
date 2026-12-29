import { createHash } from 'node:crypto'
import type { BackendMode, ChatMessage, ModelInfo, OpenAITool } from '../shared/protocol.js'
import { GatewayError } from './errors.js'

/** Usage in Cursor's own vocabulary; the HTTP layer converts to OpenAI usage. */
export interface BackendUsage {
  inputTokens: number
  outputTokens: number
}

export type RunEvent =
  | { type: 'text'; text: string }
  | { type: 'tool_call'; id: string; name: string; arguments: string }
  | { type: 'usage'; usage: BackendUsage }

export interface BackendRunRequest {
  /** Stable conversation key (see `sessionKeyFor`). */
  sessionKey: string
  /** Full OpenAI message list exactly as the caller sent it. */
  messages: ChatMessage[]
  /** Resolved model id (never empty). */
  model: string
  /** OpenAI function tools that must be bridged to Cursor custom tools. */
  tools: OpenAITool[]
  /** Aborted when the HTTP client goes away. */
  signal: AbortSignal
}

/**
 * The one interface both backends implement.
 *
 * `MockBackend` is deterministic and never touches the network; `CursorBackend`
 * wraps `@cursor/sdk`. The HTTP layer knows nothing about either.
 */
export interface AgentBackend {
  readonly mode: BackendMode
  /** Whether the backend can bridge OpenAI function tools to the model. */
  readonly supportsTools: boolean
  listModels(): Promise<ModelInfo[]>
  run(request: BackendRunRequest): AsyncIterable<RunEvent>
  /** Cancel whatever run is active for a session (client disconnect / stop). */
  cancel(sessionKey: string): void
  sessionCount(): number
  clearSessions(): Promise<void>
  close(): Promise<void>
}

export function normalizeContent(content: ChatMessage['content']): string {
  if (typeof content === 'string') return content
  if (Array.isArray(content)) {
    return content
      .map((part) => (part && typeof part.text === 'string' ? part.text : ''))
      .filter(Boolean)
      .join('\n')
  }
  return ''
}

export function lastUserText(messages: readonly ChatMessage[]): string {
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const message = messages[i]
    if (message && message.role === 'user') return normalizeContent(message.content)
  }
  return ''
}

export function systemText(messages: readonly ChatMessage[]): string {
  return messages
    .filter((m) => m.role === 'system' || m.role === 'developer')
    .map((m) => normalizeContent(m.content))
    .filter(Boolean)
    .join('\n\n')
}

export function lastMessage(messages: readonly ChatMessage[]): ChatMessage | undefined {
  return messages[messages.length - 1]
}

/**
 * Messages appended since the previous assistant turn.
 *
 * Clients resend the whole history on every call, so the trailing slice after
 * the last assistant message is exactly what has not been handed to the agent
 * yet. This keeps session reuse stateless on the gateway side and tolerant of
 * clients that rewrite older history.
 */
export function pendingMessages(messages: readonly ChatMessage[]): ChatMessage[] {
  let lastAssistant = -1
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (messages[i]?.role === 'assistant') {
      lastAssistant = i
      break
    }
  }
  return messages.slice(lastAssistant + 1)
}

/**
 * Session key resolution, in priority order:
 *   1. `x-cursor-bridge-session-id` header (passed in via `hint`)
 *   2. body `session_id`
 *   3. `metadata.session_id` / `metadata.conversation_id`
 *   4. hash of the conversation opening (model + first two messages)
 *
 * Rule 4 is what makes multi-turn chat work without any client support: the
 * opening messages never change, so every later turn hashes to the same key.
 */
export function sessionKeyFor(input: {
  model: string
  messages: readonly ChatMessage[]
  hint?: string | null
}): string {
  const hint = (input.hint ?? '').trim()
  if (hint) return `hint:${sha256(hint).slice(0, 32)}`

  const opening = input.messages.slice(0, 2).map((m) => `${m.role}:${normalizeContent(m.content)}`)
  return `hist:${sha256(`${input.model}\n${opening.join('\u0000')}`).slice(0, 32)}`
}

export function sha256(value: string): string {
  return createHash('sha256').update(value, 'utf8').digest('hex')
}

export function assertHasMessages(messages: unknown): asserts messages is ChatMessage[] {
  if (!Array.isArray(messages) || messages.length === 0) {
    throw new GatewayError('INVALID_REQUEST', '`messages` must be a non-empty array')
  }
  for (const message of messages) {
    if (!message || typeof message !== 'object' || typeof (message as ChatMessage).role !== 'string') {
      throw new GatewayError('INVALID_REQUEST', 'every message needs a `role`')
    }
  }
}

export function validateTools(tools: unknown): OpenAITool[] {
  if (tools === undefined || tools === null) return []
  if (!Array.isArray(tools)) throw new GatewayError('INVALID_REQUEST', '`tools` must be an array')
  const out: OpenAITool[] = []
  for (const tool of tools) {
    const fn = (tool as OpenAITool | undefined)?.function
    if (!fn || typeof fn.name !== 'string' || !fn.name) {
      throw new GatewayError('INVALID_REQUEST', 'every tool needs `function.name`')
    }
    out.push({
      type: 'function',
      function: {
        name: fn.name,
        description: typeof fn.description === 'string' ? fn.description : undefined,
        parameters:
          fn.parameters && typeof fn.parameters === 'object'
            ? (fn.parameters as Record<string, unknown>)
            : { type: 'object', properties: {} },
      },
    })
  }
  return out
}
