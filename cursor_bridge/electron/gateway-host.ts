import { execFile, spawn, type ChildProcess } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { existsSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { app } from 'electron'
import type { GatewayState, GatewayStats, HealthPayload, ModelInfo } from '../shared/protocol.js'
import { redact } from '../shared/redact.js'
import type { LogStore } from './log-store.js'

export interface GatewayRuntime {
  mock: boolean
  version: string
  userDataPath: string
  logFile: string
  /** Plaintext key; only ever placed in the child's environment. */
  apiKey: string | null
  /** Local bearer token every /v1/* call must present (S1). */
  apiToken: string
  defaultModel: string
  portPreference: number
}

export interface ReadyPayload {
  port: number
  host: string
  mode: 'mock' | 'cursor'
  defaultModel: string
  version: string
  pid: number
  startedAt: number
}

const READY_PREFIX = 'CURSOR_BRIDGE_READY '

/**
 * Owns the gateway child process (architecture B from the feasibility study):
 * an Electron shell plus an isolated node process running the HTTP gateway.
 *
 * The child is started with `ELECTRON_RUN_AS_NODE=1` and `process.execPath`, so
 * no second Node runtime has to be shipped. Handshake: the child writes a ready
 * file *and* one stdout line — the file path works even when stdio is inherited
 * (which is what the sandboxed smoke test needs).
 */
export class GatewayHost {
  private child: ChildProcess | null = null
  private controlToken: string | null = null
  private port = 0
  private statsValue: GatewayStats | null = null
  private stateValue: GatewayState = {
    status: 'stopped',
    port: null,
    baseUrl: null,
    pid: null,
    startedAt: null,
    error: null,
    mode: 'mock',
    portPreference: 0,
    requestedPort: null,
    token: '',
    tokenError: null,
  }

  private readonly listeners = new Set<(state: GatewayState) => void>()
  private readonly logs: LogStore
  private healthTimer: NodeJS.Timeout | null = null
  private healthFailures = 0
  private stdoutBuffer = ''
  private stderrTail: string[] = []
  private pendingReady: ((payload: ReadyPayload) => void) | null = null
  private stopping = false

  constructor(logs: LogStore) {
    this.logs = logs
  }

  get state(): GatewayState {
    return { ...this.stateValue }
  }

  get stats(): GatewayStats | null {
    return this.statsValue ? { ...this.statsValue } : null
  }

  get baseUrl(): string | null {
    return this.port > 0 ? `http://127.0.0.1:${this.port}` : null
  }

  get isRunning(): boolean {
    return this.stateValue.status === 'running'
  }

  onStateChange(listener: (state: GatewayState) => void): () => void {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  private setState(patch: Partial<GatewayState>): void {
    this.stateValue = { ...this.stateValue, ...patch }
    for (const listener of this.listeners) {
      try {
        listener(this.state)
      } catch (error) {
        this.logs.warn('app', 'state listener failed', error)
      }
    }
  }

  private gatewayEntry(): string {
    // Packaged: resources/gateway mirrors the repo layout (dist-node/gateway +
    // dist-node/shared + staged node_modules), see scripts/stage-gateway.mjs.
    return app.isPackaged
      ? join(process.resourcesPath, 'gateway', 'dist-node', 'gateway', 'server.js')
      : join(app.getAppPath(), 'dist-node', 'gateway', 'server.js')
  }

  async start(runtime: GatewayRuntime): Promise<void> {
    if (this.child) {
      // Health failures can flip status to error while the child is still alive.
      // Recover when /health answers again; otherwise refuse to pretend we started.
      if (this.stateValue.status === 'error') {
        const health = await this.pollHealth(true)
        if (health) {
          this.healthFailures = 0
          this.setState({
            status: 'running',
            error: null,
            port: this.port,
            baseUrl: this.port > 0 ? `http://127.0.0.1:${this.port}` : null,
            pid: this.child.pid ?? null,
          })
          this.logs.info('app', 'gateway recovered after health failures')
          return
        }
        throw new Error('网关进程仍在但无响应，请先停止再启动')
      }
      // starting/stopping still have a live child, but the gateway is not up.
      // Returning here used to make IPC report success and the UI toast “已启动”.
      if (this.stateValue.status === 'starting') {
        throw new Error('网关正在启动，请稍候')
      }
      if (this.stateValue.status === 'stopping') {
        throw new Error('网关正在停止，请先等停止完成再启动')
      }
      this.logs.debug('app', 'gateway start ignored, already running')
      return
    }
    const entry = this.gatewayEntry()
    if (!existsSync(entry)) {
      const message = `网关入口不存在：${entry}（请先运行 npm run build:node）`
      this.setState({ status: 'error', error: message })
      throw new Error(message)
    }

    this.stopping = false
    this.stderrTail = []
    this.healthFailures = 0
    this.controlToken = randomUUID()
    this.setState({
      status: 'starting',
      error: null,
      port: null,
      baseUrl: null,
      pid: null,
      startedAt: null,
      mode: runtime.mock ? 'mock' : 'cursor',
      portPreference: runtime.portPreference,
      requestedPort: null,
      token: runtime.apiToken,
    })

    const readyFile = join(runtime.userDataPath, 'gateway-ready.json')
    try {
      rmSync(readyFile, { force: true })
    } catch {
      /* best effort */
    }

    const env: NodeJS.ProcessEnv = {
      ...process.env,
      ELECTRON_RUN_AS_NODE: '1',
      CURSOR_BRIDGE_MOCK: runtime.mock ? '1' : '0',
      CURSOR_BRIDGE_CONTROL_TOKEN: this.controlToken,
      CURSOR_BRIDGE_API_TOKEN: runtime.apiToken,
      CURSOR_BRIDGE_VERSION: runtime.version,
      CURSOR_BRIDGE_DEFAULT_MODEL: runtime.defaultModel,
    }
    delete env.CURSOR_API_KEY
    if (!runtime.mock && runtime.apiKey) env.CURSOR_API_KEY = runtime.apiKey

    const args = [
      entry,
      '--port',
      String(runtime.portPreference),
      '--host',
      '127.0.0.1',
      '--ready-file',
      readyFile,
      '--log-file',
      runtime.logFile,
      '--parent-pid',
      String(process.pid),
      '--workspace-dir',
      join(runtime.userDataPath, 'workspace'),
      '--version',
      runtime.version,
    ]
    if (runtime.defaultModel) args.push('--default-model', runtime.defaultModel)

    const inheritStdio = process.env.CURSOR_BRIDGE_CHILD_INHERIT_STDIO === '1'
    this.logs.info('app', 'starting gateway child', {
      entry,
      mode: runtime.mock ? 'mock' : 'cursor',
      portPreference: runtime.portPreference,
      inheritStdio,
      execPath: process.execPath,
    })

    const child = spawn(process.execPath, args, {
      env,
      stdio: inheritStdio ? ['ignore', 'inherit', 'inherit'] : ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    })
    this.child = child

    const ready = new Promise<ReadyPayload>((resolve, reject) => {
      const timer = setInterval(() => {
        if (!existsSync(readyFile)) return
        try {
          const parsed = JSON.parse(readFileSync(readyFile, 'utf8')) as ReadyPayload
          if (typeof parsed.port === 'number' && parsed.port > 0) {
            clearInterval(timer)
            resolve(parsed)
          }
        } catch {
          /* file being written — retry */
        }
      }, 120)
      timer.unref?.()
      const timeout = setTimeout(() => {
        clearInterval(timer)
        reject(new Error(`网关启动超时（20s）${this.tailHint()}`))
      }, 20_000)
      timeout.unref?.()
      const settle = (payload: ReadyPayload): void => {
        clearInterval(timer)
        clearTimeout(timeout)
        resolve(payload)
      }
      this.pendingReady = settle
      const fail = (error: Error): void => {
        clearInterval(timer)
        clearTimeout(timeout)
        reject(error)
      }
      child.once('error', (error) => fail(new Error(`无法启动网关进程：${error.message}`)))
      child.once('exit', (code, signal) => {
        fail(
          new Error(
            `网关进程在就绪前退出（code=${code ?? 'null'} signal=${signal ?? 'null'}）${this.tailHint()}`,
          ),
        )
      })
    })

    if (!inheritStdio) {
      child.stdout?.setEncoding('utf8')
      child.stdout?.on('data', (chunk: string) => this.onStdout(chunk))
      child.stderr?.setEncoding('utf8')
      child.stderr?.on('data', (chunk: string) => this.onStderr(chunk))
    }
    child.on('exit', (code, signal) => this.onExit(code, signal))

    let payload: ReadyPayload
    try {
      payload = await ready
    } catch (error) {
      this.logs.error('app', 'gateway failed to start', error)
      await this.killChild()
      this.setState({ status: 'error', error: (error as Error).message })
      throw error
    }
    this.pendingReady = null
    this.port = payload.port
    this.logs.info('app', 'gateway reported ready', payload)

    const health = await this.pollHealth(true)
    if (!health) {
      const message = `网关就绪但 /health 不可达${this.tailHint()}`
      this.logs.error('app', message)
      await this.killChild()
      this.setState({ status: 'error', error: message })
      throw new Error(message)
    }

    this.setState({
      status: 'running',
      port: payload.port,
      baseUrl: `http://127.0.0.1:${payload.port}`,
      pid: payload.pid,
      startedAt: payload.startedAt,
      requestedPort: payload.port,
      error: null,
      mode: payload.mode,
    })
    this.startHealthLoop()
  }

  private onStdout(chunk: string): void {
    this.stdoutBuffer += chunk
    let newline = this.stdoutBuffer.indexOf('\n')
    while (newline >= 0) {
      const line = this.stdoutBuffer.slice(0, newline)
      this.stdoutBuffer = this.stdoutBuffer.slice(newline + 1)
      this.handleLine(line)
      newline = this.stdoutBuffer.indexOf('\n')
    }
  }

  private handleLine(rawLine: string): void {
    const line = rawLine.replace(/\r$/, '')
    if (!line.trim()) return
    if (line.startsWith(READY_PREFIX)) {
      try {
        const payload = JSON.parse(line.slice(READY_PREFIX.length)) as ReadyPayload
        this.pendingReady?.(payload)
        this.pendingReady = null
      } catch (error) {
        this.logs.warn('child', 'bad ready line', { line: redact(line), error: String(error) })
      }
      return
    }
    if (this.logs.ingest(line)) return
    this.logs.info('child', line)
  }

  private onStderr(chunk: string): void {
    for (const line of chunk.split(/\r?\n/)) {
      if (!line.trim()) continue
      this.stderrTail.push(line)
      if (this.stderrTail.length > 20) this.stderrTail.shift()
      this.logs.warn('child', line)
    }
  }

  private tailHint(): string {
    if (this.stderrTail.length === 0) return ''
    return ` — ${this.stderrTail.slice(-4).join(' | ')}`
  }

  private onExit(code: number | null, signal: NodeJS.Signals | null): void {
    const wasStopping = this.stopping
    this.cleanupChild()
    if (wasStopping) {
      this.logs.info('app', 'gateway exited', { code, signal })
      return
    }
    const message = `网关进程已退出（code=${code ?? 'null'} signal=${signal ?? 'null'}）${this.tailHint()}`
    this.logs.error('app', message)
    this.setState({ status: 'error', error: message, port: null, baseUrl: null, pid: null })
  }

  private startHealthLoop(): void {
    this.stopHealthLoop()
    this.healthTimer = setInterval(() => {
      void this.pollHealth(false)
    }, 2000)
    this.healthTimer.unref?.()
  }

  private stopHealthLoop(): void {
    if (this.healthTimer) clearInterval(this.healthTimer)
    this.healthTimer = null
  }

  private async pollHealth(strict: boolean, attempts = strict ? 5 : 1): Promise<HealthPayload | null> {
    for (let attempt = 0; attempt < attempts; attempt += 1) {
      try {
        const health = await this.request<HealthPayload>('/health', { method: 'GET' }, 2500)
        this.statsValue = health.stats ?? null
        this.healthFailures = 0
        if (health.port > 0) this.port = health.port
        if (this.child && (this.stateValue.status === 'error' || this.stateValue.status === 'starting')) {
          this.setState({
            status: 'running',
            error: null,
            port: this.port,
            baseUrl: this.port > 0 ? `http://127.0.0.1:${this.port}` : null,
            pid: this.child.pid ?? this.stateValue.pid,
          })
        } else if (this.stateValue.status === 'running' && health.port !== this.stateValue.port) {
          this.setState({ port: health.port, baseUrl: `http://127.0.0.1:${health.port}` })
        }
        return health
      } catch (error) {
        this.healthFailures += 1
        if (attempt === attempts - 1) {
          if (!strict && this.healthFailures >= 3) {
            this.logs.error('app', 'gateway health check failing', error)
            this.setState({
              status: 'error',
              error: `网关无响应（${(error as Error).message}）`,
            })
          }
          return null
        }
        await delay(300)
      }
    }
    return null
  }

  private async request<T>(path: string, init: RequestInit = {}, timeoutMs = 5000): Promise<T> {
    if (this.port <= 0) throw new Error('网关未运行')
    const response = await fetch(`http://127.0.0.1:${this.port}${path}`, {
      ...init,
      signal: AbortSignal.timeout(timeoutMs),
    })
    const text = await response.text()
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}: ${text.slice(0, 500)}`)
    }
    return JSON.parse(text) as T
  }

  private async controlPost(path: string, body: unknown): Promise<unknown> {
    if (!this.controlToken) throw new Error('缺少控制令牌')
    return this.request(path, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-cursor-bridge-control': this.controlToken,
      },
      body: JSON.stringify(body ?? {}),
    })
  }

  async fetchHealth(): Promise<HealthPayload | null> {
    if (this.port <= 0) return null
    try {
      return await this.request<HealthPayload>('/health', { method: 'GET' }, 2500)
    } catch {
      return null
    }
  }

  async listModels(): Promise<ModelInfo[]> {
    // /v1/* requires the local gateway token. The Cursor API key is only for
    // the upstream SDK and must not be sent here.
    const token = this.stateValue.token
    const payload = await this.request<{ data: ModelInfo[] }>(
      '/v1/models',
      {
        method: 'GET',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      },
      15_000,
    )
    return Array.isArray(payload.data) ? payload.data : []
  }

  async clearSessions(): Promise<void> {
    await this.controlPost('/internal/sessions/clear', {})
  }

  async setDefaultModel(model: string): Promise<void> {
    await this.controlPost('/internal/config', { defaultModel: model })
  }

  async stop(): Promise<void> {
    const child = this.child
    this.stopHealthLoop()
    this.statsValue = null
    if (!child) {
      this.setState({ status: 'stopped', port: null, baseUrl: null, pid: null, error: null })
      return
    }
    this.stopping = true
    this.setState({ status: 'stopping' })
    try {
      await this.controlPost('/internal/shutdown', {})
    } catch (error) {
      this.logs.debug('app', 'graceful shutdown request failed', error)
    }
    const exited = await this.waitForExit(child, 3000)
    if (!exited) {
      this.logs.warn('app', 'gateway did not exit in time, terminating')
      await this.killChild()
    }
    this.cleanupChild()
    this.port = 0
    this.setState({
      status: 'stopped',
      port: null,
      baseUrl: null,
      pid: null,
      startedAt: null,
      error: null,
      requestedPort: null,
    })
  }

  async restart(runtime: GatewayRuntime): Promise<void> {
    await this.stop()
    await this.start(runtime)
  }

  async dispose(): Promise<void> {
    this.stopHealthLoop()
    this.stopping = true
    await this.killChild()
    this.cleanupChild()
  }

  private async killChild(): Promise<void> {
    const child = this.child
    if (!child) return
    const pid = child.pid
    try {
      child.kill()
    } catch {
      /* already gone */
    }
    let exited = await this.waitForExit(child, 2000)
    if (!exited && pid) {
      this.logs.warn('app', 'gateway still running, killing process tree', { pid })
      await forceKillTree(pid)
      exited = await waitForPidGone(pid, 3000)
      if (!exited) this.logs.error('app', 'gateway process tree did not exit', { pid })
    }
    this.cleanupChild()
  }

  private waitForExit(child: ChildProcess, timeoutMs: number): Promise<boolean> {
    if (child.exitCode !== null || child.signalCode !== null) return Promise.resolve(true)
    return new Promise<boolean>((resolve) => {
      const timer = setTimeout(() => {
        child.off('exit', onExit)
        resolve(false)
      }, timeoutMs)
      timer.unref?.()
      const onExit = (): void => {
        clearTimeout(timer)
        resolve(true)
      }
      child.once('exit', onExit)
    })
  }

  private cleanupChild(): void {
    this.stopHealthLoop()
    if (this.child) {
      this.child.stdout?.removeAllListeners()
      this.child.stderr?.removeAllListeners()
      this.child.removeAllListeners('exit')
      this.child.removeAllListeners('error')
    }
    this.child = null
    this.port = 0
    this.pendingReady = null
    this.stdoutBuffer = ''
    this.controlToken = null
  }
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms)
    timer.unref?.()
  })
}

/** Windows SIGTERM does not take grandchildren (rg.exe, cursorsandbox.exe) with it. */
function forceKillTree(pid: number): Promise<void> {
  if (process.platform !== 'win32') {
    try {
      process.kill(pid, 'SIGKILL')
    } catch {
      /* already gone */
    }
    return Promise.resolve()
  }
  return new Promise((resolve) => {
    execFile('taskkill', ['/PID', String(pid), '/T', '/F'], { windowsHide: true }, () => resolve())
  })
}

function waitForPidGone(pid: number, timeoutMs: number): Promise<boolean> {
  const started = Date.now()
  return new Promise((resolve) => {
    const tick = (): void => {
      try {
        process.kill(pid, 0)
      } catch {
        resolve(true)
        return
      }
      if (Date.now() - started >= timeoutMs) {
        resolve(false)
        return
      }
      setTimeout(tick, 100)
    }
    tick()
  })
}
