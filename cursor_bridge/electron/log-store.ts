import { Logger, type LogLevel, type LogScope } from '../gateway/log.js'
import type { LogEntry } from '../shared/protocol.js'
import { redact } from '../shared/redact.js'

/**
 * Log sink for the Electron shell: a bounded in-memory ring buffer (what the UI
 * shows) plus the shared file sink, both fed through the same redactor.
 */
export class LogStore {
  private entries: LogEntry[] = []
  private readonly logger: Logger
  private readonly limit: number

  constructor(file: string | null, limit = 800) {
    this.logger = new Logger({ file, minLevel: 'debug' })
    this.limit = limit
  }

  addSecret(secret: string | null | undefined): void {
    // The shared Logger owns the redaction secrets; rebuild it with the extra one.
    this.logger.addSecret(secret)
  }

  private record(level: LogLevel, scope: LogScope, message: string, detail?: unknown): LogEntry {
    const entry = this.logger.log(level, scope, message, detail)
    this.entries.push(entry)
    if (this.entries.length > this.limit) {
      this.entries.splice(0, this.entries.length - this.limit)
    }
    return entry
  }

  debug(scope: LogScope, message: string, detail?: unknown): LogEntry {
    return this.record('debug', scope, message, detail)
  }

  info(scope: LogScope, message: string, detail?: unknown): LogEntry {
    return this.record('info', scope, message, detail)
  }

  warn(scope: LogScope, message: string, detail?: unknown): LogEntry {
    return this.record('warn', scope, message, detail)
  }

  error(scope: LogScope, message: string, detail?: unknown): LogEntry {
    return this.record('error', scope, message, detail)
  }

  /** Feed one line of the child's stdout; returns true when it was a log line. */
  ingest(line: string): boolean {
    const trimmed = line.trim()
    const prefix = 'CBLOG '
    if (!trimmed.startsWith(prefix)) return false
    try {
      const parsed = JSON.parse(trimmed.slice(prefix.length)) as LogEntry
      if (!parsed || typeof parsed.ts !== 'number' || typeof parsed.message !== 'string') return false
      const entry: LogEntry = {
        ts: parsed.ts,
        level: parsed.level ?? 'info',
        scope: parsed.scope ?? 'gateway',
        message: redact(parsed.message),
        ...(parsed.detail ? { detail: redact(parsed.detail) } : {}),
      }
      this.entries.push(entry)
      if (this.entries.length > this.limit) {
        this.entries.splice(0, this.entries.length - this.limit)
      }
      return true
    } catch {
      return false
    }
  }

  list(): LogEntry[] {
    return this.entries.slice()
  }

  clear(): void {
    this.entries = []
  }
}
