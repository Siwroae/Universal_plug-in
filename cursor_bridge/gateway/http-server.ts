import { randomUUID } from 'node:crypto'
import { createServer, type IncomingMessage, type Server, type ServerResponse } from 'node:http'
import type {
  ChatCompletionRequest,
  ChatMessage,
  ChatToolCall,
  GatewayStats,
  ModelInfo,
  Usage,
} from '../shared/protocol.js'
import {
  type AgentBackend,
  type BackendRunRequest,
  assertHasMessages,
  normalizeContent,
  sessionKeyFor,
  sha256,
  validateTools,
} from './backend.js'
import { GatewayError, toGatewayError } from './errors.js'
import type { Logger } from './log.js'

const SSE_HEADERS: Record<string, string> = {
  'Content-Type': 'text/event-stream; charset=utf-8',
  'Cache-Control': 'no-cache, no-transform',
  Connection: 'keep-alive',
  'X-Accel-Buffering': 'no',
}

/** Endpoints we knowingly do not implement; a 501 with a hint beats a 404. */
const UNSUPPORTED_PATHS = new Map<string, string>([
  ['/v1/embeddings', 'embeddings are not supported: Cursor models only generate chat completions'],
  ['/v1/completions', 'legacy completions are not supported: use /v1/chat/completions'],
  ['/v1/responses', 'the Responses API is not supported: use /v1/chat/completions'],
  ['/v1/images/generations', 'image generation is not exposed by this gateway'],
  ['/v1/audio/transcriptions', 'audio transcription is not exposed by this gateway'],
  ['/v1/audio/speech', 'text to speech is not exposed by this gateway'],
  ['/v1/moderations', 'moderation is not exposed by this gateway'],
  ['/v1/files', 'file storage is not exposed by this gateway'],
  ['/v1/batches', 'batch jobs are not exposed by this gateway'],
])

export interface GatewayServerOptions {
  backend: AgentBackend
  defaultModel: string
  version: string
  host?: string
  /**
   * Local bearer token required by every `/v1/*` call (S1).
   *
   * The desktop shell always generates one; when it is missing the gateway
   * refuses `/v1/*` unless `allowAnonymous` is set explicitly (tests/dev only).
   */
  apiToken?: string | null
  controlToken?: string | null
  /** Escape hatch for tests and local experiments — never for the desktop app. */
  allowAnonymous?: boolean
  /** False when the real backend has no API key yet. */
  apiKeyPresent: boolean
  logger: Logger
  maxBodyBytes?: number
  /**
   * Global ceiling on simultaneous chat runs (P9). Extra requests get 429.
   * Defaults to 4; set 0/Infinity to disable (tests that need unbounded fan-out).
   */
  maxConcurrentRuns?: number
}

/** Default global concurrency cap (P9). */
export const DEFAULT_MAX_CONCURRENT_RUNS = 4

/**
 * Sampling and length fields clients send on every call. Cursor decides them,
 * so they are dropped instead of failing the request.
 */
const IGNORED_CHAT_PARAMS = [
  'max_tokens',
  'max_completion_tokens',
  'temperature',
  'top_p',
  'top_k',
  'presence_penalty',
  'frequency_penalty',
  'logit_bias',
  'seed',
  'stop',
  'response_format',
  'logprobs',
  'top_logprobs',
] as const

export interface GatewayServerHandle {
  readonly server: Server
  readonly stats: GatewayStats
  /** True once the HTTP listener is bound. */
  readonly listening: boolean
  readonly port: number
  readonly host: string
  /** Bind to `preferred`, falling back to the next free ports (0 = any). */
  listen(preferred: number): Promise<{ port: number; host: string }>
  close(): Promise<void>
}

export function createGatewayServer(options: GatewayServerOptions): GatewayServerHandle {
  return new GatewayHttpServer(options)
}

class GatewayHttpServer implements GatewayServerHandle {
  readonly server: Server
  readonly stats: GatewayStats = {
    requests: 0,
    errors: 0,
    activeRuns: 0,
    peakActiveRuns: 0,
    cancelledRuns: 0,
    toolCalls: 0,
    sessions: 0,
    lastError: null,
  }

  private readonly backend: AgentBackend
  private defaultModel: string
  private readonly version: string
  readonly host: string
  private readonly apiToken: string | null
  private readonly allowAnonymous: boolean
  private readonly controlToken: string | null
  private readonly apiKeyPresent: boolean
  private readonly logger: Logger
  private readonly maxBodyBytes: number
  private readonly maxConcurrentRuns: number
  private readonly startedAt = Date.now()
  private readonly sockets = new Set<import('node:net').Socket>()
  private boundPort = 0
  private modelCache: { at: number; models: ModelInfo[] } | null = null
  private closing = false

  constructor(options: GatewayServerOptions) {
    this.backend = options.backend
    this.defaultModel = options.defaultModel
    this.version = options.version
    this.host = options.host ?? '127.0.0.1'
    this.apiToken = options.apiToken ?? null
    this.allowAnonymous = options.allowAnonymous === true
    this.controlToken = options.controlToken ?? null
    this.apiKeyPresent = options.apiKeyPresent
    this.logger = options.logger
    this.maxBodyBytes = options.maxBodyBytes ?? 32 * 1024 * 1024
    const rawMax = options.maxConcurrentRuns
    this.maxConcurrentRuns =
      rawMax === undefined
        ? DEFAULT_MAX_CONCURRENT_RUNS
        : rawMax <= 0 || !Number.isFinite(rawMax)
          ? Number.POSITIVE_INFINITY
          : Math.floor(rawMax)
    this.server = createServer((req, res) => {
      this.handle(req, res).catch((error: unknown) => {
        const gatewayError = toGatewayError(error)
        this.recordError(gatewayError)
        this.logGatewayFailure('unhandled request error', gatewayError)
        this.sendError(res, gatewayError)
      })
    })
    this.server.on('connection', (socket) => {
      this.sockets.add(socket)
      socket.on('close', () => this.sockets.delete(socket))
    })
  }

  get listening(): boolean {
    return this.boundPort > 0
  }

  get port(): number {
    return this.boundPort
  }

  async listen(preferred: number): Promise<{ port: number; host: string }> {
    if (!isLoopback(this.host)) {
      throw new Error(`refusing to bind ${this.host}: only loopback addresses are allowed`)
    }
    const candidates = preferred > 0 ? [...range(preferred, preferred + 10), 0] : [0]
    let lastError: unknown = null
    for (const candidate of candidates) {
      try {
        const port = await this.listenOnce(candidate)
        this.boundPort = port
        this.logger.info('http', 'gateway listening', { host: this.host, port, preferred })
        return { port, host: this.host }
      } catch (error) {
        const code = (error as NodeJS.ErrnoException)?.code
        if (code === 'EADDRINUSE' || code === 'EACCES') {
          lastError = error
          this.logger.warn('http', 'port unavailable, trying next', { port: candidate, code })
          continue
        }
        throw error
      }
    }
    throw new Error(
      `could not bind any port near ${preferred}: ${(lastError as Error | undefined)?.message ?? 'unknown error'}`,
    )
  }

  private listenOnce(port: number): Promise<number> {
    return new Promise<number>((resolve, reject) => {
      const onError = (error: Error): void => {
        this.server.off('listening', onListening)
        reject(error)
      }
      const onListening = (): void => {
        this.server.off('error', onError)
        const address = this.server.address()
        if (address && typeof address === 'object') resolve(address.port)
        else resolve(port)
      }
      this.server.once('error', onError)
      this.server.once('listening', onListening)
      this.server.listen(port, this.host)
    })
  }

  async close(): Promise<void> {
    if (this.closing) return
    this.closing = true
    let graceTimer: NodeJS.Timeout | null = null
    await new Promise<void>((resolve) => {
      this.server.close(() => {
        if (graceTimer) clearTimeout(graceTimer)
        resolve()
      })
      for (const socket of this.sockets) socket.destroy()
      this.sockets.clear()
      graceTimer = setTimeout(resolve, 1500)
      graceTimer.unref?.()
    })
    this.boundPort = 0
    await this.backend.close()
    this.logger.info('http', 'gateway stopped')
  }

  // ---------------------------------------------------------------- routing

  private async handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
    const url = new URL(req.url ?? '/', `http://${this.host}`)
    const path = withV1Prefix(normalizePath(url.pathname))
    const origin = headerValue(req, 'origin')
    this.applyCors(req, res)
    this.syncSessionCount()

    if (req.method === 'OPTIONS') {
      this.handlePreflight(res, origin)
      return
    }
    // S1: no cross-origin browser page may reach the gateway, with or without
    // a token. Non-browser clients (DSH, curl) send no Origin at all.
    this.rejectForeignOrigin(origin)

    if (path === '/' || path === '/health' || path === '/healthz') {
      if (req.method !== 'GET' && req.method !== 'HEAD') {
        throw new GatewayError('NOT_FOUND', `${req.method} ${path} is not supported`)
      }
      // Health stays open: the local UI polls it and it exposes no secrets.
      this.respondJson(res, 200, this.healthPayload(), req.method === 'HEAD')
      return
    }

    if (path === '/v1/models' && (req.method === 'GET' || req.method === 'HEAD')) {
      this.requireApiToken(req)
      const models = await this.listModels()
      this.respondJson(res, 200, { object: 'list', data: models }, req.method === 'HEAD')
      return
    }

    if (path.startsWith('/v1/models/') && (req.method === 'GET' || req.method === 'HEAD')) {
      this.requireApiToken(req)
      const id = decodeURIComponent(path.slice('/v1/models/'.length))
      const models = await this.listModels()
      const model = models.find((entry) => entry.id === id)
      if (!model) {
        throw new GatewayError('NOT_FOUND', `model \`${id}\` does not exist`, { param: 'model' })
      }
      this.respondJson(res, 200, model, req.method === 'HEAD')
      return
    }

    if (path === '/v1/chat/completions') {
      if (req.method !== 'POST') {
        throw new GatewayError('NOT_FOUND', `${req.method} ${path} is not supported`)
      }
      this.requireApiToken(req)
      await this.handleChat(req, res)
      return
    }

    if (path === '/internal/shutdown' && req.method === 'POST') {
      this.requireControlToken(req)
      this.respondJson(res, 202, { ok: true })
      this.logger.info('http', 'shutdown requested by control endpoint')
      // Flush the 202, close the listener, then exit. process.exit() while
      // sockets are mid-close trips a libuv assertion on Windows, but staying
      // up leaves CursorBridge.exe locking the install directory.
      setTimeout(() => {
        void this.close()
          .catch((error: unknown) => this.logger.error('http', 'shutdown close failed', error))
          .finally(() => {
            process.exitCode = 0
            setTimeout(() => process.exit(0), 200)
          })
      }, 50)
      return
    }

    if (path === '/internal/sessions/clear' && req.method === 'POST') {
      this.requireControlToken(req)
      await this.backend.clearSessions()
      this.syncSessionCount()
      this.logger.info('http', 'sessions cleared')
      this.respondJson(res, 200, { ok: true, sessions: this.backend.sessionCount() })
      return
    }

    if (path === '/internal/config' && req.method === 'POST') {
      this.requireControlToken(req)
      const body = await readJson<{ defaultModel?: unknown }>(req, 64 * 1024)
      if (typeof body.defaultModel === 'string') {
        this.defaultModel = body.defaultModel
        this.logger.info('http', 'default model updated', { defaultModel: body.defaultModel })
      }
      this.respondJson(res, 200, { ok: true, defaultModel: this.defaultModel })
      return
    }

    const unsupported = UNSUPPORTED_PATHS.get(path)
    if (unsupported) {
      throw new GatewayError('NOT_SUPPORTED', unsupported)
    }

    throw new GatewayError('NOT_FOUND', `${req.method} ${path} is not supported`)
  }

  private healthPayload(): Record<string, unknown> {
    this.syncSessionCount()
    const degraded = !this.apiKeyPresent && this.backend.mode === 'cursor'
    return {
      status: degraded ? 'degraded' : 'ok',
      ...(degraded ? { reason: 'missing_api_key' } : {}),
      mode: this.backend.mode,
      version: this.version,
      uptimeSec: Math.round((Date.now() - this.startedAt) / 1000),
      host: this.host,
      port: this.boundPort,
      defaultModel: this.defaultModel,
      modelsCached: this.modelCache !== null,
      maxConcurrentRuns: Number.isFinite(this.maxConcurrentRuns)
        ? this.maxConcurrentRuns
        : null,
      stats: { ...this.stats },
    }
  }

  // ------------------------------------------------------------ chat handler

  private async handleChat(req: IncomingMessage, res: ServerResponse): Promise<void> {
    const body = await readJson<ChatCompletionRequest>(req, this.maxBodyBytes)
    assertHasMessages(body.messages)
    validateMessages(body.messages)
    ignoreChatParams(body, this.logger)
    const tools = validateTools(body.tools)
    if (body.n !== undefined && body.n !== 1) {
      throw new GatewayError('NOT_SUPPORTED', '`n` > 1 is not supported by Cursor Bridge', {
        param: 'n',
      })
    }
    if (body.tool_choice && typeof body.tool_choice === 'object') {
      throw new GatewayError(
        'NOT_SUPPORTED',
        'forcing a specific tool via `tool_choice` is not supported; send `tool_choice: "auto"`',
        { param: 'tool_choice' },
      )
    }
    if (body.tool_choice === 'required') {
      throw new GatewayError(
        'NOT_SUPPORTED',
        '`tool_choice: "required"` is not supported; send `tool_choice: "auto"`',
        { param: 'tool_choice' },
      )
    }
    if (tools.length > 0 && body.tool_choice === 'none') {
      // Honor `none` by dropping the bridge entirely.
      tools.length = 0
    }

    const model = this.resolveModel(body.model)
    await this.assertModelExists(body.model, model)

    const hint =
      headerValue(req, 'x-cursor-bridge-session-id') ??
      (typeof body.session_id === 'string' ? body.session_id : null) ??
      metadataValue(body, 'session_id') ??
      metadataValue(body, 'conversation_id')

    const sessionKey = sessionKeyFor({ model, messages: body.messages, hint })
    const includeUsage = Boolean(body.stream_options?.include_usage) || body.stream !== true

    // P9: reject before starting work so Cursor / mock is never oversubscribed.
    if (this.stats.activeRuns >= this.maxConcurrentRuns) {
      throw new GatewayError(
        'RATE_LIMIT',
        `too many concurrent runs (max ${this.maxConcurrentRuns})`,
        {
          retryAfterSeconds: 1,
          hint: 'wait for an in-flight request to finish, or send fewer parallel sessions',
        },
      )
    }

    const abortController = new AbortController()
    const request: BackendRunRequest = {
      sessionKey,
      messages: body.messages,
      model,
      tools,
      signal: abortController.signal,
    }

    this.stats.requests += 1
    this.stats.activeRuns += 1
    this.stats.peakActiveRuns = Math.max(this.stats.peakActiveRuns, this.stats.activeRuns)
    const started = Date.now()
    this.logger.info('http', 'chat completion', {
      stream: body.stream === true,
      model,
      messages: body.messages.length,
      tools: tools.length,
      session: sessionKey,
      requestId: randomUUID().slice(0, 8),
    })

    let clientGone = false
    const onClose = (): void => {
      if (res.writableEnded) return
      clientGone = true
      abortController.abort()
      this.backend.cancel(sessionKey)
      this.stats.cancelledRuns += 1
      stopTimers()
      this.logger.warn('http', 'client disconnected mid-run', { session: sessionKey })
    }
    res.on('close', onClose)

    const stream = body.stream === true
    const id = `chatcmpl-${randomUUID().replace(/-/g, '').slice(0, 24)}`
    const created = Math.floor(Date.now() / 1000)
    const toolCalls: ChatToolCall[] = []
    let text = ''
    let usage: Usage | null = null
    let headersSent = false

    const writeEvent = (payload: unknown): void => {
      if (res.writableEnded) return
      res.write(`data: ${JSON.stringify(payload)}\n\n`)
    }
    const writeChunk = (delta: Record<string, unknown>, finishReason: string | null = null): void => {
      writeEvent({
        id,
        object: 'chat.completion.chunk',
        created,
        model,
        choices: [{ index: 0, delta, finish_reason: finishReason }],
      })
    }
    let firstEventTimer: NodeJS.Timeout | null = null
    let heartbeatTimer: NodeJS.Timeout | null = null
    const stopTimers = (): void => {
      if (firstEventTimer) clearTimeout(firstEventTimer)
      if (heartbeatTimer) clearInterval(heartbeatTimer)
      firstEventTimer = null
      heartbeatTimer = null
    }
    const startHeartbeat = (): void => {
      if (heartbeatTimer || !stream) return
      // P5: a cold Cursor run can stay silent for tens of seconds; SSE comments
      // keep proxies/OS idle timers from cutting the stream.
      heartbeatTimer = setInterval(() => {
        if (res.writableEnded) {
          stopTimers()
          return
        }
        res.write(': ping\n\n')
      }, 15_000)
      heartbeatTimer.unref?.()
    }
    const ensureHeaders = (): void => {
      if (headersSent) return
      headersSent = true
      res.writeHead(200, SSE_HEADERS)
      writeChunk({ role: 'assistant', content: '' })
      startHeartbeat()
    }

    try {
      const iterator = this.backend.run(request)[Symbol.asyncIterator]()
      if (stream) {
        // Give fast failures their real HTTP status, but never leave a silent
        // connection: after 1s open the stream and start the heartbeat (P5).
        firstEventTimer = setTimeout(() => {
          if (!clientGone) ensureHeaders()
        }, 1000)
        firstEventTimer.unref?.()
      }
      for (;;) {
        const next = await iterator.next()
        if (next.done) break
        const event = next.value
        if (clientGone) break
        switch (event.type) {
          case 'text': {
            text += event.text
            if (stream) {
              ensureHeaders()
              writeChunk({ content: event.text })
            }
            break
          }
          case 'tool_call': {
            const call: ChatToolCall = {
              id: event.id.replace(/[\r\n]+/g, ''),
              type: 'function',
              function: { name: event.name, arguments: event.arguments },
            }
            toolCalls.push(call)
            this.stats.toolCalls += 1
            if (stream) {
              ensureHeaders()
              writeChunk({
                tool_calls: [
                  {
                    index: toolCalls.length - 1,
                    id: call.id,
                    type: 'function',
                    function: call.function,
                  },
                ],
              })
            }
            break
          }
          case 'usage': {
            usage = {
              prompt_tokens: event.usage.inputTokens,
              completion_tokens: event.usage.outputTokens,
              total_tokens: event.usage.inputTokens + event.usage.outputTokens,
            }
            break
          }
        }
      }

      if (clientGone) return

      const finishReason = toolCalls.length > 0 ? 'tool_calls' : 'stop'
      const finalUsage = usage ?? estimateUsage(body.messages, text)
      if (stream) {
        ensureHeaders()
        writeChunk({}, finishReason)
        if (includeUsage) {
          writeEvent({
            id,
            object: 'chat.completion.chunk',
            created,
            model,
            choices: [],
            usage: finalUsage,
          })
        }
        if (!res.writableEnded) {
          res.write('data: [DONE]\n\n')
          res.end()
        }
      } else {
        // P10: OpenAI uses content: null when the assistant only emits tool_calls.
        const message: Record<string, unknown> = {
          role: 'assistant',
          content: toolCalls.length > 0 ? null : text,
        }
        if (toolCalls.length > 0) message.tool_calls = toolCalls
        this.respondJson(res, 200, {
          id,
          object: 'chat.completion',
          created,
          model,
          choices: [
            {
              index: 0,
              message,
              finish_reason: finishReason,
              logprobs: null,
            },
          ],
          usage: finalUsage,
        })
      }
      this.logger.info('http', 'chat completion done', {
        ms: Date.now() - started,
        finish: finishReason,
        chars: text.length,
        toolCalls: toolCalls.length,
      })
    } catch (error) {
      const gatewayError = toGatewayError(error)
      this.recordError(gatewayError)
      this.logGatewayFailure('chat completion failed', gatewayError)
      if (!headersSent) {
        this.sendError(res, gatewayError)
      } else if (!res.writableEnded) {
        writeEvent(gatewayError.toJSON())
        res.write('data: [DONE]\n\n')
        res.end()
      }
    } finally {
      stopTimers()
      res.off('close', onClose)
      this.stats.activeRuns = Math.max(0, this.stats.activeRuns - 1)
      this.syncSessionCount()
    }
  }

  // ------------------------------------------------------------------ helpers

  private async listModels(): Promise<ModelInfo[]> {
    const now = Date.now()
    if (this.modelCache && now - this.modelCache.at < 10_000) return this.modelCache.models
    // P7: no recording here — the single top-level error handler counts it once.
    const models = await this.backend.listModels()
    this.modelCache = { at: now, models }
    return models
  }

  private resolveModel(requested: string | undefined): string {
    const model = typeof requested === 'string' ? requested.trim() : ''
    if (model) return model
    if (this.defaultModel) return this.defaultModel
    throw new GatewayError('INVALID_REQUEST', 'no `model` given and no default model configured', {
      param: 'model',
    })
  }

  /**
   * Reject models the backend does not know about — but only when the catalog
   * is actually available. Without an API key `listModels()` fails and the run
   * itself surfaces the 401 instead of a misleading 400.
   */
  private async assertModelExists(requested: string | undefined, model: string): Promise<void> {
    if (!requested) return
    let models: ModelInfo[]
    try {
      models = await this.listModels()
    } catch {
      return
    }
    if (!models.some((entry) => entry.id === model)) {
      throw new GatewayError('MODEL_NOT_FOUND', `model \`${model}\` is not available`, {
        param: 'model',
        hint: `known models: ${models.slice(0, 6).map((entry) => entry.id).join(', ')}`,
      })
    }
  }

  private requireApiToken(req: IncomingMessage): void {
    if (!this.apiToken) {
      if (this.allowAnonymous) return
      throw new GatewayError('AUTH', 'gateway token is not configured', {
        hint: 'restart Cursor Bridge so it can generate one (or set CURSOR_BRIDGE_API_TOKEN)',
      })
    }
    const provided = bearerToken(req) ?? headerValue(req, 'x-api-key')
    if (!provided || !timingSafeEqual(provided, this.apiToken)) {
      throw new GatewayError('AUTH', 'invalid local gateway token', {
        hint: 'set the API key to the token shown in Cursor Bridge',
      })
    }
  }

  /**
   * S4: control endpoints must never be open. With a configured token the
   * header has to match; without one (standalone CLI) only a loopback caller
   * that is not a browser (no Origin) is accepted. Query-string tokens are gone
   * on purpose: they leak into proxy logs and shell history.
   */
  private requireControlToken(req: IncomingMessage): void {
    if (!this.controlToken) {
      const origin = headerValue(req, 'origin')
      if (origin || !isLoopbackAddress(req.socket.remoteAddress)) {
        throw new GatewayError('AUTH', 'control endpoints require CURSOR_BRIDGE_CONTROL_TOKEN', {
          hint: 'start the gateway with CURSOR_BRIDGE_CONTROL_TOKEN=<random> to use /internal/*',
        })
      }
      return
    }
    const provided = headerValue(req, 'x-cursor-bridge-control')
    if (!provided || !timingSafeEqual(provided, this.controlToken)) {
      throw new GatewayError('AUTH', 'invalid control token')
    }
  }

  /** Count every failure exactly once, wherever it was thrown. */
  private recordError(error: GatewayError): void {
    this.stats.errors += 1
    this.stats.lastError = { code: error.code, message: error.message, at: Date.now() }
  }

  /**
   * P8 / S6: client mistakes stay at warn without a stack; only 5xx keep error
   * + stack so the UI log stays readable and paths stay out of noise.
   */
  private logGatewayFailure(label: string, error: GatewayError): void {
    const detail = {
      code: error.code,
      status: error.status,
      message: error.message,
      ...(error.param ? { param: error.param } : {}),
    }
    if (error.status >= 400 && error.status < 500) {
      this.logger.warn('http', label, detail)
      return
    }
    this.logger.error('http', label, detail)
  }

  private syncSessionCount(): void {
    this.stats.sessions = this.backend.sessionCount()
  }

  private applyCors(req: IncomingMessage, res: ServerResponse): void {
    const origin = headerValue(req, 'origin')
    if (!origin || !isAllowedOrigin(origin)) return
    res.setHeader('Access-Control-Allow-Origin', origin)
    res.setHeader('Vary', 'Origin')
    res.setHeader('Access-Control-Allow-Methods', 'GET, HEAD, POST, OPTIONS')
    res.setHeader(
      'Access-Control-Allow-Headers',
      'Content-Type, Authorization, X-Api-Key, X-Cursor-Bridge-Session-Id, X-Cursor-Bridge-Control',
    )
    res.setHeader('Access-Control-Expose-Headers', 'X-Cursor-Bridge-Code, Retry-After')
    res.setHeader('Access-Control-Max-Age', '600')
  }

  /** Preflight: only local origins get the CORS allow headers (S1). */
  private handlePreflight(res: ServerResponse, origin: string | null): void {
    if (origin && !isAllowedOrigin(origin)) {
      const body = JSON.stringify({
        error: {
          message: 'cross-origin requests are not allowed',
          type: 'authentication_error',
          param: null,
          code: 'AUTH',
        },
      })
      res.writeHead(403, {
        'Content-Type': 'application/json; charset=utf-8',
        'Content-Length': Buffer.byteLength(body),
        'Cache-Control': 'no-store',
      })
      res.end(body)
      return
    }
    res.writeHead(204).end()
  }

  private rejectForeignOrigin(origin: string | null): void {
    if (origin && !isAllowedOrigin(origin)) {
      throw new GatewayError('AUTH', 'cross-origin requests are not allowed', {
        status: 403,
        hint: 'only 127.0.0.1 / localhost / file:// clients may call this gateway',
      })
    }
  }

  private respondJson(
    res: ServerResponse,
    status: number,
    payload: unknown,
    headOnly = false,
  ): void {
    if (res.writableEnded) return
    const body = JSON.stringify(payload)
    res.writeHead(status, {
      'Content-Type': 'application/json; charset=utf-8',
      'Content-Length': Buffer.byteLength(body),
      'Cache-Control': 'no-store',
    })
    if (headOnly) {
      res.end()
      return
    }
    res.end(body)
  }

  private sendError(res: ServerResponse, error: GatewayError): void {
    if (res.writableEnded) return
    if (res.headersSent) {
      res.end()
      return
    }
    res.setHeader('X-Cursor-Bridge-Code', error.code)
    if (error.retryAfterSeconds !== null) {
      res.setHeader('Retry-After', String(error.retryAfterSeconds))
    }
    this.respondJson(res, error.status, error.toJSON())
  }
}

// ------------------------------------------------------------------- utils

function normalizePath(pathname: string): string {
  const trimmed = pathname.replace(/\/+$/, '')
  return trimmed === '' ? '/' : trimmed
}

/**
 * DeepSeek Harness appends `/models` and `/chat/completions` to whatever API
 * address the user pasted. If that address is the bare origin (no `/v1`),
 * those calls miss the OpenAI routes and come back 404.
 */
function withV1Prefix(path: string): string {
  if (path === '/chat/completions' || path === '/models' || path.startsWith('/models/')) {
    return `/v1${path}`
  }
  return path
}

function headerValue(req: IncomingMessage, name: string): string | null {
  const value = req.headers[name.toLowerCase()]
  if (Array.isArray(value)) return value[0] ?? null
  return typeof value === 'string' ? value : null
}

function bearerToken(req: IncomingMessage): string | null {
  const header = headerValue(req, 'authorization')
  if (!header) return null
  const match = /^Bearer\s+(.+)$/i.exec(header.trim())
  return match?.[1]?.trim() ?? null
}

function metadataValue(body: ChatCompletionRequest, key: string): string | null {
  const metadata = body.metadata
  if (!metadata || typeof metadata !== 'object') return null
  const value = (metadata as Record<string, unknown>)[key]
  return typeof value === 'string' && value.length > 0 ? value : null
}

function validateMessages(messages: readonly ChatMessage[]): void {
  const allowed = new Set(['system', 'developer', 'user', 'assistant', 'tool'])
  for (const message of messages) {
    if (!allowed.has(message.role)) {
      throw new GatewayError('INVALID_REQUEST', `unsupported message role \`${message.role}\``, {
        param: 'messages',
      })
    }
    // P4: multimodal parts were silently dropped; refuse them explicitly.
    if (Array.isArray(message.content)) {
      for (const part of message.content) {
        const type = part && typeof part === 'object' ? (part as { type?: string }).type : undefined
        if (type && type !== 'text') {
          throw new GatewayError(
            'INVALID_REQUEST',
            `message content part type \`${type}\` is not supported (text only)`,
            { param: 'messages', hint: 'strip image_url / input_audio / file parts before calling' },
          )
        }
      }
    }
  }
  const last = messages[messages.length - 1]
  if (!last) throw new GatewayError('INVALID_REQUEST', '`messages` must not be empty')
  if (last.role === 'assistant') {
    throw new GatewayError(
      'INVALID_REQUEST',
      'the last message must be a user (or tool) message, not an assistant message',
      { param: 'messages' },
    )
  }
}

function ignoreChatParams(body: ChatCompletionRequest, logger: Logger): void {
  const ignored = IGNORED_CHAT_PARAMS.filter((key) => body[key] !== undefined)
  if (ignored.length === 0) return
  for (const key of ignored) delete body[key]
  logger.info('http', 'ignoring chat params Cursor does not honor', {
    params: ignored.join(','),
  })
}

/** Deterministic fallback when the backend cannot report usage. */
function estimateUsage(messages: readonly ChatMessage[], text: string): Usage {
  const promptChars = messages.reduce((total, message) => {
    const calls =
      message.tool_calls?.reduce((sum, call) => sum + call.function.arguments.length, 0) ?? 0
    return total + normalizeContent(message.content).length + calls
  }, 0)
  const prompt = Math.ceil(promptChars / 4)
  const completion = Math.ceil(text.length / 4)
  return {
    prompt_tokens: prompt,
    completion_tokens: completion,
    total_tokens: prompt + completion,
  }
}

function readJson<T>(req: IncomingMessage, maxBytes: number): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const chunks: Buffer[] = []
    let size = 0
    let settled = false
    const fail = (error: GatewayError): void => {
      if (settled) return
      settled = true
      req.removeListener('data', onData)
      reject(error)
    }
    const onData = (chunk: Buffer): void => {
      size += chunk.length
      if (size > maxBytes) {
        fail(new GatewayError('INVALID_REQUEST', `request body exceeds ${maxBytes} bytes`))
        req.destroy()
        return
      }
      chunks.push(chunk)
    }
    req.on('data', onData)
    req.on('error', (error) => {
      if (settled) return
      settled = true
      reject(new GatewayError('INVALID_REQUEST', `failed to read request body: ${error.message}`))
    })
    req.on('end', () => {
      if (settled) return
      settled = true
      const raw = Buffer.concat(chunks).toString('utf8')
      if (!raw.trim()) {
        reject(new GatewayError('INVALID_REQUEST', 'request body must be JSON'))
        return
      }
      try {
        resolve(JSON.parse(raw) as T)
      } catch (error) {
        reject(
          new GatewayError('INVALID_REQUEST', `invalid JSON body: ${(error as Error).message}`),
        )
      }
    })
  })
}

function* range(from: number, to: number): Generator<number> {
  for (let value = from; value < to; value += 1) yield value
}

function isLoopback(host: string): boolean {
  return host === '127.0.0.1' || host === 'localhost' || host === '::1'
}

function isLoopbackAddress(address: string | undefined): boolean {
  if (!address) return false
  const normalized = address.replace(/^\[|\]$/g, '').replace(/^::ffff:/i, '')
  return normalized === '127.0.0.1' || normalized === '::1' || normalized === 'localhost'
}

/**
 * Browser origins allowed to call the gateway: `file://` (the packaged UI sends
 * `Origin: null`), `http://127.0.0.1:<port>` and `http://localhost:<port>`.
 * Anything else (e.g. `https://evil.example`) is rejected outright — the bearer
 * token alone already blocks it, this is the second lock (S1).
 */
function isAllowedOrigin(origin: string): boolean {
  const value = origin.trim()
  if (value === 'null' || value === 'file://') return true
  try {
    const parsed = new URL(value)
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return false
    return isLoopback(parsed.hostname.replace(/^\[|\]$/g, ''))
  } catch {
    return false
  }
}

function timingSafeEqual(a: string, b: string): boolean {
  const left = Buffer.from(sha256(a), 'hex')
  const right = Buffer.from(sha256(b), 'hex')
  return left.length === right.length && left.equals(right)
}
