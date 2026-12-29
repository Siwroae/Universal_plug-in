import {
  app,
  BrowserWindow,
  clipboard,
  dialog,
  ipcMain,
  Menu,
  nativeImage,
  shell,
  Tray,
} from 'electron'
import { appendFileSync, existsSync, mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import type { ApiResult, AppState, LogEntry, ModelInfo } from '../shared/protocol.js'
import { IPC } from '../shared/protocol.js'
import { currentConfig, isMockMode, readStoredConfig, writeStoredConfig } from './config.js'
import { GatewayHost, type GatewayRuntime } from './gateway-host.js'
import { LogStore } from './log-store.js'
import {
  clearApiKey,
  loadApiKey,
  loadOrCreateGatewayToken,
  readKeyState,
  saveApiKey,
  secretsFilePath,
  type LoadedKey,
} from './secrets.js'

const moduleDir = dirname(fileURLToPath(import.meta.url))
const APP_VERSION = app.getVersion()
const MOCK_MODE = isMockMode()
const SMOKE = process.argv.includes('--smoke') || process.env.CURSOR_BRIDGE_SMOKE === '1'
const SILENT = process.env.CURSOR_BRIDGE_SILENT === '1'

/**
 * P0-2: a boot breadcrumb that exists *before* `app.whenReady()`.
 *
 * The user-reported failure exited with 0x80000003 before `userData` was even
 * created, so nothing in the normal log could explain it. This file records how
 * far startup got (`%LOCALAPPDATA%\CursorBridge\boot.log`, falling back to
 * %TEMP%) and survives a hard Chromium abort.
 */
const bootLogPath = (() => {
  const base = process.env.LOCALAPPDATA ?? process.env.TEMP ?? process.cwd()
  return join(base, 'CursorBridge', 'boot.log')
})()

function bootLog(message: string, detail?: unknown): void {
  const line = `${new Date().toISOString()} ${message}${
    detail === undefined ? '' : ` ${safeJson(detail)}`
  }\n`
  try {
    mkdirSync(dirname(bootLogPath), { recursive: true })
    appendFileSync(bootLogPath, line, 'utf8')
  } catch {
    /* the breadcrumb must never throw */
  }
}

function safeJson(value: unknown): string {
  try {
    return typeof value === 'string' ? value : JSON.stringify(value)
  } catch {
    return String(value)
  }
}

/** Optional extra Chromium switches for diagnostics, e.g. `--disable-gpu`. */
const extraSwitches = (process.env.CURSOR_BRIDGE_CHROMIUM_ARGS ?? '')
  .split(/\s+/)
  .filter(Boolean)
for (const flag of extraSwitches) {
  if (flag.startsWith('--')) app.commandLine.appendSwitch(flag.slice(2))
}

bootLog('main-loaded', {
  version: APP_VERSION,
  packaged: app.isPackaged,
  appPath: app.getAppPath(),
  argv: process.argv,
  mock: MOCK_MODE,
  smoke: SMOKE,
  electron: process.versions.electron,
  chrome: process.versions.chrome,
  node: process.versions.node,
  extraSwitches,
})

// P0-2: never die silently. Everything below funnels unexpected failures into
// the boot log (and, outside smoke runs, one dialog) so a crash is reportable.
process.on('uncaughtException', (error) => {
  bootLog('uncaughtException', error?.stack ?? String(error))
  try {
    if (mainWindow && !mainWindow.isDestroyed()) mainWindow.show()
  } catch {
    /* ignore */
  }
  if (!SILENT) {
    try {
      dialog.showErrorBox('Cursor Bridge 启动失败', `${error?.stack ?? String(error)}\n\n日志：${bootLogPath}`)
    } catch {
      /* ignore */
    }
  }
})

process.on('unhandledRejection', (reason) => {
  bootLog('unhandledRejection', reason instanceof Error ? reason.stack : String(reason))
})

let logs = new LogStore(null)
let host: GatewayHost
let mainWindow: BrowserWindow | null = null
let tray: Tray | null = null
let apiKeyCache: LoadedKey = { key: null, error: null }
let gatewayToken = ''
let gatewayTokenError: string | null = null
/** P0: set when the renderer fails to load; surfaced in logs and the smoke report. */
let rendererFailure: string | null = null
let modelsCache: ModelInfo[] = []
let quitting = false
let logFile = ''

if (!app.requestSingleInstanceLock()) {
  bootLog('single-instance-lock-denied')
  app.quit()
} else {
  bootLog('single-instance-lock-acquired')
  app.on('second-instance', () => {
    if (!mainWindow) return
    if (mainWindow.isMinimized()) mainWindow.restore()
    mainWindow.show()
    mainWindow.focus()
  })
  // Chromium helper (GPU/utility) crashes: log them, and keep the window alive.
  app.on('child-process-gone', (_event, details) => {
    bootLog('child-process-gone', details)
    if (details.reason !== 'clean-exit') {
      try {
        if (mainWindow && !mainWindow.isDestroyed()) mainWindow.show()
      } catch {
        /* ignore */
      }
    }
  })
  void bootstrap().catch((error: unknown) => {
    bootLog('bootstrap-failed', error instanceof Error ? error.stack : String(error))
    if (!SILENT) {
      try {
        dialog.showErrorBox(
          'Cursor Bridge 启动失败',
          `${error instanceof Error ? error.stack ?? error.message : String(error)}\n\n日志：${bootLogPath}`,
        )
      } catch {
        /* ignore */
      }
    }
    app.quit()
  })
}

async function bootstrap(): Promise<void> {
  bootLog('waiting-for-ready')
  await app.whenReady()
  bootLog('app-ready')
  const userData = app.getPath('userData')
  logFile = join(userData, 'logs', 'cursor-bridge.log')
  mkdirSync(dirname(logFile), { recursive: true })
  bootLog('userdata-ready', { userData, logFile })

  logs = new LogStore(logFile)
  host = new GatewayHost(logs)
  host.onStateChange((state) => {
    void buildState().then((nextState) => {
      mainWindow?.webContents.send(IPC.stateChanged, nextState)
    })
    logs.debug('app', 'gateway state', { status: state.status, port: state.port })
  })

  apiKeyCache = MOCK_MODE ? { key: null, error: null } : await loadApiKey()
  if (apiKeyCache.key) logs.addSecret(apiKeyCache.key)

  // S1: every /v1/* call needs this token; it is generated once per profile
  // and protected exactly like the Cursor key (DPAPI blob).
  const tokenInfo = await loadOrCreateGatewayToken()
  gatewayToken = tokenInfo.token
  gatewayTokenError = tokenInfo.error
  logs.addSecret(gatewayToken)
  if (tokenInfo.error) logs.warn('app', 'gateway token is not persisted', tokenInfo.error)
  else logs.info('app', 'gateway token ready', { created: tokenInfo.created, length: gatewayToken.length })

  logs.info('app', 'Cursor Bridge starting', {
    version: APP_VERSION,
    mockMode: MOCK_MODE,
    packaged: app.isPackaged,
    userData,
    electron: process.versions.electron ?? null,
    node: process.versions.node,
    chrome: process.versions.chrome ?? null,
  })

  registerIpc()

  if (MOCK_MODE || apiKeyCache.key) {
    await startGatewayQuietly('startup')
  } else {
    logs.warn('app', '没有 API Key，网关保持停止状态；请先保存 Cursor API Key')
  }

  if (process.env.CURSOR_BRIDGE_SMOKE_HEADLESS === '1') {
    // Some confined environments cannot create a Chromium window at all; this
    // mode still proves the shell boots and drives the gateway child process.
    void import('./smoke.js')
      .then(({ runHeadlessSmoke }) =>
        runHeadlessSmoke({
          host,
          logs,
          version: APP_VERSION,
          mode: MOCK_MODE ? 'mock' : 'cursor',
          outDir: smokeOutDir(),
          token: gatewayToken,
        }),
      )
      .then((result) => {
        process.exitCode = result.ok ? 0 : 1
      })
      .catch((error: unknown) => {
        logs.error('app', 'headless smoke failed', error)
        process.exitCode = 1
      })
      .finally(() => app.quit())
    return
  }

  createWindow()
  if (!SMOKE && !SILENT) setupTray()
}

/**
 * Last-resort 16×16 solid blue square.
 * Normal startups never show this: the tray PNGs ship inside the app.
 */
const EMBEDDED_TRAY_FALLBACK_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAAGUlEQVR4nGOwbvr2nxLMMGrAqAGjBgwXAwCGGLIfFYFKqwAAAABJRU5ErkJggg==',
  'base64',
)

/**
 * Notification-area icon (arch bridge, readable at 16px and 32px).
 *
 * `build/icon.ico` stays the window/exe icon. It is a single 256×256 image,
 * electron-builder does not pack `build/` into resources/app, and the tray
 * would blur it. Runtime files are the crisp PNGs:
 *   - dist-node/electron/tray-icon-16.png  (copied by postbuild; `files` already ships dist-node)
 *   - dist-node/electron/tray-icon-32.png
 *   - electron/tray-icon-16.png and tray-icon-32.png (also listed in electron-builder.yml)
 * `app.getAppPath()` is the project root in dev and `resources/app` when packaged.
 */
function loadTrayPng(dir: string, name: string): Electron.NativeImage | null {
  const file = join(dir, name)
  if (!existsSync(file)) return null
  const image = nativeImage.createFromPath(file)
  return image.isEmpty() ? null : image
}

function trayIconImage(): Electron.NativeImage {
  const dirs = [
    join(app.getAppPath(), 'dist-node', 'electron'),
    join(app.getAppPath(), 'electron'),
  ]
  for (const dir of dirs) {
    const img16 = loadTrayPng(dir, 'tray-icon-16.png')
    const img32 = loadTrayPng(dir, 'tray-icon-32.png')
    const base = img16 ?? img32
    if (!base) continue
    // 16 DIP for the notification area; 32px bitmap for 200% displays.
    const icon = (img16 ?? base).resize({ width: 16, height: 16, quality: 'best' })
    const hi = (img32 ?? base).resize({ width: 32, height: 32, quality: 'best' })
    icon.addRepresentation({
      scaleFactor: 2,
      dataURL: hi.toDataURL(),
    })
    return icon
  }
  logs.warn('app', 'tray icon files missing; using embedded blue fallback')
  return nativeImage.createFromBuffer(EMBEDDED_TRAY_FALLBACK_PNG)
}

function showMainWindow(): void {
  if (!mainWindow || mainWindow.isDestroyed()) {
    createWindow()
    return
  }
  if (mainWindow.isMinimized()) mainWindow.restore()
  mainWindow.show()
  mainWindow.focus()
}

/** M7: keep the gateway alive when the window is closed. */
function setupTray(): void {
  if (tray) return
  tray = new Tray(trayIconImage())
  tray.setToolTip('Cursor Bridge — 关窗后网关仍在托盘运行')
  tray.setContextMenu(
    Menu.buildFromTemplate([
      {
        label: '显示主窗口',
        click: () => showMainWindow(),
      },
      { type: 'separator' },
      {
        label: '退出（停止网关）',
        // Do not set `quitting` here — `before-quit` owns that flag and must
        // still run host.dispose() before app.exit().
        click: () => app.quit(),
      },
    ]),
  )
  tray.on('double-click', () => showMainWindow())
}

function smokeOutDir(): string {
  return process.env.CURSOR_BRIDGE_SMOKE_OUT ?? join(app.getPath('temp'), 'cursor-bridge-smoke')
}

/**
 * P0-2: the renderer must be resolved through `app.getAppPath()`, not `__dirname`.
 *
 * `asarUnpack: dist-node/**\/*` makes this file run from
 * `resources/app.asar.unpacked/dist-node/electron/`, so a relative
 * `../../dist/renderer/index.html` pointed outside the archive. Worse, the
 * renderer used to be built into `dist/renderer` — and `dist` is
 * electron-builder's output directory, which is excluded from the package, so
 * the UI was never shipped at all. It now builds into `dist-renderer/` and is
 * resolved through `app.getAppPath()` (project root in dev,
 * `resources/app.asar` when packaged; Electron's patched fs reads it inside the
 * archive).
 */
function rendererEntry(): string {
  return join(app.getAppPath(), 'dist-renderer', 'index.html')
}

/** Preload is unpacked with the rest of `dist-node`; fall back to the asar path. */
function resolvePreload(): string {
  const candidates = [
    join(moduleDir, 'preload.cjs'),
    join(app.getAppPath(), 'dist-node', 'electron', 'preload.cjs'),
  ]
  return candidates.find((candidate) => existsSync(candidate)) ?? candidates[0]
}

function rendererErrorPage(detail: string): string {
  const safe = detail
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  const html = `<!doctype html><meta charset="utf-8"><title>Cursor Bridge</title>
<body style="font-family:Segoe UI,Microsoft YaHei,sans-serif;background:#0f151c;color:#e7ecf2;padding:32px">
<h2 style="color:#ff9a9a">界面加载失败</h2>
<p>渲染进程没有加载成功，但网关进程仍在运行。</p>
<pre style="white-space:pre-wrap;background:#141b24;border:1px solid #23303e;border-radius:8px;padding:12px">${safe}</pre>
<p>日志：<code>${logs.list().length > 0 ? '见「日志」页或 userData\\logs\\cursor-bridge.log' : 'userData\\logs\\cursor-bridge.log'}</code></p>
</body>`
  return `data:text/html;charset=utf-8,${encodeURIComponent(html)}`
}

function createWindow(): void {
  const preload = resolvePreload()
  const win = new BrowserWindow({
    width: 1200,
    height: 840,
    minWidth: 980,
    minHeight: 640,
    show: false,
    backgroundColor: '#0f151c',
    autoHideMenuBar: true,
    title: 'Cursor Bridge',
    webPreferences: {
      preload,
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
    },
  })
  mainWindow = win
  win.once('ready-to-show', () => win.show())
  // M7: closing the window hides to tray; the gateway keeps running until Quit.
  win.on('close', (event) => {
    if (quitting || SMOKE || SILENT) return
    event.preventDefault()
    win.hide()
    logs.info('app', 'window hidden to tray; gateway still running')
  })
  win.on('closed', () => {
    if (mainWindow === win) mainWindow = null
  })
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))

  // P0: never fail silently — a hidden window plus a background process looks
  // like "nothing happens" to the user.
  win.webContents.on('did-fail-load', (_event, code, description, url, isMainFrame) => {
    if (!isMainFrame) return
    rendererFailure = `did-fail-load code=${code} ${description} ${url}`
    bootLog('renderer-failed-load', { code, description, url })
    logs.error('app', 'renderer failed to load', { code, description, url })
    if (!win.isDestroyed()) {
      win.show()
      void win.loadURL(rendererErrorPage(`${code} ${description}\n${url}`))
    }
  })
  win.webContents.on('render-process-gone', (_event, details) => {
    rendererFailure = `render-process-gone ${details.reason} exitCode=${details.exitCode}`
    bootLog('renderer-process-gone', details)
    logs.error('app', 'renderer process gone', details)
    if (!win.isDestroyed()) win.show()
  })
  win.webContents.once('did-finish-load', () => {
    // Belt and braces: even if `ready-to-show` never fires, show the window.
    bootLog('renderer-finished-load', { url: win.webContents.getURL() })
    if (!win.isDestroyed() && !win.isVisible()) win.show()
  })

  const devServerUrl = process.env.CURSOR_BRIDGE_DEV_SERVER_URL
  if (devServerUrl) {
    void win.loadURL(devServerUrl).catch((error: unknown) => {
      rendererFailure = `loadURL failed: ${String(error)}`
      logs.error('app', 'failed to load dev server url', error)
      win.show()
    })
  } else {
    const entry = rendererEntry()
    logs.info('app', 'loading renderer', { entry, appPath: app.getAppPath() })
    void win.loadFile(entry).catch((error: unknown) => {
      rendererFailure = `loadFile failed: ${String(error)}`
      logs.error('app', 'failed to load renderer', { entry, error })
      win.show()
    })
  }

  if (SMOKE) {
    win.webContents.once('did-finish-load', () => {
      void import('./smoke.js')
        .then(({ runSmoke }) =>
          runSmoke({
            window: win,
            host,
            logs,
            version: APP_VERSION,
            mode: MOCK_MODE ? 'mock' : 'cursor',
            outDir: smokeOutDir(),
            token: gatewayToken,
            getRendererFailure: () => rendererFailure,
          }),
        )
        .then((result) => {
          process.exitCode = result.ok ? 0 : 1
        })
        .catch((error: unknown) => {
          logs.error('app', 'smoke failed', error)
          process.exitCode = 1
        })
        .finally(() => app.quit())
    })
  }
}

function gatewayRuntime(): GatewayRuntime {
  const stored = readStoredConfig()
  return {
    mock: MOCK_MODE,
    version: APP_VERSION,
    userDataPath: app.getPath('userData'),
    logFile,
    apiKey: apiKeyCache.key,
    apiToken: gatewayToken,
    defaultModel: stored.defaultModel,
    portPreference: stored.portPreference,
  }
}

async function startGatewayQuietly(reason: string): Promise<void> {
  try {
    await host.start(gatewayRuntime())
    logs.info('app', 'gateway running', { reason, port: host.state.port })
  } catch (error) {
    logs.error('app', 'gateway failed to start', error)
  }
}

async function buildState(): Promise<AppState> {
  const key = await readKeyState(apiKeyCache)
  return {
    app: {
      name: 'Cursor Bridge',
      version: APP_VERSION,
      packaged: app.isPackaged,
      platform: process.platform,
      userDataPath: app.getPath('userData'),
      logFile,
      electron: process.versions.electron ?? '',
      chrome: process.versions.chrome ?? '',
      node: process.versions.node,
    },
    key,
    gateway: { ...host.state, token: gatewayToken, tokenError: gatewayTokenError },
    config: currentConfig(),
    models: modelsCache.slice(),
    stats: host.stats,
    notes: {
      sessionPersistence:
        '会话复用只发生在网关进程内存中：应用或网关重启、切换 API Key 后，历史会话不可恢复，下一次对话会重新创建 Cursor agent（首轮会明显更慢）。',
      security: `API Key 使用 Windows DPAPI（Electron safeStorage）加密保存在 ${secretsFilePath()}，界面与日志只显示末 4 位，所有日志统一脱敏。`,
      dsh: '在 DeepSeek Harness → 设置 → 模型 → 自定义模型 API 中，Base URL 填实际地址，API Key 填「接入 DSH」页的本地令牌（64 位十六进制），模型 id 选 /v1/models 返回的第一个。',
    },
  }
}

function registerIpc(): void {
  ipcMain.handle(IPC.getState, async (): Promise<AppState> => buildState())

  ipcMain.handle(IPC.setApiKey, async (_event, apiKey: unknown): Promise<ApiResult<AppState>> => {
    const value = typeof apiKey === 'string' ? apiKey.trim() : ''
    if (value.length < 8 || /\s/.test(value)) {
      return { ok: false, error: 'API Key 格式不正确（至少 8 个字符，且不能包含空白）' }
    }
    try {
      await saveApiKey(value)
      apiKeyCache = { key: value, error: null }
      logs.addSecret(value)
      logs.info('app', 'API key saved', { tail: value.slice(-4), mockMode: MOCK_MODE })
      if (!MOCK_MODE) {
        await host.stop()
        await host.start(gatewayRuntime())
      }
      return { ok: true, data: await buildState() }
    } catch (error) {
      logs.error('app', 'failed to save API key', error)
      return { ok: false, error: (error as Error).message }
    }
  })

  ipcMain.handle(IPC.clearApiKey, async (): Promise<ApiResult<AppState>> => {
    try {
      await clearApiKey()
      apiKeyCache = { key: null, error: null }
      logs.warn('app', 'API key cleared')
      await host.stop()
      return { ok: true, data: await buildState() }
    } catch (error) {
      logs.error('app', 'failed to clear API key', error)
      return { ok: false, error: (error as Error).message }
    }
  })

  ipcMain.handle(IPC.startGateway, async (): Promise<ApiResult<AppState>> => {
    try {
      if (host.isRunning) return { ok: true, data: await buildState() }
      await host.start(gatewayRuntime())
      return { ok: true, data: await buildState() }
    } catch (error) {
      return { ok: false, error: (error as Error).message }
    }
  })

  ipcMain.handle(IPC.stopGateway, async (): Promise<ApiResult<AppState>> => {
    try {
      await host.stop()
      return { ok: true, data: await buildState() }
    } catch (error) {
      return { ok: false, error: (error as Error).message }
    }
  })

  ipcMain.handle(IPC.restartGateway, async (): Promise<ApiResult<AppState>> => {
    try {
      await host.restart(gatewayRuntime())
      return { ok: true, data: await buildState() }
    } catch (error) {
      return { ok: false, error: (error as Error).message }
    }
  })

  ipcMain.handle(IPC.listModels, async (): Promise<ApiResult<ModelInfo[]>> => {
    if (!host.isRunning) return { ok: false, error: '网关未运行，请先启动网关' }
    try {
      modelsCache = await host.listModels()
      logs.info('app', 'models refreshed', { count: modelsCache.length })
      return { ok: true, data: modelsCache }
    } catch (error) {
      logs.error('app', 'failed to list models', error)
      return { ok: false, error: (error as Error).message }
    }
  })

  ipcMain.handle(
    IPC.setDefaultModel,
    async (_event, model: unknown): Promise<ApiResult<AppState>> => {
      const value = typeof model === 'string' ? model.trim() : ''
      if (!value) return { ok: false, error: '模型 id 不能为空' }
      writeStoredConfig({ defaultModel: value })
      if (host.isRunning) {
        try {
          await host.setDefaultModel(value)
        } catch (error) {
          logs.warn('app', 'gateway rejected default model update', error)
        }
      }
      logs.info('app', 'default model updated', { model: value })
      return { ok: true, data: await buildState() }
    },
  )

  ipcMain.handle(IPC.setPort, async (_event, port: unknown): Promise<ApiResult<AppState>> => {
    const value = typeof port === 'number' ? Math.floor(port) : Number.parseInt(String(port ?? ''), 10)
    if (!Number.isFinite(value) || value < 0 || value > 65535) {
      return { ok: false, error: '端口必须在 0-65535 之间（0 表示自动选择）' }
    }
    writeStoredConfig({ portPreference: value })
    logs.info('app', 'port preference updated', { port: value })
    if (host.isRunning) {
      try {
        await host.restart(gatewayRuntime())
      } catch (error) {
        return { ok: false, error: (error as Error).message }
      }
    }
    return { ok: true, data: await buildState() }
  })

  ipcMain.handle(IPC.getLogs, async (): Promise<LogEntry[]> => logs.list())
  ipcMain.handle(IPC.clearLogs, async (): Promise<ApiResult<true>> => {
    logs.clear()
    return { ok: true, data: true }
  })
  ipcMain.handle(IPC.copyText, async (_event, text: unknown): Promise<ApiResult<true>> => {
    clipboard.writeText(typeof text === 'string' ? text : String(text ?? ''))
    return { ok: true, data: true }
  })
  ipcMain.handle(IPC.openLogFile, async (): Promise<ApiResult<true>> => {
    if (logFile) shell.showItemInFolder(logFile)
    return { ok: true, data: true }
  })
  ipcMain.handle(IPC.clearSessions, async (): Promise<ApiResult<true>> => {
    if (!host.isRunning) return { ok: false, error: '网关未运行' }
    try {
      await host.clearSessions()
      return { ok: true, data: true }
    } catch (error) {
      return { ok: false, error: (error as Error).message }
    }
  })
}

app.on('window-all-closed', () => {
  // M7: with a tray icon the app stays resident; smoke/silent still quit.
  if (SMOKE || SILENT || !tray) app.quit()
})

app.on('before-quit', (event) => {
  if (quitting) return
  event.preventDefault()
  quitting = true
  try {
    tray?.destroy()
  } catch {
    /* ignore */
  }
  tray = null
  logs.info('app', 'shutting down')
  let finished = false
  const finish = (): void => {
    if (finished) return
    finished = true
    const code = Number(process.exitCode)
    app.exit(Number.isFinite(code) ? code : 0)
  }
  // Keep this timer referenced so the safety exit still runs if dispose hangs.
  const timer = setTimeout(finish, 5000)
  const stopping = typeof host === 'undefined' ? Promise.resolve() : host.dispose()
  void stopping
    .catch((error: unknown) => logs.error('app', 'failed to stop gateway', error))
    .finally(() => {
      clearTimeout(timer)
      finish()
    })
})
