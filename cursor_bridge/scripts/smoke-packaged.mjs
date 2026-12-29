import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, rmSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

/**
 * Smoke the packaged app (`dist/win-unpacked/CursorBridge.exe` or the portable
 * exe) without a window.
 *
 * It reuses the shell's own headless smoke: env `CURSOR_BRIDGE_SMOKE_HEADLESS=1`
 * makes the packaged app start its gateway child, run the HTTP/SSE checks and
 * exit with a non-zero code on failure. This is what proves the *packaged*
 * resource layout (asar + resources/gateway + staged node_modules) is correct.
 *
 * Usage: node scripts/smoke-packaged.mjs [path/to/CursorBridge.exe]
 */
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const exe = process.argv[2] ?? join(root, 'dist', 'win-unpacked', 'CursorBridge.exe')

if (!existsSync(exe)) {
  console.error(`[smoke:packaged] executable not found: ${exe}`)
  console.error('[smoke:packaged] run "npm run package" (or "npm run package:dir") first')
  process.exit(1)
}

const outDir = process.env.CURSOR_BRIDGE_SMOKE_OUT ?? join(root, '..', '.tmp_run', 'smoke-packaged')
mkdirSync(outDir, { recursive: true })

const env = {
  ...process.env,
  CURSOR_BRIDGE_MOCK: process.env.CURSOR_BRIDGE_MOCK ?? '1',
  CURSOR_BRIDGE_SMOKE_HEADLESS: '1',
  CURSOR_BRIDGE_SMOKE_OUT: outDir,
  CURSOR_BRIDGE_CHILD_INHERIT_STDIO: process.env.CURSOR_BRIDGE_CHILD_INHERIT_STDIO ?? '1',
  CURSOR_BRIDGE_USER_DATA_DIR:
    process.env.CURSOR_BRIDGE_USER_DATA_DIR ?? join(root, '..', '.tmp_run', 'cb-userdata-packaged'),
  ELECTRON_DISABLE_SECURITY_WARNINGS: '1',
}
delete env.ELECTRON_RUN_AS_NODE

const args = ['--single-process', '--disable-gpu', '--no-sandbox', '--disable-dev-shm-usage']
// The packaged executable takes Chromium switches only; the profile directory
// has to be passed explicitly so it stays inside the workspace.
if (!args.some((arg) => arg.startsWith('--user-data-dir='))) {
  args.push(`--user-data-dir=${env.CURSOR_BRIDGE_USER_DATA_DIR}`)
}

const resultFile = join(outDir, 'smoke-headless-result.json')
// Never trust a previous run: a stale result would mask a crashed app.
rmSync(resultFile, { force: true })

console.log(`[smoke:packaged] ${exe} ${args.join(' ')}`)
const child = spawn(exe, args, { stdio: 'inherit', env, windowsHide: true })

const timer = setTimeout(() => {
  console.error('[smoke:packaged] timed out after 180s')
  child.kill()
  process.exitCode = 1
}, 180_000)

child.on('error', (error) => {
  clearTimeout(timer)
  console.error('[smoke:packaged] failed to start:', error)
  process.exitCode = 1
})

child.on('exit', (code, signal) => {
  clearTimeout(timer)
  const file = resultFile
  if (!existsSync(file)) {
    console.error(`[smoke:packaged] no result file (exit code=${code} signal=${signal})`)
    process.exitCode = 1
    return
  }
  const result = JSON.parse(readFileSync(file, 'utf8'))
  console.log(`[smoke:packaged] ok=${result.ok} checks=${result.checks.length} baseUrl=${result.baseUrl}`)
  for (const check of result.checks) {
    console.log(`${check.ok ? '✔' : '✘'} ${check.name}${check.detail ? ` — ${check.detail}` : ''}`)
  }
  process.exitCode = result.ok ? 0 : 1
})
