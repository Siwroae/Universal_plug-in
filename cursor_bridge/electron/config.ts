import { app } from 'electron'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import type { AppConfig } from '../shared/protocol.js'

export interface StoredConfig {
  /** Model used when a request omits `model`; empty means "first in catalog". */
  defaultModel: string
  /** Preferred gateway port; 0 lets the OS choose. */
  portPreference: number
}

/**
 * M3: a fixed default port keeps the DSH base URL stable across restarts.
 * If it is taken the gateway walks 47822…47831 and finally falls back to an
 * OS-assigned port.
 */
export const DEFAULT_GATEWAY_PORT = 47821

const DEFAULTS: StoredConfig = { defaultModel: '', portPreference: DEFAULT_GATEWAY_PORT }

export function configFilePath(): string {
  return join(app.getPath('userData'), 'config.json')
}

export function readStoredConfig(): StoredConfig {
  const file = configFilePath()
  if (!existsSync(file)) return { ...DEFAULTS }
  try {
    const parsed = JSON.parse(readFileSync(file, 'utf8')) as Partial<StoredConfig>
    return {
      defaultModel: typeof parsed.defaultModel === 'string' ? parsed.defaultModel : DEFAULTS.defaultModel,
      portPreference:
        typeof parsed.portPreference === 'number' && parsed.portPreference >= 0
          ? Math.floor(parsed.portPreference)
          : DEFAULTS.portPreference,
    }
  } catch {
    return { ...DEFAULTS }
  }
}

export function writeStoredConfig(patch: Partial<StoredConfig>): StoredConfig {
  const next: StoredConfig = { ...readStoredConfig(), ...patch }
  const file = configFilePath()
  mkdirSync(dirname(file), { recursive: true })
  writeFileSync(file, JSON.stringify(next, null, 2), 'utf8')
  return next
}

/** Mock mode is process-wide and env driven (`CURSOR_BRIDGE_MOCK=1`). */
export function isMockMode(): boolean {
  const value = process.env.CURSOR_BRIDGE_MOCK
  if (!value) return false
  const normalized = value.trim().toLowerCase()
  return normalized === '1' || normalized === 'true' || normalized === 'yes' || normalized === 'on'
}

export function currentConfig(): AppConfig {
  const stored = readStoredConfig()
  return {
    defaultModel: stored.defaultModel,
    portPreference: stored.portPreference,
    mockMode: isMockMode(),
  }
}
