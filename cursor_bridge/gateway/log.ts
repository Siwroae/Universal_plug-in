import { appendFileSync, mkdirSync } from 'node:fs'
import { dirname } from 'node:path'
import type { LogEntry } from '../shared/protocol.js'
import { redact } from '../shared/redact.js'

export type LogLevel = LogEntry['level']
export type LogScope = LogEntry['scope']

const LEVEL_WEIGHT: Record<LogLevel, number> = { debug: 10, info: 20, warn: 30, error: 40 }

/**
 * Structured logger shared by the gateway and the Electron shell.
 *
 * Every line is redacted before it leaves the process, then written as one JSON
 * object per line: the shell parses `CBLOG {...}` lines from the child's stdout
 * and appends them to the UI ring buffer, while the file sink survives crashes.
 */
export class Logger {
  private readonly secrets: string[]
  private readonly minLevel: number
  private readonly file: string | null
  private fileReady = false

  constructor(options: { secrets?: string[]; minLevel?: LogLevel; file?: string | null } = {}) {
    this.secrets = (options.secrets ?? []).filter((s) => typeof s === 'string' && s.length > 0)
    this.minLevel = LEVEL_WEIGHT[options.minLevel ?? 'info']
    this.file = options.file ?? null
    if (this.file) {
      try {
        mkdirSync(dirname(this.file), { recursive: true })
        this.fileReady = true
      } catch {
        this.fileReady = false
      }
    }
  }

  addSecret(secret: string | null | undefined): void {
    if (typeof secret === 'string' && secret.length >= 6) this.secrets.push(secret)
  }

  log(level: LogLevel, scope: LogScope, message: string, detail?: unknown): LogEntry {
    const entry: LogEntry = {
      ts: Date.now(),
      level,
      scope,
      message: redact(message, this.secrets),
    }
    if (detail !== undefined) {
      const raw = redact(detail, this.secrets)
      entry.detail = raw.length > 8000 ? `${raw.slice(0, 8000)}…` : raw
    }
    if (LEVEL_WEIGHT[level] >= this.minLevel) {
      const line = `CBLOG ${JSON.stringify(entry)}`
      try {
        process.stdout.write(`${line}\n`)
      } catch {
        /* stdout closed — keep going, the file sink still works */
      }
      if (this.fileReady && this.file) {
        try {
          appendFileSync(this.file, `${JSON.stringify(entry)}\n`, 'utf8')
        } catch {
          this.fileReady = false
        }
      }
    }
    return entry
  }

  debug(scope: LogScope, message: string, detail?: unknown): LogEntry {
    return this.log('debug', scope, message, detail)
  }

  info(scope: LogScope, message: string, detail?: unknown): LogEntry {
    return this.log('info', scope, message, detail)
  }

  warn(scope: LogScope, message: string, detail?: unknown): LogEntry {
    return this.log('warn', scope, message, detail)
  }

  error(scope: LogScope, message: string, detail?: unknown): LogEntry {
    return this.log('error', scope, message, detail)
  }
}
