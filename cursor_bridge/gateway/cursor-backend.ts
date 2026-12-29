import { randomUUID } from 'node:crypto'
import { mkdirSync } from 'node:fs'
import type { ChatMessage, ModelInfo, OpenAITool } from '../shared/protocol.js'
import {
  type AgentBackend,
  type BackendRunRequest,
  type RunEvent,
  normalizeContent,
  pendingMessages,
  systemText,
} from './backend.js'
import { GatewayError, toGatewayError } from './errors.js'
import { EventChannel } from './event-channel.js'
import type { Logger } from './log.js'

type Sdk = typeof import('@cursor/sdk')
type SdkAgent = Awaited<ReturnType<Sdk['Agent']['create']>>
type SdkRun = Awaited<ReturnType<SdkAgent['send']>>
type SdkSendOptions = NonNullable<Parameters<SdkAgent['send']>[1]>

interface PendingTool {
  callId: string
  name: string
  startedAt: number
  resolve: (content: string) => void
  reject: (error: Error) => void
  timer: ReturnType<typeof setTimeout> | null
  arguments: string
  /** True once an HTTP response has closed with this call in it. */
  delivered: boolean
}

interface Session {
  key: string
  agent: SdkAgent | null
  run: SdkRun | null
  channel: EventChannel
  /** OpenAI may ask for several tools in one turn; park them all. */
  pending: Map<string, PendingTool>
  /** Coalesce parallel execute() calls into one channel.end(). */
  holdFlushTimer: ReturnType<typeof setTimeout> | null
  model: string | null
  lastUsed: number
  closed: boolean
  /**
   * Bumped on every cancel/reset. An in-flight `send()` / `createAgent()` that
   * started under an older epoch must not adopt the returned run.
   */
  runEpoch: number
  /**
   * Tool-hold timeout fires after the HTTP turn already ended with
   * `finish_reason: "tool_calls"`. Stash the error so the next request can
   * surface it instead of silently attaching to a dead run.
   */
  parkedError: Error | null
}

export interface CursorBackendOptions {
  apiKey: string
  defaultModel: string
  /** Directory handed to Cursor local agents (kept away from the user's repos). */
  workspaceDir: string
  logger: Logger
  /** How long a tool call may stay unanswered before it fails (default 5 min). */
  toolHoldTimeoutMs?: number
  /**
   * How long to wait after the latest parallel tool call before closing the
   * HTTP response. The SDK often emits the rest of a batch a few hundred
   * milliseconds later; closing on a microtask splits them.
   */
  toolFlushDelayMs?: number
  maxSessions?: number
  /** Idle sessions are closed after this long (default 30 min). */
  sessionIdleMs?: number
  modelCacheTtlMs?: number
  /**
   * Test seam: load the SDK (defaults to `import('@cursor/sdk')`).
   *
   * Kept optional so the cancellation regression test (P1) can drive the real
   * session state machine with a deterministic fake agent instead of a live
   * Cursor backend.
   */
  sdkLoader?: () => Promise<Sdk>
}

/**
 * `@cursor/sdk` backed backend.
 *
 * A Cursor *agent* is reused per conversation (one agent per session key), so a
 * multi-turn chat does not cold-start the local runtime every message. Tool
 * calls are bridged in "hold" mode: the SDK waits on a promise while the HTTP
 * response reports `finish_reason: "tool_calls"`; the next request carrying the
 * `role: "tool"` message resolves that promise and the same run continues.
 */
export class CursorBackend implements AgentBackend {
  readonly mode = 'cursor' as const
  readonly supportsTools = true

  private readonly options: Required<Omit<CursorBackendOptions, 'sdkLoader'>> &
    Pick<CursorBackendOptions, 'sdkLoader'>
  private readonly logger: Logger
  private readonly sessions = new Map<string, Session>()
  private sdkPromise: Promise<Sdk> | null = null
  private modelCache: { at: number; models: ModelInfo[] } | null = null
  private sweeper: ReturnType<typeof setInterval> | null = null

  constructor(options: CursorBackendOptions) {
    this.logger = options.logger
    this.options = {
      toolHoldTimeoutMs: 300_000,
      toolFlushDelayMs: 400,
      maxSessions: 64,
      sessionIdleMs: 30 * 60_000,
      modelCacheTtlMs: 5 * 60_000,
      ...options,
    }
    mkdirSync(this.options.workspaceDir, { recursive: true })
    this.sweeper = setInterval(() => this.sweepIdleSessions(), 60_000)
    this.sweeper.unref?.()
  }

  private async sdk(): Promise<Sdk> {
    if (!this.sdkPromise) {
      const started = Date.now()
      const loader = this.options.sdkLoader ?? (() => import('@cursor/sdk'))
      this.sdkPromise = loader().then((module) => {
        this.logger.info('cursor', 'cursor sdk loaded', { ms: Date.now() - started })
        return module
      })
      this.sdkPromise.catch((error: unknown) => {
        this.sdkPromise = null
        this.logger.error('cursor', 'cursor sdk failed to load', error)
      })
    }
    return this.sdkPromise
  }

  async listModels(): Promise<ModelInfo[]> {
    const now = Date.now()
    if (this.modelCache && now - this.modelCache.at < this.options.modelCacheTtlMs) {
      return this.modelCache.models
    }
    const sdk = await this.sdk()
    try {
      const models = await sdk.Cursor.models.list({ apiKey: this.options.apiKey })
      const createdAt = Math.floor(now / 1000)
      const mapped: ModelInfo[] = models.map((model) => ({
        id: model.id,
        object: 'model' as const,
        created: createdAt,
        owned_by: 'cursor',
        display_name: model.displayName,
        description: model.description,
        aliases: model.aliases,
      }))
      if (mapped.length === 0) {
        throw new GatewayError('SERVER', 'Cursor returned an empty model list')
      }
      this.modelCache = { at: now, models: mapped }
      this.logger.info('cursor', 'models loaded', { count: mapped.length })
      return mapped
    } catch (error) {
      const gatewayError = toGatewayError(error)
      this.logger.error('cursor', 'models.list failed', { code: gatewayError.code, message: gatewayError.message })
      throw gatewayError
    }
  }

  sessionCount(): number {
    return this.sessions.size
  }

  async clearSessions(): Promise<void> {
    for (const key of Array.from(this.sessions.keys())) {
      await this.closeSession(key, 'sessions cleared')
    }
  }

  async close(): Promise<void> {
    if (this.sweeper) clearInterval(this.sweeper)
    this.sweeper = null
    await this.clearSessions()
  }

  cancel(sessionKey: string): void {
    const session = this.sessions.get(sessionKey)
    if (!session) return
    this.logger.debug('cursor', 'cancelling session', { session: sessionKey })
    this.resetSessionRun(session, 'client disconnected')
  }

  /**
   * Drop the active run, its pending tool calls and any buffered events.
   *
   * P1: `session.run` is cleared *before* `run.cancel()` resolves. Otherwise the
   * next request on the same conversation sees a non-null `run`, skips
   * `startRun()` and simply attaches to a channel that the old pump may still
   * feed — the aborted turn's text then shows up as the new turn's answer.
   *
   * `runEpoch` is bumped so an `await agent.send()` that is still in flight
   * cannot assign the cancelled run after it finally resolves.
   */
  private resetSessionRun(session: Session, reason: string): void {
    session.runEpoch += 1
    const run = session.run
    session.run = null
    session.parkedError = null
    const pending = Array.from(session.pending.values())
    session.pending.clear()
    this.clearHoldFlush(session)
    for (const held of pending) {
      if (held.timer) clearTimeout(held.timer)
      held.reject(new Error(`cursor-bridge: ${reason}`))
    }
    if (run) {
      void Promise.resolve(run.cancel()).catch(() => undefined)
    }
    session.channel.reset()
    if (run || pending.length > 0) {
      this.logger.info('cursor', 'run reset', { session: session.key, reason })
    }
  }

  async *run(request: BackendRunRequest): AsyncIterable<RunEvent> {
    const session = this.getSession(request.sessionKey)
    if (session.channel.isAttached) {
      throw new GatewayError(
        'SESSION_BUSY',
        'this conversation already has an open stream',
        { hint: 'wait for the previous response to finish, or use a different session_id' },
      )
    }

    // Attach the consumer first: the run pump may emit events as soon as a
    // held tool call is resolved.
    session.channel.startTurn()
    session.lastUsed = Date.now()
    try {
      if (session.parkedError) {
        const parked = session.parkedError
        session.parkedError = null
        session.channel.end(parked)
      } else if (session.pending.size > 0) {
        const resumed = this.resumeHeldTool(session, request.messages)
        if (session.pending.size > 0 && resumed) {
          // The client answered some of the batch and is waiting on this
          // stream. The SDK is still blocked on the rest. Close now and hand
          // those calls back; holding the stream deadlocks the session until
          // the 300s tool timeout.
          this.replyWithOutstandingTools(session)
        } else if (session.pending.size > 0) {
          const undelivered = Array.from(session.pending.values()).filter((held) => !held.delivered)
          if (undelivered.length > 0) {
            for (const held of undelivered) held.delivered = true
            session.channel.end()
          } else {
          // DeepSeek Harness answers some tools (get_goal) with a user
          // message, or puts the tool result before a trailing user turn.
          // Failing this request wedges the turn; drop the parked call and
          // answer the messages they actually sent.
          const tail = pendingMessages(request.messages)
          this.logger.info('cursor', 'tool result missing, continuing as a new turn', {
            session: session.key,
            roles: tail.map((message) => message.role).join(',') || '(empty)',
          })
          this.resetSessionRun(session, 'tool result missing')
          session.channel.reopen()
          await this.disposeAgent(session)
          await this.startRun(session, request)
          }
        }
      } else if (!session.run) {
        await this.startRun(session, request)
      }

      for await (const event of session.channel.iterate()) {
        yield event
      }
    } finally {
      session.channel.endTurn()
      session.lastUsed = Date.now()
    }
  }

  private getSession(key: string): Session {
    const existing = this.sessions.get(key)
    if (existing && !existing.closed) {
      existing.lastUsed = Date.now()
      return existing
    }
    const session: Session = {
      key,
      agent: null,
      run: null,
      channel: new EventChannel(),
      pending: new Map(),
      holdFlushTimer: null,
      model: null,
      lastUsed: Date.now(),
      closed: false,
      runEpoch: 0,
      parkedError: null,
    }
    this.sessions.set(key, session)
    this.logger.debug('cursor', 'session created', { session: key, sessions: this.sessions.size })
    this.sweepIdleSessions()
    return session
  }

  private async startRun(session: Session, request: BackendRunRequest): Promise<void> {
    const epoch = session.runEpoch
    const needsFreshAgent = !session.agent || session.model !== request.model
    let outgoing = this.outgoingText(request.messages, needsFreshAgent)
    if (!outgoing.trim()) {
      throw new GatewayError(
        'INVALID_REQUEST',
        'nothing new to send: the last message must be a user message',
      )
    }

    if (needsFreshAgent) {
      await this.createAgent(session, request.model)
      if (session.runEpoch !== epoch || session.closed) return
    }

    const customTools = this.buildCustomTools(request.tools, session, epoch)
    const sendOptions: SdkSendOptions = {
      model: { id: request.model },
      local: Object.keys(customTools).length > 0 ? { customTools } : {},
    }

    let run: SdkRun
    try {
      run = await session.agent!.send(outgoing, sendOptions)
    } catch (error) {
      if (session.runEpoch !== epoch || session.closed) return
      const busy = toGatewayError(error)
      if (busy.code === 'SESSION_BUSY') {
        // The agent was left wedged by an earlier cancelled run: rebuild it once
        // and replay the full history into the empty agent.
        this.logger.warn('cursor', 'agent busy, recreating', { session: session.key })
        await this.disposeAgent(session)
        if (session.runEpoch !== epoch || session.closed) return
        await this.createAgent(session, request.model)
        if (session.runEpoch !== epoch || session.closed) return
        outgoing = this.outgoingText(request.messages, true)
        run = await session.agent!.send(outgoing, sendOptions)
      } else {
        throw busy
      }
    }

    // Cancel landed while we awaited send()/createAgent(): drop this run so the
    // next turn cannot attach to it.
    if (session.runEpoch !== epoch || session.closed) {
      void Promise.resolve(run.cancel()).catch(() => undefined)
      this.logger.info('cursor', 'discarding run started after cancel', {
        session: session.key,
        runId: run.id,
      })
      return
    }

    session.run = run

    this.logger.info('cursor', 'run started', {
      session: session.key,
      model: request.model,
      tools: request.tools.length,
      chars: outgoing.length,
      runId: run.id,
    })
    void this.pump(session, run)
  }

  private async createAgent(session: Session, model: string): Promise<void> {
    const sdk = await this.sdk()
    await this.disposeAgent(session)
    try {
      session.agent = await sdk.Agent.create({
        model: { id: model },
        apiKey: this.options.apiKey,
        // Only MCP-backed custom tools: the Cursor agent sandbox gets no shell,
        // no file edits, no web access. This is a chat gateway, not an IDE.
        tools: ['mcp'],
        local: {
          cwd: this.options.workspaceDir,
          settingSources: [],
        },
      })
      session.model = model
    } catch (error) {
      throw toGatewayError(error)
    }
  }

  private async disposeAgent(session: Session): Promise<void> {
    const agent = session.agent
    session.agent = null
    session.model = null
    if (session.run) {
      const run = session.run
      session.run = null
      void Promise.resolve(run.cancel()).catch(() => undefined)
    }
    const pending = Array.from(session.pending.values())
    session.pending.clear()
    this.clearHoldFlush(session)
    for (const held of pending) {
      if (held.timer) clearTimeout(held.timer)
      held.reject(new Error('cursor-bridge: session reset'))
    }
    if (agent) {
      try {
        agent.close()
      } catch (error) {
        this.logger.warn('cursor', 'agent close failed', error)
      }
    }
  }

  /**
   * Text handed to `agent.send()`.
   *
   * A fresh agent (new session, model switch, or SESSION_BUSY rebuild) gets the
   * full conversation: system prompt plus every user / assistant / tool turn.
   * Follow-up turns on a live agent only send what the client appended since
   * the last assistant message, because the agent already owns earlier history.
   */
  private outgoingText(messages: readonly ChatMessage[], freshAgent: boolean): string {
    if (freshAgent) {
      const parts: string[] = []
      const system = systemText(messages)
      if (system) parts.push(system, '---')
      for (const message of messages) {
        if (message.role === 'system' || message.role === 'developer') continue
        if (message.role === 'user') {
          parts.push(normalizeContent(message.content))
        } else if (message.role === 'assistant') {
          const text = normalizeContent(message.content)
          if (text) parts.push(`[assistant]\n${text}`)
        } else if (message.role === 'tool') {
          parts.push(
            `[tool result${message.tool_call_id ? ` ${message.tool_call_id}` : ''}]\n${normalizeContent(message.content)}`,
          )
        }
      }
      return parts.join('\n\n')
    }

    const fresh = pendingMessages(messages)
    const parts: string[] = []
    for (const message of fresh) {
      if (message.role === 'user') {
        parts.push(normalizeContent(message.content))
      } else if (message.role === 'tool') {
        parts.push(
          `[tool result${message.tool_call_id ? ` ${message.tool_call_id}` : ''}]\n${normalizeContent(message.content)}`,
        )
      }
    }
    return parts.join('\n\n')
  }

  private buildCustomTools(
    tools: readonly OpenAITool[],
    session: Session,
    boundEpoch: number,
  ): Record<string, import('@cursor/sdk').SDKCustomTool> {
    const customTools: Record<string, import('@cursor/sdk').SDKCustomTool> = {}
    for (const tool of tools) {
      const name = tool.function.name
      customTools[name] = {
        description: tool.function.description ?? `Tool \`${name}\``,
        inputSchema: (tool.function.parameters ?? { type: 'object', properties: {} }) as Record<
          string,
          import('@cursor/sdk').SDKJsonValue
        >,
        execute: (args, context) => {
          if (session.runEpoch !== boundEpoch) {
            return Promise.reject(new Error('cursor-bridge: tool call belongs to a superseded run'))
          }
          const aligned = alignToolArguments(args ?? {}, tool.function.parameters)
          if (JSON.stringify(aligned) !== JSON.stringify(args ?? {})) {
            this.logger.info('cursor', 'aligned tool arguments to schema', { tool: name })
          }
          return this.holdToolCall(session, name, aligned, context?.toolCallId, boundEpoch)
        },
      }
    }
    return customTools
  }

  /**
   * Park the model until the caller returns a tool result.
   *
   * Several tools may be parked in one turn (OpenAI parallel tool calls). Their
   * `tool_call` events are flushed together on a microtask so the HTTP response
   * ends once with every call listed.
   */
  private holdToolCall(
    session: Session,
    name: string,
    args: Record<string, unknown>,
    toolCallId: string | undefined,
    boundEpoch: number,
  ): Promise<string> {
    if (session.runEpoch !== boundEpoch) {
      return Promise.reject(new Error('cursor-bridge: tool call belongs to a superseded run'))
    }
    const callId =
      toolCallId && toolCallId.length > 0
        ? toolCallId
        : `call_${randomUUID().replace(/-/g, '').slice(0, 24)}`
    if (session.pending.has(callId)) {
      return Promise.reject(new Error(`cursor-bridge: tool call ${callId} is already waiting`))
    }

    return new Promise<string>((resolve, reject) => {
      const timer = setTimeout(() => {
        if (!session.pending.has(callId)) return
        const error = new GatewayError(
          'TIMEOUT',
          `tool call \`${name}\` was not answered within ${Math.round(this.options.toolHoldTimeoutMs / 1000)}s`,
        )
        this.logger.error('cursor', 'tool hold timeout', { session: session.key, tool: name, callId })
        const heldCalls = Array.from(session.pending.values())
        session.pending.clear()
        this.clearHoldFlush(session)
        for (const held of heldCalls) {
          if (held.timer) clearTimeout(held.timer)
          if (held.callId === callId) continue
          held.reject(error)
        }
        reject(error)
        // The HTTP turn that reported tool_calls is already gone. Cancel the
        // orphaned run and park the error for the next request.
        session.parkedError = error
        const run = session.run
        session.run = null
        session.runEpoch += 1
        if (run) void Promise.resolve(run.cancel()).catch(() => undefined)
        session.channel.end(error)
      }, this.options.toolHoldTimeoutMs)
      timer.unref?.()

      if (session.runEpoch !== boundEpoch) {
        clearTimeout(timer)
        reject(new Error('cursor-bridge: tool call belongs to a superseded run'))
        return
      }

      session.pending.set(callId, {
        callId,
        name,
        startedAt: Date.now(),
        resolve: (content: string) => {
          if (session.pending.get(callId)?.callId === callId) session.pending.delete(callId)
          clearTimeout(timer)
          resolve(content)
        },
        reject: (error: Error) => {
          if (session.pending.get(callId)?.callId === callId) session.pending.delete(callId)
          clearTimeout(timer)
          reject(error)
        },
        timer,
        arguments: JSON.stringify(args ?? {}),
        delivered: false,
      })

      this.logger.info('cursor', 'tool call parked', { session: session.key, tool: name, callId })
      session.channel.push({
        type: 'tool_call',
        id: callId,
        name,
        arguments: JSON.stringify(args ?? {}),
      })
      this.scheduleHoldFlush(session)
    })
  }

  /** Wait briefly so a parallel batch can share one HTTP response. */
  private scheduleHoldFlush(session: Session): void {
    this.clearHoldFlush(session)
    session.holdFlushTimer = setTimeout(() => {
      session.holdFlushTimer = null
      if (session.pending.size === 0 || !session.channel.isAttached) return
      for (const held of session.pending.values()) held.delivered = true
      session.channel.end()
    }, this.options.toolFlushDelayMs)
    session.holdFlushTimer.unref?.()
  }

  private clearHoldFlush(session: Session): void {
    if (!session.holdFlushTimer) return
    clearTimeout(session.holdFlushTimer)
    session.holdFlushTimer = null
  }

  /**
   * Put every still-unanswered tool call on this response and finish it.
   * Calls already sitting in the channel queue are not pushed again.
   */
  private replyWithOutstandingTools(session: Session): void {
    this.clearHoldFlush(session)
    for (const held of session.pending.values()) {
      if (held.delivered) {
        session.channel.push({
          type: 'tool_call',
          id: held.callId,
          name: held.name,
          arguments: held.arguments,
        })
      }
      held.delivered = true
    }
    session.channel.end()
  }

  /**
   * Resume the parked SDK tool call.
   *
   * Returns false when this request has no tool result. The caller drops the
   * parked run and answers the request as a new turn instead of failing it.
   */
  private resumeHeldTool(session: Session, messages: readonly ChatMessage[]): boolean {
    if (session.pending.size === 0) return false
    const allowFallback = session.pending.size === 1
    let resumed = 0
    for (const pending of Array.from(session.pending.values())) {
      const toolMessage = toolResultMessage(messages, pending.callId, allowFallback)
      if (!toolMessage) continue
      if (toolMessage.tool_call_id && !toolIdsMatch(toolMessage.tool_call_id, pending.callId)) {
        this.logger.warn('cursor', 'tool_call_id mismatch, accepting anyway', {
          expected: pending.callId,
          received: toolMessage.tool_call_id,
        })
      }
      const content = normalizeContent(toolMessage.content)
      this.logger.info('cursor', 'tool result received', {
        session: session.key,
        tool: pending.name,
        chars: content.length,
        ms: Date.now() - pending.startedAt,
      })
      pending.resolve(content)
      resumed += 1
    }
    return resumed > 0
  }

  private async pump(session: Session, run: SdkRun): Promise<void> {
    let usage: { inputTokens: number; outputTokens: number } | null = null
    let sawText = false
    try {
      for await (const message of run.stream()) {
        // P1: a run that was cancelled or superseded must not leak events into
        // the next turn's channel.
        if (session.closed || session.run !== run) break
        switch (message.type) {
          case 'assistant': {
            for (const block of message.message.content) {
              if (block.type === 'text' && block.text) {
                sawText = true
                session.channel.push({ type: 'text', text: block.text })
              }
            }
            break
          }
          case 'usage': {
            usage = {
              inputTokens: message.usage.inputTokens,
              outputTokens: message.usage.outputTokens,
            }
            break
          }
          case 'status': {
            if (message.status === 'ERROR') {
              throw new Error(message.message ?? 'Cursor run reported ERROR')
            }
            break
          }
          case 'tool_call': {
            this.logger.debug('cursor', 'sdk tool_call event', {
              session: session.key,
              name: message.name,
              status: message.status,
            })
            break
          }
          default:
            break
        }
      }
      if (session.run !== run) {
        // Superseded by cancel()/reset: drop the tail instead of ending the
        // channel that a newer turn may already own.
        this.logger.debug('cursor', 'dropping tail of superseded run', {
          session: session.key,
          runId: run.id,
        })
        return
      }
      if (usage) session.channel.push({ type: 'usage', usage })
      session.channel.end()
      this.logger.info('cursor', 'run finished', {
        session: session.key,
        runId: run.id,
        text: sawText,
        usage,
      })
    } catch (error) {
      if (session.run !== run) {
        this.logger.debug('cursor', 'ignoring error from superseded run', {
          session: session.key,
          runId: run.id,
        })
        return
      }
      const gatewayError = toGatewayError(error)
      this.logger.error('cursor', 'run failed', {
        session: session.key,
        code: gatewayError.code,
        message: gatewayError.message,
      })
      session.channel.end(gatewayError)
    } finally {
      if (session.run === run) session.run = null
      session.lastUsed = Date.now()
    }
  }

  private sweepIdleSessions(): void {
    const now = Date.now()
    const idle = Array.from(this.sessions.values())
      .filter((session) => !session.channel.isAttached && session.lastUsed + this.options.sessionIdleMs < now)
      .map((session) => session.key)
    for (const key of idle) void this.closeSession(key, 'idle timeout')

    if (this.sessions.size > this.options.maxSessions) {
      const candidates = Array.from(this.sessions.values())
        .filter((session) => !session.channel.isAttached)
        .sort((a, b) => a.lastUsed - b.lastUsed)
      const overflow = this.sessions.size - this.options.maxSessions
      for (const session of candidates.slice(0, overflow)) {
        void this.closeSession(session.key, 'session limit')
      }
    }
  }

  private async closeSession(key: string, reason: string): Promise<void> {
    const session = this.sessions.get(key)
    if (!session) return
    session.closed = true
    this.sessions.delete(key)
    this.logger.debug('cursor', 'session closed', { session: key, reason })
    try {
      await this.disposeAgent(session)
    } finally {
      session.channel.reset()
    }
  }
}

/**
 * Tool result for a parked call.
 *
 * Clients resend the whole history. The result is the `role:"tool"` message
 * after the last assistant turn. It is not always the final message: DeepSeek
 * Harness sometimes appends a user turn after the result.
 */
function toolResultMessage(
  messages: readonly ChatMessage[],
  callId: string,
  allowFallback = true,
): ChatMessage | undefined {
  const tools = pendingMessages(messages).filter((message) => message.role === 'tool')
  if (tools.length === 0) return undefined
  for (let index = tools.length - 1; index >= 0; index -= 1) {
    const toolCallId = tools[index]?.tool_call_id
    if (toolCallId && toolIdsMatch(toolCallId, callId)) return tools[index]
  }
  // Only one parked call: tolerate clients that omit or rewrite tool_call_id.
  // With several parked calls, a mismatched id must not steal another result.
  return allowFallback ? tools[tools.length - 1] : undefined
}

/**
 * Cursor often fills DeepSeek's question tool with `prompt`. The tool schema
 * requires `question`, and DeepSeek rejects the call before it can ask the user.
 * Rename only when the schema declares the target field and not the source.
 */
const UNDECLARED_FIELD_ALIASES: Record<string, string> = {
  prompt: 'question',
}

function alignToolArguments(
  args: Record<string, unknown>,
  schema: Record<string, unknown> | undefined,
): Record<string, unknown> {
  const aligned = alignToSchema(args, schema)
  if (aligned && typeof aligned === 'object' && !Array.isArray(aligned)) {
    return aligned as Record<string, unknown>
  }
  return args
}

function alignToSchema(value: unknown, schema: unknown): unknown {
  if (!schema || typeof schema !== 'object' || value == null) return value
  const node = schema as Record<string, unknown>
  if (Array.isArray(value)) {
    const itemSchema = node.items
    if (!itemSchema || typeof itemSchema !== 'object') return value
    return value.map((item) => alignToSchema(item, itemSchema))
  }
  if (typeof value !== 'object') return value

  const properties =
    node.properties && typeof node.properties === 'object'
      ? (node.properties as Record<string, unknown>)
      : {}
  const required = new Set(
    Array.isArray(node.required)
      ? node.required.filter((item): item is string => typeof item === 'string')
      : [],
  )
  const out: Record<string, unknown> = { ...(value as Record<string, unknown>) }
  for (const key of Object.keys(out)) {
    if (Object.prototype.hasOwnProperty.call(properties, key)) continue
    const alias = UNDECLARED_FIELD_ALIASES[key]
    if (!alias) continue
    if (!Object.prototype.hasOwnProperty.call(properties, alias) && !required.has(alias)) continue
    if (out[alias] === undefined) out[alias] = out[key]
    delete out[key]
  }
  for (const key of Object.keys(properties)) {
    if (out[key] !== undefined) out[key] = alignToSchema(out[key], properties[key])
  }
  return out
}

function toolIdsMatch(received: string, expected: string): boolean {
  if (received === expected) return true
  const fold = (value: string): string => value.replace(/[\r\n]+/g, '')
  if (fold(received) === fold(expected)) return true
  return expected
    .split(/[\r\n]+/)
    .map((part) => part.trim())
    .filter(Boolean)
    .some((part) => part === received || part === fold(received))
}
