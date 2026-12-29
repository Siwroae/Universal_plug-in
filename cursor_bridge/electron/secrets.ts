import { app, safeStorage } from 'electron'
import { randomBytes } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import type { KeyState } from '../shared/protocol.js'
import { maskKey } from '../shared/redact.js'

/**
 * API key storage.
 *
 * Only the OS-encrypted blob ever reaches disk (`secrets.bin`, DPAPI on
 * Windows). The plaintext lives in the main process memory and in the gateway
 * child's environment; it is never written to a log, never sent to the
 * renderer and never embedded in a URL.
 */
export function secretsFilePath(): string {
  return join(app.getPath('userData'), 'secrets.bin')
}

export async function isStorageAvailable(): Promise<boolean> {
  try {
    return await safeStorage.isAsyncEncryptionAvailable()
  } catch {
    return false
  }
}

export async function saveApiKey(apiKey: string): Promise<void> {
  if (!(await isStorageAvailable())) {
    throw new Error('本机安全存储（DPAPI）不可用，无法安全保存 API Key')
  }
  const encrypted = await safeStorage.encryptStringAsync(apiKey)
  const file = secretsFilePath()
  mkdirSync(dirname(file), { recursive: true })
  writeFileSync(file, encrypted, { mode: 0o600 })
}

export interface LoadedKey {
  key: string | null
  error: string | null
}

export async function loadApiKey(): Promise<LoadedKey> {
  const file = secretsFilePath()
  if (!existsSync(file)) return { key: null, error: null }
  if (!(await isStorageAvailable())) {
    return { key: null, error: '安全存储不可用：请重新输入 API Key' }
  }
  try {
    const blob = readFileSync(file)
    // Electron >= 45: returns { result, shouldReEncrypt }
    const decrypted = await safeStorage.decryptStringAsync(blob)
    const key = decrypted.result
    if (decrypted.shouldReEncrypt) {
      try {
        await saveApiKey(key)
      } catch {
        /* re-encryption is best effort */
      }
    }
    return { key, error: null }
  } catch (error) {
    // Typical cause: the blob was created by another Windows user profile.
    return {
      key: null,
      error: `无法解密已保存的 API Key（DPAPI 作用域变化或文件损坏）：${(error as Error).message}`,
    }
  }
}

export async function clearApiKey(): Promise<void> {
  const file = secretsFilePath()
  if (existsSync(file)) rmSync(file, { force: true })
}

export async function readKeyState(cached: LoadedKey | null): Promise<KeyState> {
  const storageAvailable = await isStorageAvailable()
  const loaded = cached ?? (await loadApiKey())
  return {
    configured: typeof loaded.key === 'string' && loaded.key.length > 0,
    storageAvailable,
    masked: maskKey(loaded.key),
    error: loaded.error,
  }
}

// --------------------------------------------------------------- gateway token

/**
 * Local gateway token (S1).
 *
 * Generated once per profile (32 random bytes → 64 hex chars) and stored with
 * the same protection as the Cursor key: a DPAPI blob in `gateway-token.bin`.
 * It is what makes `/v1/*` unusable from other processes or web pages.
 */
export interface GatewayToken {
  token: string
  /** Non-fatal problem, e.g. storage unavailable so the token is memory-only. */
  error: string | null
  created: boolean
}

export function gatewayTokenFilePath(): string {
  return join(app.getPath('userData'), 'gateway-token.bin')
}

export function generateGatewayToken(): string {
  return randomBytes(32).toString('hex')
}

export async function loadOrCreateGatewayToken(): Promise<GatewayToken> {
  const file = gatewayTokenFilePath()
  const storageAvailable = await isStorageAvailable()
  if (existsSync(file) && storageAvailable) {
    try {
      const decrypted = await safeStorage.decryptStringAsync(readFileSync(file))
      const token = decrypted.result
      if (typeof token === 'string' && token.length >= 32) {
        return { token, error: null, created: false }
      }
    } catch {
      /* corrupted / other profile: rotate below */
    }
  }

  const token = generateGatewayToken()
  if (!storageAvailable) {
    return {
      token,
      error: '安全存储不可用：本地令牌仅本次运行有效（重启后 DSH 需更新 API Key）',
      created: true,
    }
  }
  try {
    mkdirSync(dirname(file), { recursive: true })
    const encrypted = await safeStorage.encryptStringAsync(token)
    writeFileSync(file, encrypted, { mode: 0o600 })
    return { token, error: null, created: true }
  } catch (error) {
    return {
      token,
      error: `无法持久化本地令牌：${(error as Error).message}（仅本次运行有效）`,
      created: true,
    }
  }
}
