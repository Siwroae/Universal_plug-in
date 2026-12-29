/**
 * Shared protocol types + channel names.
 *
 * Imported by the Electron main process, the gateway child process and the
 * Vue renderer (bundled by Vite), therefore this file must stay dependency-free
 * and side-effect free.
 */

export const IPC = {
  getState: 'cb:state:get',
  stateChanged: 'cb:state:changed',
  setApiKey: 'cb:key:set',
  clearApiKey: 'cb:key:clear',
  startGateway: 'cb:gateway:start',
  stopGateway: 'cb:gateway:stop',
  restartGateway: 'cb:gateway:restart',
  listModels: 'cb:models:list',
  setDefaultModel: 'cb:config:set-default-model',
  setPort: 'cb:config:set-port',
  getLogs: 'cb:logs:get',
  clearLogs: 'cb:logs:clear',
  copyText: 'cb:clipboard:write',
  openLogFile: 'cb:logs:open-file',
  clearSessions: 'cb:sessions:clear',
} as const

export type IpcChannel = (typeof IPC)[keyof typeof IPC]

export type GatewayStatus = 'stopped' | 'starting' | 'running' | 'stopping' | 'error'

export type BackendMode = 'mock' | 'cursor'

/** Error codes exposed by the gateway's OpenAI-shaped error body. */
export type GatewayErrorCode =
  | 'AUTH'
  | 'RATE_LIMIT'
  | 'TIMEOUT'
  | 'SERVER'
  | 'INVALID_REQUEST'
  | 'MODEL_NOT_FOUND'
  | 'NOT_SUPPORTED'
  | 'SESSION_BUSY'
  | 'NOT_FOUND'
  | 'INTERNAL'

export interface ApiSuccess<T> {
  ok: true
  data: T
}

export interface ApiFailure {
  ok: false
  error: string
}

export type ApiResult<T> = ApiSuccess<T> | ApiFailure

export interface KeyState {
  /** True when an encrypted key exists on disk. */
  configured: boolean
  /** True when the OS key store (DPAPI on Windows) is usable. */
  storageAvailable: boolean
  /** Only the trailing 4 characters, e.g. `sk-…a1b2`; never the full key. */
  masked: string | null
  /** Human readable problem, e.g. DPAPI blob from another user account. */
  error: string | null
}

export interface GatewayState {
  status: GatewayStatus
  port: number | null
  baseUrl: string | null
  pid: number | null
  startedAt: number | null
  /** Last failure that the UI should surface. */
  error: string | null
  mode: BackendMode
  /** Port the user asked for (0 = auto). */
  portPreference: number
  /** Populated from the child's ready handshake. */
  requestedPort: number | null
  /**
   * Local bearer token that `/v1/*` requires (S1). It is generated once per
   * profile and shown in the UI so it can be used as the DSH API key.
   */
  token: string
  /** Non-fatal token problem (e.g. memory-only because DPAPI is unavailable). */
  tokenError: string | null
}

export interface GatewayStats {
  requests: number
  errors: number
  activeRuns: number
  peakActiveRuns: number
  cancelledRuns: number
  toolCalls: number
  sessions: number
  lastError: { code: string; message: string; at: number } | null
}

export interface ModelInfo {
  id: string
  object: 'model'
  created: number
  owned_by: string
  display_name?: string
  description?: string
  aliases?: string[]
}

export interface AppConfig {
  /** Model used when the request omits `model`. */
  defaultModel: string
  /** 0 = let the OS pick a free port, otherwise try this port first. */
  portPreference: number
  /** True when the gateway runs the deterministic mock backend. */
  mockMode: boolean
}

export interface AppInfo {
  name: string
  version: string
  packaged: boolean
  platform: string
  userDataPath: string
  logFile: string
  electron: string
  chrome: string
  node: string
}

export interface AppState {
  app: AppInfo
  key: KeyState
  gateway: GatewayState
  config: AppConfig
  models: ModelInfo[]
  stats: GatewayStats | null
  /** Static copy shown in the UI so the limitation is never hidden. */
  notes: {
    sessionPersistence: string
    security: string
    dsh: string
  }
}

export interface LogEntry {
  ts: number
  level: 'debug' | 'info' | 'warn' | 'error'
  scope: 'app' | 'gateway' | 'http' | 'cursor' | 'mock' | 'child'
  message: string
  detail?: string
}

/** OpenAI chat message shapes accepted by the gateway. */
export interface ChatToolCall {
  id: string
  type: 'function'
  function: { name: string; arguments: string }
}

export interface ChatMessage {
  role: 'system' | 'user' | 'assistant' | 'tool' | 'developer'
  content?: string | null | Array<{ type?: string; text?: string }>
  name?: string
  tool_calls?: ChatToolCall[]
  tool_call_id?: string
}

export interface OpenAITool {
  type: 'function'
  function: {
    name: string
    description?: string
    parameters?: Record<string, unknown>
  }
}

export interface ChatCompletionRequest {
  model?: string
  messages: ChatMessage[]
  stream?: boolean
  stream_options?: { include_usage?: boolean }
  tools?: OpenAITool[]
  tool_choice?: 'none' | 'auto' | 'required' | { type: 'function'; function: { name: string } }
  n?: number
  session_id?: string
  metadata?: Record<string, unknown>
  [key: string]: unknown
}

export interface Usage {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
}

/** Health payload served by GET /health (alias /healthz). */
export interface HealthPayload {
  status: 'ok' | 'degraded'
  mode: BackendMode
  version: string
  uptimeSec: number
  host: string
  port: number
  defaultModel: string
  modelsCached: boolean
  reason?: string
  stats: GatewayStats
}
