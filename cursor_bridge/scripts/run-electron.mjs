import { spawn } from 'node:child_process'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

/**
 * Launch the Electron shell.
 *
 * Deliberately uses `child_process.spawn` with inherited stdio:
 *  - the DSH sandbox pre-sets ELECTRON_RUN_AS_NODE=1, which would turn Electron
 *    into plain node (no `app`), so it is removed here;
 *  - electron.exe is a GUI-subsystem binary and does not block a shell, so the
 *    wrapper waits for the real exit code.
 *
 * Chromium switches are appended after the app path, which is the form that
 * works inside the sandbox:
 *   node scripts/run-electron.mjs --single-process --disable-gpu --no-sandbox
 *
 * `CURSOR_BRIDGE_USER_DATA_DIR` (or `--user-data-dir`) keeps Electron's profile
 * inside the workspace, which confined sessions require.
 */
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

const { default: electronPath } = await import('electron')
const args = process.argv.slice(2)

const env = { ...process.env }
delete env.ELECTRON_RUN_AS_NODE
env.ELECTRON_DISABLE_SECURITY_WARNINGS = '1'
if (!env.ELECTRON_BUILDER_CACHE) {
  env.ELECTRON_BUILDER_CACHE = resolve(root, '..', '.tmp_run', 'eb-cache')
}

const switches = args.filter((arg) => arg.startsWith('-'))
const passthrough = args.filter((arg) => !arg.startsWith('-'))
const userDataDir =
  args.find((arg) => arg.startsWith('--user-data-dir=')) ?? env.CURSOR_BRIDGE_USER_DATA_DIR
const extra = []
if (userDataDir && !args.some((arg) => arg.startsWith('--user-data-dir='))) {
  extra.push(`--user-data-dir=${userDataDir}`)
}

console.log(`[run-electron] ${electronPath} ${[root, ...switches, ...extra, ...passthrough].join(' ')}`)

const child = spawn(electronPath, [root, ...switches, ...extra, ...passthrough], {
  stdio: 'inherit',
  env,
  windowsHide: true,
})

child.on('error', (error) => {
  console.error('[run-electron] failed to start electron:', error)
  process.exit(1)
})

child.on('exit', (code, signal) => {
  console.log(`[run-electron] electron exited code=${code} signal=${signal}`)
  process.exit(code ?? (signal ? 1 : 0))
})
