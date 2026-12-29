/**
 * Cursor Bridge gateway — CLI entry point.
 *
 * Runs either standalone (`node dist-node/gateway/server.js --port 0`) or as the
 * Electron shell's child process (`electron.exe` + `ELECTRON_RUN_AS_NODE=1`).
 * Binds loopback only and reports its real port through the ready file and one
 * stdout line so the shell never has to guess.
 */
import { writeFileSync } from 'node:fs'
import type { GatewayConfig } from './config.js'
import { loadConfig } from './config.js'
import { createGatewayServer } from './http-server.js'
import { Logger } from './log.js'
import { MockBackend } from './mock-backend.js'
import { CursorBackend } from './cursor-backend.js'
import type { AgentBackend } from './backend.js'

async function main(): Promise<void> {
  const config = loadConfig(process.argv.slice(2), process.env)
  const logger = new Logger({
    file: config.logFile,
    secrets: [config.apiKey, config.apiToken, config.controlToken].filter(
      (value): value is string => typeof value === 'string' && value.length > 0,
    ),
    minLevel: config.mock ? 'debug' : 'info',
  })

  logger.info('gateway', 'starting', {
    mode: config.mock ? 'mock' : 'cursor',
    requestedPort: config.port,
    version: config.version,
    pid: process.pid,
    node: process.versions.node,
    electron: process.versions.electron ?? null,
  })

  const backend: AgentBackend = config.mock
    ? new MockBackend({
        logger,
        forceToolCalls: config.mockToolCalls,
        timeoutMs: config.mockTimeoutMs,
        chunkDelayMs: config.mockChunkDelayMs,
      })
    : new CursorBackend({
        apiKey: config.apiKey ?? '',
        defaultModel: config.defaultModel,
        workspaceDir: config.workspaceDir,
        logger,
        toolHoldTimeoutMs: config.toolHoldTimeoutMs,
      })

  const defaultModel = await resolveDefaultModel(backend, config, logger)

  const server = createGatewayServer({
    backend,
    defaultModel,
    version: config.version,
    host: config.host,
    apiToken: config.apiToken,
    controlToken: config.controlToken,
    apiKeyPresent: config.mock || Boolean(config.apiKey),
    logger,
  })

  const { port } = await server.listen(config.port)
  const ready = {
    port,
    host: config.host,
    mode: backend.mode,
    defaultModel,
    version: config.version,
    pid: process.pid,
    startedAt: Date.now(),
  }

  if (config.readyFile) {
    try {
      writeFileSync(config.readyFile, JSON.stringify(ready), 'utf8')
    } catch (error) {
      logger.error('gateway', 'failed to write ready file', error)
    }
  }
  process.stdout.write(`CURSOR_BRIDGE_READY ${JSON.stringify(ready)}\n`)
  logger.info('gateway', 'ready', ready)

  let shuttingDown = false
  const shutdown = (reason: string): void => {
    if (shuttingDown) return
    shuttingDown = true
    logger.info('gateway', 'shutting down', { reason })
    void server
      .close()
      .catch((error: unknown) => logger.error('gateway', 'shutdown failed', error))
      .finally(() => {
        // Delay so libuv can finish closing sockets. Exiting immediately while
        // handles are still closing trips an assertion on Windows; leaving the
        // process alive keeps CursorBridge.exe locking the install directory.
        process.exitCode = 0
        setTimeout(() => process.exit(0), 200)
      })
  }

  process.on('SIGTERM', () => shutdown('SIGTERM'))
  process.on('SIGINT', () => shutdown('SIGINT'))
  process.on('SIGHUP', () => shutdown('SIGHUP'))
  process.on('uncaughtException', (error) => {
    logger.error('gateway', 'uncaught exception', error)
    shutdown('uncaughtException')
  })
  process.on('unhandledRejection', (reason) => {
    logger.error('gateway', 'unhandled rejection', reason)
  })
  // The shell going away must not leave an orphan gateway holding the port.
  process.on('disconnect', () => shutdown('parent disconnect'))
  if (config.parentPid) watchParent(config.parentPid, logger, shutdown)
}

async function resolveDefaultModel(
  backend: AgentBackend,
  config: GatewayConfig,
  logger: Logger,
): Promise<string> {
  if (config.defaultModel) return config.defaultModel
  try {
    const models = await backend.listModels()
    const first = models[0]?.id ?? ''
    if (first) logger.info('gateway', 'default model resolved from catalog', { defaultModel: first })
    return first
  } catch (error) {
    logger.warn('gateway', 'could not resolve default model', error)
    return ''
  }
}

function watchParent(
  parentPid: number,
  logger: Logger,
  shutdown: (reason: string) => void,
): void {
  const timer = setInterval(() => {
    try {
      process.kill(parentPid, 0)
    } catch {
      logger.warn('gateway', 'parent process is gone', { parentPid })
      clearInterval(timer)
      shutdown('parent gone')
    }
  }, 3000)
  timer.unref?.()
}

main().catch((error: unknown) => {
  process.stderr.write(`cursor-bridge gateway failed to start: ${String(error)}\n`)
  if (error instanceof Error && error.stack) process.stderr.write(`${error.stack}\n`)
  process.exit(1)
})
