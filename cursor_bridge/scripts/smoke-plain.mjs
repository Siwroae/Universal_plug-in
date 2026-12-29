import { spawn, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, rmSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

/**
 * "Plain" launch smoke (`npm run smoke:plain`).
 *
 * Unlike `smoke:packaged`, this deliberately passes **no** Chromium switches:
 * no `--single-process`, no `--no-sandbox`, no `--disable-gpu`. It is the only
 * smoke that can prove "double-clicking the exe opens a window", because
 * `--single-process` bypasses the normal multi-process Chromium startup that a
 * real double-click uses.
 *
 * Uses the shell's own UI smoke (`CURSOR_BRIDGE_SMOKE=1`) and therefore asserts:
 * window visible, `#app` mounted, "运行中" text, `capturePage` screenshot, and
 * no `did-fail-load`.
 *
 * Requirements: an interactive desktop session. Confined sessions (the DSH
 * sandbox blocks Chromium's IPC pipes) cannot start a window at all — the script
 * detects that and exits with code 2 plus a clear message instead of pretending
 * the app works.
 *
 * Usage: node scripts/smoke-plain.mjs [path/to/CursorBridge.exe]
 */
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const exe = process.argv[2] ?? join(root, 'dist', 'win-unpacked', 'CursorBridge.exe')

function pipesUnavailable() {
  try {
    const probe = spawnSync(process.execPath, ['-e', '0'], { stdio: 'pipe', timeout: 5000 })
    return Boolean(probe.error && probe.error.code === 'EPERM')
  } catch (error) {
    return error?.code === 'EPERM'
  }
}

if (!existsSync(exe)) {
  console.error(`[smoke:plain] executable not found: ${exe}`)
  console.error('[smoke:plain] build it first: npm run package:dir (or pack.bat dir)')
  process.exit(1)
}

const outDir = process.env.CURSOR_BRIDGE_SMOKE_OUT ?? join(root, '..', '.tmp_run', 'smoke-plain')
mkdirSync(outDir, { recursive: true })
const resultFile = join(outDir, 'smoke-result.json')
rmSync(resultFile, { force: true })

const env = {
  ...process.env,
  CURSOR_BRIDGE_MOCK: process.env.CURSOR_BRIDGE_MOCK ?? '1',
  CURSOR_BRIDGE_SMOKE: '1',
  CURSOR_BRIDGE_SMOKE_OUT: outDir,
  CURSOR_BRIDGE_CHILD_INHERIT_STDIO: process.env.CURSOR_BRIDGE_CHILD_INHERIT_STDIO ?? '1',
  CURSOR_BRIDGE_SILENT: '1',
  ELECTRON_DISABLE_SECURITY_WARNINGS: '1',
}
delete env.ELECTRON_RUN_AS_NODE

const args = []
const userDataDir = env.CURSOR_BRIDGE_USER_DATA_DIR
if (userDataDir && !args.some((arg) => arg.startsWith('--user-data-dir='))) {
  args.push(`--user-data-dir=${userDataDir}`)
}
if (process.env.CURSOR_BRIDGE_SMOKE_EXTRA_ARGS) {
  args.push(...process.env.CURSOR_BRIDGE_SMOKE_EXTRA_ARGS.split(/\s+/).filter(Boolean))
}

const confined = pipesUnavailable()
console.log(`[smoke:plain] ${exe} ${args.join(' ')}`)
if (confined) {
  console.warn(
    '[smoke:plain] confined session detected (piped child stdio blocked): Chromium windows ' +
      'cannot start here. This smoke is only meaningful in a normal desktop session.',
  )
}

const child = spawn(exe, args, { stdio: 'inherit', env, windowsHide: true })

const timer = setTimeout(() => {
  console.error('[smoke:plain] timed out after 180s (no window / no smoke result)')
  child.kill()
  process.exitCode = 2
}, 180_000)

child.on('error', (error) => {
  clearTimeout(timer)
  console.error('[smoke:plain] failed to start:', error)
  process.exitCode = 1
})

child.on('exit', (code, signal) => {
  clearTimeout(timer)
  if (!existsSync(resultFile)) {
    console.error(`[smoke:plain] no smoke-result.json (exit code=${code} signal=${signal})`)
    if (confined) {
      console.error(
        '[smoke:plain] expected in this session: the sandbox cannot create a Chromium window. ' +
          'Re-run on a normal Windows desktop (or use smoke:packaged for the headless-in-sandbox evidence).',
      )
      process.exitCode = 2
      return
    }
    process.exitCode = 1
    return
  }
  const result = JSON.parse(readFileSync(resultFile, 'utf8'))
  const failed = result.checks.filter((check) => !check.ok)
  console.log(`[smoke:plain] ok=${result.ok} checks=${result.checks.length} screenshot=${result.screenshot}`)
  for (const check of result.checks) {
    console.log(`${check.ok ? '✔' : '✘'} ${check.name}${check.detail ? ` — ${check.detail}` : ''}`)
  }
  if (failed.length > 0) console.error(`[smoke:plain] failed: ${failed.map((check) => check.name).join(', ')}`)
  process.exitCode = result.ok ? 0 : 1
})
