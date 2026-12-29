import { ref } from 'vue'
import type { AppState } from '../shared/protocol'

/**
 * Tiny shared store: the Electron main process is the source of truth, the
 * renderer just mirrors `AppState` and polls slowly as a safety net.
 */
export const appState = ref<AppState | null>(null)
export const errorMessage = ref<string | null>(null)
export const noticeMessage = ref<string | null>(null)

let initialized = false
let unsubscribe: (() => void) | null = null
let pollTimer: number | null = null

export function notify(message: string): void {
  noticeMessage.value = message
}

export function fail(message: string): void {
  errorMessage.value = message
}

export function clearMessages(): void {
  errorMessage.value = null
  noticeMessage.value = null
}

export async function refreshState(): Promise<void> {
  try {
    appState.value = await window.cursorBridge.getState()
  } catch (error) {
    errorMessage.value = `无法读取应用状态：${(error as Error).message}`
  }
}

export function initStore(): void {
  if (initialized) return
  initialized = true
  void refreshState()
  unsubscribe = window.cursorBridge.onStateChanged((state) => {
    appState.value = state
  })
  pollTimer = window.setInterval(() => {
    void refreshState()
  }, 3000)
}

export function disposeStore(): void {
  unsubscribe?.()
  unsubscribe = null
  if (pollTimer !== null) window.clearInterval(pollTimer)
  pollTimer = null
  initialized = false
}
