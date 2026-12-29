/// <reference types="vite/client" />

import type { ApiResult, AppState, LogEntry, ModelInfo } from '../shared/protocol'

/** The surface exposed by `electron/preload.cjs` through contextBridge. */
export interface CursorBridgeApi {
  getState(): Promise<AppState>
  onStateChanged(listener: (state: AppState) => void): () => void
  setApiKey(apiKey: string): Promise<ApiResult<AppState>>
  clearApiKey(): Promise<ApiResult<AppState>>
  startGateway(): Promise<ApiResult<AppState>>
  stopGateway(): Promise<ApiResult<AppState>>
  restartGateway(): Promise<ApiResult<AppState>>
  listModels(): Promise<ApiResult<ModelInfo[]>>
  setDefaultModel(model: string): Promise<ApiResult<AppState>>
  setPort(port: number): Promise<ApiResult<AppState>>
  getLogs(): Promise<LogEntry[]>
  clearLogs(): Promise<ApiResult<true>>
  copyText(text: string): Promise<ApiResult<true>>
  openLogFile(): Promise<ApiResult<true>>
  clearSessions(): Promise<ApiResult<true>>
}

declare global {
  interface Window {
    cursorBridge: CursorBridgeApi
  }
}

export {}
