import { resolve } from 'node:path'

export interface GatewayConfig {
  host: string
  port: number
  defaultModel: string
  mock: boolean
  /** Never populated in mock mode: the mock backend must not touch the key. */
  apiKey: string | null
  apiToken: string | null
  controlToken: string | null
  readyFile: string | null
  logFile: string | null
  parentPid: number | null
  workspaceDir: string
  toolHoldTimeoutMs: number
  mockTimeoutMs: number
  mockChunkDelayMs: number
  mockToolCalls: boolean
  version: string
}

/**
 * CLI + environment contract for the gateway child process.
 *
 * `CURSOR_BRIDGE_MOCK=1` short-circuits the API key read entirely — that is the
 * property the mock-mode contract test asserts.
 */
export function loadConfig(argv: readonly string[], env: NodeJS.ProcessEnv): GatewayConfig {
  const args = parseArgs(argv)
  const mock = args.mock === 'true' || envFlag(env.CURSOR_BRIDGE_MOCK)
  const apiKey = mock ? null : nonEmpty(env.CURSOR_API_KEY)

  return {
    host: args.host ?? env.CURSOR_BRIDGE_HOST ?? '127.0.0.1',
    port: toInt(args.port ?? env.CURSOR_BRIDGE_PORT, 0),
    defaultModel:
      args['default-model'] ?? nonEmpty(env.CURSOR_BRIDGE_DEFAULT_MODEL) ?? '',
    mock,
    apiKey,
    apiToken: nonEmpty(env.CURSOR_BRIDGE_API_TOKEN),
    controlToken: nonEmpty(env.CURSOR_BRIDGE_CONTROL_TOKEN),
    readyFile: args['ready-file'] ? resolve(args['ready-file']) : null,
    logFile: args['log-file'] ? resolve(args['log-file']) : null,
    parentPid: toInt(args['parent-pid'], 0) > 0 ? toInt(args['parent-pid'], 0) : null,
    workspaceDir:
      args['workspace-dir'] ??
      nonEmpty(env.CURSOR_BRIDGE_WORKSPACE) ??
      resolve(process.cwd(), 'cursor-bridge-workspace'),
    toolHoldTimeoutMs: toInt(env.CURSOR_BRIDGE_TOOL_HOLD_TIMEOUT_MS, 300_000),
    mockTimeoutMs: toInt(env.CURSOR_BRIDGE_MOCK_TIMEOUT_MS, 30_000),
    mockChunkDelayMs: toInt(env.CURSOR_BRIDGE_MOCK_CHUNK_DELAY_MS, 8),
    mockToolCalls: envFlag(env.CURSOR_BRIDGE_MOCK_TOOL_CALLS),
    version: args.version ?? nonEmpty(env.CURSOR_BRIDGE_VERSION) ?? '0.0.0',
  }
}

function parseArgs(argv: readonly string[]): Record<string, string> {
  const out: Record<string, string> = {}
  for (let index = 0; index < argv.length; index += 1) {
    const token = argv[index]
    if (!token || !token.startsWith('--')) continue
    const key = token.slice(2)
    if (key === 'mock') {
      out.mock = 'true'
      continue
    }
    const next = argv[index + 1]
    if (next === undefined || next.startsWith('--')) {
      out[key] = 'true'
      continue
    }
    out[key] = next
    index += 1
  }
  return out
}

function envFlag(value: string | undefined): boolean {
  if (!value) return false
  const normalized = value.trim().toLowerCase()
  return normalized === '1' || normalized === 'true' || normalized === 'yes' || normalized === 'on'
}

function nonEmpty(value: string | undefined): string | null {
  if (typeof value !== 'string') return null
  const trimmed = value.trim()
  return trimmed.length > 0 ? trimmed : null
}

function toInt(value: string | undefined, fallback: number): number {
  if (value === undefined) return fallback
  const parsed = Number.parseInt(value, 10)
  return Number.isFinite(parsed) ? parsed : fallback
}
