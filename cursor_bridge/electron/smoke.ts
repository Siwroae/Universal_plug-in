import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { app, type BrowserWindow } from 'electron'
import type { HealthPayload, ModelInfo } from '../shared/protocol.js'
import type { GatewayHost } from './gateway-host.js'
import type { LogStore } from './log-store.js'

export interface SmokeBaseOptions {
  host: GatewayHost
  logs: LogStore
  version: string
  mode: 'mock' | 'cursor'
  outDir: string
  /** S1: every `/v1/*` call has to present this bearer token. */
  token: string
  /** P0: lets the UI smoke assert the renderer never hit `did-fail-load`. */
  getRendererFailure?: () => string | null
}

export interface SmokeOptions extends SmokeBaseOptions {
  window: BrowserWindow
}

export interface SmokeCheck {
  name: string
  ok: boolean
  detail?: string
}

export interface SmokeResult {
  ok: boolean
  headless: boolean
  mode: 'mock' | 'cursor'
  version: string
  gatewayPort: number | null
  baseUrl: string | null
  checks: SmokeCheck[]
  screenshot: string | null
  ui?: { title: string; appMounted: boolean; showsRunning: boolean }
  generatedAt: string
}

/** Core checks: shell <-> gateway child integration over real HTTP. */
async function runCoreChecks(
  options: SmokeBaseOptions,
  checks: SmokeCheck[],
): Promise<{ content: string; baseUrl: string | null; health: HealthPayload | null }> {
  const { host, logs } = options
  const check = (name: string, ok: boolean, detail?: string): void => {
    checks.push({ name, ok, ...(detail ? { detail } : {}) })
    const message = `smoke ${ok ? 'ok' : 'FAIL'}: ${name}`
    if (ok) logs.info('app', message, detail)
    else logs.error('app', message, detail)
  }

  const running = await waitFor(() => host.isRunning, 25_000)
  check('gateway running', running, host.state.error ?? undefined)

  // P0 (E2): the packaged shell must find the renderer through app.getAppPath().
  // Resolving it relative to __dirname pointed into app.asar.unpacked and the
  // window silently stayed hidden.
  const rendererEntry = join(app.getAppPath(), 'dist-renderer', 'index.html')
  let rendererOk = false
  let rendererDetail = rendererEntry
  try {
    const html = readFileSync(rendererEntry, 'utf8')
    rendererOk = html.includes('id="app"') && html.includes('assets/index-')
  } catch (error) {
    rendererDetail = `${rendererEntry}: ${String(error)}`
  }
  check('renderer entry readable via app.getAppPath', rendererOk, rendererDetail)

  const baseUrl = host.baseUrl
  check('gateway base url', Boolean(baseUrl), baseUrl ?? undefined)
  if (!baseUrl) return { content: '', baseUrl, health: null }

  const authHeaders = { Authorization: `Bearer ${options.token}` }
  const health = await getJson<HealthPayload>(`${baseUrl}/health`)
  check('health ping', health !== null, JSON.stringify(health?.stats ?? {}))
  check('health mode', health?.mode === options.mode, String(health?.mode))

  const models = await getJson<{ data: ModelInfo[] }>(`${baseUrl}/v1/models`, authHeaders)
  check('models list', Array.isArray(models?.data) && models.data.length > 0, `${models?.data?.length ?? 0} model(s)`)
  try {
    const viaShell = await host.listModels()
    check('shell listModels uses local token', viaShell.length > 0, `${viaShell.length} model(s)`)
  } catch (error) {
    check('shell listModels uses local token', false, (error as Error).message)
  }
  const modelId = models?.data?.[0]?.id

  const nonStream = await postJson(`${baseUrl}/v1/chat/completions`, authHeaders, {
    model: modelId,
    messages: [{ role: 'user', content: 'smoke: 你好 Cursor Bridge' }],
    stream: false,
  })
  const content: string = nonStream?.choices?.[0]?.message?.content ?? ''
  check(
    'non-stream completion',
    nonStream?.object === 'chat.completion' && typeof content === 'string' && content.length > 0,
    String(content).slice(0, 80),
  )
  check('usage present', typeof nonStream?.usage?.total_tokens === 'number', JSON.stringify(nonStream?.usage ?? {}))

  const streamResponse = await fetch(`${baseUrl}/v1/chat/completions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders },
    body: JSON.stringify({
      model: modelId,
      messages: [{ role: 'user', content: 'smoke: 你好 Cursor Bridge' }],
      stream: true,
      stream_options: { include_usage: true },
    }),
  })
  const streamText = await streamResponse.text()
  const chunks = streamText
    .split('\n')
    .filter((line) => line.startsWith('data: ') && line.trim() !== 'data: [DONE]')
    .map((line) => {
      try {
        return JSON.parse(line.slice(6))
      } catch {
        return null
      }
    })
    .filter(Boolean)
  const streamedContent = chunks.map((chunk) => chunk.choices?.[0]?.delta?.content ?? '').join('')
  check('sse content-type', (streamResponse.headers.get('content-type') ?? '').includes('text/event-stream'))
  check('sse chunks', chunks.length >= 3, `${chunks.length} chunk(s)`)
  check('sse done marker', streamText.includes('data: [DONE]'))
  check('sse content matches', streamedContent === content, `${streamedContent.length} chars`)
  check('sse finish reason', chunks.some((chunk) => chunk.choices?.[0]?.finish_reason === 'stop'))
  check('sse usage chunk', chunks.some((chunk) => chunk.usage?.total_tokens > 0))

  const unsupported = await fetch(`${baseUrl}/v1/embeddings`, {
    method: 'POST',
    headers: authHeaders,
    body: '{}',
  })
  check('unsupported endpoint -> 501', unsupported.status === 501, String(unsupported.status))

  const allLogs = logs.list()
  const childLogs = allLogs.filter((entry) => entry.scope !== 'app')
  check('shell log ring buffer', allLogs.length > 0, `${allLogs.length} line(s)`)
  if (process.env.CURSOR_BRIDGE_CHILD_INHERIT_STDIO === '1') {
    // Piped stdio is unavailable in confined sessions: the child writes to the
    // inherited console and the shell has nothing to parse.
    check('child log forwarding skipped (inherited stdio)', true, 'CURSOR_BRIDGE_CHILD_INHERIT_STDIO=1')
  } else {
    check('gateway logs ingested by the shell', childLogs.length > 0, `${childLogs.length} line(s)`)
  }
  return { content, baseUrl, health }
}

/**
 * Headless smoke: no window. Proves the Electron shell boots, decrypts settings,
 * spawns the gateway child (`electron.exe + ELECTRON_RUN_AS_NODE=1`), performs
 * the ready handshake and talks HTTP/SSE to it. Used by `scripts/smoke-headless.mjs`
 * in environments where Chromium cannot create a window.
 */
export async function runHeadlessSmoke(options: SmokeBaseOptions): Promise<SmokeResult> {
  mkdirSync(options.outDir, { recursive: true })
  const checks: SmokeCheck[] = []
  const { baseUrl } = await runCoreChecks(options, checks)
  const result: SmokeResult = {
    ok: checks.every((entry) => entry.ok),
    headless: true,
    mode: options.mode,
    version: options.version,
    gatewayPort: options.host.state.port,
    baseUrl,
    checks,
    screenshot: null,
    generatedAt: new Date().toISOString(),
  }
  writeFileSync(join(options.outDir, 'smoke-headless-result.json'), JSON.stringify(result, null, 2), 'utf8')
  report(options.logs, result, 'smoke-headless-result.json')
  return result
}

/** Full smoke: window rendering, UI assertions, screenshot + core checks. */
export async function runSmoke(options: SmokeOptions): Promise<SmokeResult> {
  const { window } = options
  const checks: SmokeCheck[] = []
  const ui = { title: '', appMounted: false, showsRunning: false }
  mkdirSync(options.outDir, { recursive: true })

  try {
    ui.title = await window.webContents.executeJavaScript('document.title', true)
    ui.appMounted = await window.webContents.executeJavaScript(
      "!!document.querySelector('#app') && document.querySelector('#app').childElementCount > 0",
      true,
    )
    ui.showsRunning = await window.webContents.executeJavaScript(
      "document.body.innerText.includes('运行中')",
      true,
    )
  } catch (error) {
    checks.push({ name: 'renderer script bridge', ok: false, detail: String(error) })
  }
  checks.push({ name: 'window visible', ok: window.isVisible() })
  checks.push({ name: 'renderer mounted', ok: ui.appMounted, detail: ui.title })
  checks.push({ name: 'ui shows running gateway', ok: ui.showsRunning })

  // P0: a failed load must be impossible to miss (and impossible to pass CI).
  const loadFailure = options.getRendererFailure?.() ?? null
  checks.push({
    name: 'renderer loaded without did-fail-load',
    ok: loadFailure === null,
    ...(loadFailure ? { detail: loadFailure } : {}),
  })
  try {
    const url = window.webContents.getURL()
    checks.push({
      name: 'renderer url points at dist-renderer/index.html',
      ok: url.includes('dist-renderer/index.html'),
      detail: url,
    })
  } catch (error) {
    checks.push({ name: 'renderer url points at dist-renderer/index.html', ok: false, detail: String(error) })
  }

  const { baseUrl } = await runCoreChecks(options, checks)

  await delay(1200)
  let screenshot: string | null = null
  try {
    const image = await window.webContents.capturePage()
    screenshot = join(options.outDir, 'ui.png')
    writeFileSync(screenshot, image.toPNG())
    checks.push({ name: 'screenshot captured', ok: true, detail: screenshot })
  } catch (error) {
    checks.push({ name: 'screenshot captured', ok: false, detail: String(error) })
  }

  const result: SmokeResult = {
    ok: checks.every((entry) => entry.ok),
    headless: false,
    mode: options.mode,
    version: options.version,
    gatewayPort: options.host.state.port,
    baseUrl,
    checks,
    screenshot,
    ui,
    generatedAt: new Date().toISOString(),
  }
  writeFileSync(join(options.outDir, 'smoke-result.json'), JSON.stringify(result, null, 2), 'utf8')
  report(options.logs, result, 'smoke-result.json')
  return result
}

function report(logs: LogStore, result: SmokeResult, file: string): void {
  const summary = {
    ok: result.ok,
    file,
    failed: result.checks.filter((entry) => !entry.ok).map((entry) => entry.name),
  }
  if (result.ok) logs.info('app', 'smoke finished', summary)
  else logs.error('app', 'smoke finished with failures', summary)
}

async function getJson<T>(url: string, headers: Record<string, string> = {}): Promise<T | null> {
  try {
    const response = await fetch(url, { headers, signal: AbortSignal.timeout(15_000) })
    if (!response.ok) return null
    return (await response.json()) as T
  } catch {
    return null
  }
}

async function postJson(
  url: string,
  authHeaders: Record<string, string>,
  body: unknown,
): Promise<any> {
  try {
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(60_000),
    })
    if (!response.ok) return null
    return await response.json()
  } catch {
    return null
  }
}

async function waitFor(predicate: () => boolean, timeoutMs: number): Promise<boolean> {
  const startedAt = Date.now()
  while (Date.now() - startedAt < timeoutMs) {
    if (predicate()) return true
    await delay(200)
  }
  return predicate()
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms)
    timer.unref?.()
  })
}
