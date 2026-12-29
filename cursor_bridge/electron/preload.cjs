// @ts-check
/**
 * Sandboxed preload: exposes a narrow, typed IPC surface to the renderer.
 *
 * CommonJS on purpose — `webPreferences.sandbox: true` requires it, and it also
 * keeps the renderer away from Node entirely (contextIsolation + no node
 * integration). Channel names mirror `shared/protocol.ts`; `test/preload.test.mjs`
 * asserts the two lists never drift.
 */
const { contextBridge, ipcRenderer } = require('electron')

const CHANNELS = {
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
}

/**
 * @typedef {(state: unknown) => void} StateListener
 */

const api = {
  /** @returns {Promise<any>} */
  getState: () => ipcRenderer.invoke(CHANNELS.getState),
  /** @param {(state: any) => void} listener */
  onStateChanged: (listener) => {
    /** @param {unknown} _event
     *  @param {any} state */
    const handler = (_event, state) => listener(state)
    ipcRenderer.on(CHANNELS.stateChanged, handler)
    return () => {
      ipcRenderer.off(CHANNELS.stateChanged, handler)
    }
  },
  /** @param {string} apiKey */
  setApiKey: (apiKey) => ipcRenderer.invoke(CHANNELS.setApiKey, apiKey),
  clearApiKey: () => ipcRenderer.invoke(CHANNELS.clearApiKey),
  startGateway: () => ipcRenderer.invoke(CHANNELS.startGateway),
  stopGateway: () => ipcRenderer.invoke(CHANNELS.stopGateway),
  restartGateway: () => ipcRenderer.invoke(CHANNELS.restartGateway),
  listModels: () => ipcRenderer.invoke(CHANNELS.listModels),
  /** @param {string} model */
  setDefaultModel: (model) => ipcRenderer.invoke(CHANNELS.setDefaultModel, model),
  /** @param {number} port */
  setPort: (port) => ipcRenderer.invoke(CHANNELS.setPort, port),
  getLogs: () => ipcRenderer.invoke(CHANNELS.getLogs),
  clearLogs: () => ipcRenderer.invoke(CHANNELS.clearLogs),
  /** @param {string} text */
  copyText: (text) => ipcRenderer.invoke(CHANNELS.copyText, text),
  openLogFile: () => ipcRenderer.invoke(CHANNELS.openLogFile),
  clearSessions: () => ipcRenderer.invoke(CHANNELS.clearSessions),
}

contextBridge.exposeInMainWorld('cursorBridge', api)
