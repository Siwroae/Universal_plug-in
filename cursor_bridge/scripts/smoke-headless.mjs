import { spawn, spawnSync } from 'node:child_process'
import { mkdirSync, readFileSync, existsSync, rmSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

/**
 * Headless Electron smoke (`npm run smoke:headless`).
 *
 * Boots the real shell with `CURSOR_BRIDGE_SMOKE_HEADLESS=1`, which skips window
 * creation but exercises everything else: safeStorage/key loading, the gateway
 * child process spawn (`electron.exe` + `ELECTRON_RUN_AS_NODE=1`), the ready
 * handshake, HTTP health/models, non-stream completion, SSE streaming and log
 * forwarding. Writes `smoke-headless-result.json` and exits non-zero on failure.
 *
 * `CURSOR_BRIDGE_MOCK=1` (the default here) means no API key and no network.
 */
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const outDir = process.env.CURSOR_BRIDGE_SMOKE_OUT ?? join(root, '..', '.tmp_run', 'smoke-headless')
mkdirSync(outDir, { recursive: true })

const { default: electronPath } = await import('electron')

const env = {
  ...process.env,
  CURSOR_BRIDGE_MOCK: process.env.CURSOR_BRIDGE_MOCK ?? '1',
  CURSOR_BRIDGE_SMOKE_HEADLESS: '1',
  CURSOR_BRIDGE_SMOKE_OUT: outDir,
  // Piped stdio is unavailable in some confined sessions; the ready-file
  // handshake works with inherited stdio too.
  CURSOR_BRIDGE_CHILD_INHERIT_STDIO: process.env.CURSOR_BRIDGE_CHILD_INHERIT_STDIO ?? '1',
  ELECTRON_DISABLE_SECURITY_WARNINGS: '1',
}
delete env.ELECTRON_RUN_AS_NODE
const userDataDir = env.CURSOR_BRIDGE_USER_DATA_DIR ?? join(root, '..', '.tmp_run', 'cb-userdata')
env.CURSOR_BRIDGE_USER_DATA_DIR = userDataDir

const args = [root, ...process.argv.slice(2)]

/**
 * Confined Windows sessions cannot create Chromium windows at all; these
 * switches are what makes Electron start there. Normal sessions ignore them
 * (the probe only reports `true` when piped child stdio is forbidden).
 */
function pipesUnavailable() {
  try {
    const probe = spawnSync(process.execPath, ['-e', '0'], { stdio: 'pipe', timeout: 5000 })
    return Boolean(probe.error && probe.error.code === 'EPERM')
  } catch (error) {
    return error?.code === 'EPERM'
  }
}
if (pipesUnavailable() && !args.includes('--single-process')) {
  args.push('--single-process', '--disable-gpu', '--no-sandbox', '--disable-dev-shm-usage')
}

if (!args.some((arg) => arg.startsWith('--user-data-dir='))) {
  args.push(`--user-data-dir=${userDataDir}`)
}

const resultFile = join(outDir, 'smoke-headless-result.json')
// Never trust a previous run: a stale result would mask a crashed app.
rmSync(resultFile, { force: true })

console.log(`[smoke:headless] ${electronPath} ${args.join(' ')}`)
const child = spawn(electronPath, args, { stdio: 'inherit', env, windowsHide: true })

const timer = setTimeout(() => {
  console.error('[smoke:headless] timed out after 120s')
  child.kill()
  process.exitCode = 1
}, 120_000)

child.on('exit', (code, signal) => {
  clearTimeout(timer)
  const file = resultFile
  if (existsSync(file)) {
    const result = JSON.parse(readFileSync(file, 'utf8'))
    console.log(`[smoke:headless] result ok=${result.ok} checks=${result.checks.length}`)
    for (const check of result.checks) {
      console.log(`${check.ok ? '✔' : '✘'} ${check.name}${check.detail ? ` — ${check.detail}` : ''}`)
    }
    process.exitCode = result.ok ? 0 : 1
  } else {
    console.error(`[smoke:headless] no result file (exit code=${code} signal=${signal})`)
    process.exitCode = 1
  }
})
