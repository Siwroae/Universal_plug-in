import type { GatewayErrorCode } from '../shared/protocol.js'

/**
 * HTTP status + OpenAI `error.type` for every code the bridge can emit.
 *
 * Codes follow the product contract (AUTH / RATE_LIMIT / TIMEOUT / SERVER ...),
 * while `type` keeps the payload readable by any OpenAI-compatible client.
 */
const CODE_META: Record<GatewayErrorCode, { status: number; type: string }> = {
  AUTH: { status: 401, type: 'authentication_error' },
  RATE_LIMIT: { status: 429, type: 'rate_limit_error' },
  TIMEOUT: { status: 504, type: 'timeout_error' },
  SERVER: { status: 500, type: 'server_error' },
  INTERNAL: { status: 500, type: 'server_error' },
  INVALID_REQUEST: { status: 400, type: 'invalid_request_error' },
  MODEL_NOT_FOUND: { status: 404, type: 'not_found_error' },
  NOT_SUPPORTED: { status: 501, type: 'invalid_request_error' },
  SESSION_BUSY: { status: 409, type: 'invalid_request_error' },
  NOT_FOUND: { status: 404, type: 'not_found_error' },
}

export interface GatewayErrorOptions {
  /** Extra, user-facing explanation appended to `error.message`. */
  hint?: string
  param?: string | null
  /** Force a status code (defaults per code). */
  status?: number
  retryAfterSeconds?: number
  cause?: unknown
}

/** Every error crossing the HTTP boundary is one of these. */
export class GatewayError extends Error {
  readonly code: GatewayErrorCode
  readonly status: number
  readonly type: string
  readonly param: string | null
  readonly hint: string | null
  readonly retryAfterSeconds: number | null
  override readonly cause?: unknown

  constructor(code: GatewayErrorCode, message: string, options: GatewayErrorOptions = {}) {
    super(message)
    this.name = 'GatewayError'
    this.code = code
    const meta = CODE_META[code] ?? CODE_META.INTERNAL
    this.status = options.status ?? meta.status
    this.type = meta.type
    this.param = options.param ?? null
    this.hint = options.hint ?? null
    this.retryAfterSeconds = options.retryAfterSeconds ?? null
    this.cause = options.cause
  }

  toJSON(): Record<string, unknown> {
    return {
      error: {
        message: this.hint ? `${this.message} — ${this.hint}` : this.message,
        type: this.type,
        param: this.param,
        code: this.code,
      },
    }
  }
}

export function isGatewayError(value: unknown): value is GatewayError {
  return value instanceof GatewayError
}

/**
 * Last-resort mapping for errors that escaped the backend (SDK errors are
 * normally wrapped already; this keeps the HTTP layer honest if one slips).
 */
export function toGatewayError(error: unknown): GatewayError {
  if (isGatewayError(error)) return error
  const err = error as { name?: string; message?: string; status?: number; code?: string; isRetryable?: boolean }
  const message = typeof err?.message === 'string' && err.message ? err.message : String(error)

  if (err?.name === 'AuthenticationError' || err?.status === 401) {
    return new GatewayError('AUTH', message || 'Cursor API key rejected', { cause: error })
  }
  if (err?.name === 'RateLimitError' || err?.status === 429) {
    return new GatewayError('RATE_LIMIT', message || 'Cursor rate limit reached', {
      cause: error,
      retryAfterSeconds: 1,
    })
  }
  if (err?.name === 'AgentBusyError' || err?.status === 409) {
    return new GatewayError('SESSION_BUSY', message || 'Cursor agent is busy', { cause: error })
  }
  if (err?.name === 'ConfigurationError' || err?.status === 400 || err?.status === 404) {
    return new GatewayError('INVALID_REQUEST', message, { cause: error })
  }
  if (err?.name === 'TimeoutError' || /timed? ?out/i.test(message)) {
    return new GatewayError('TIMEOUT', message || 'Cursor run timed out', { cause: error })
  }
  return new GatewayError('SERVER', message || 'Unexpected gateway failure', { cause: error })
}
