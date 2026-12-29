import { spawn, spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

/**
 * electron-builder wrapper.
 *
 * `npm run package` / `package:dir` / `package:nsis` call this after the app is
 * built and the gateway resources are staged. stdio is inherited on purpose:
 * electron-builder itself spawns child processes, and piped stdio is what
 * restricted sessions reject.
 *
 * Targets:
 *   (default)          -> portable single-file exe (NSIS wrapper)
 *   --dir              -> dist/win-unpacked only (fast, also the zip source)
 *   --target nsis      -> NSIS installer (dist/CursorBridge-Setup-<version>.exe)
 *
 * Optional knobs (all no-ops when unset):
 *   ELECTRON_DIST=<zip|dir>            use a local Electron distribution instead
 *                                      of downloading one (offline builds)
 *   CURSOR_BRIDGE_SKIP_RCEDIT=1        skip icon/version resource editing
 *                                      (recommended when the exe is locked or the
 *                                      session forbids rewriting executables)
 *   CURSOR_BRIDGE_UNPIPE_STDIO=1       restricted sessions only: preload
 *                                      scripts/unpipe-child-stdio.mjs so 7za /
 *                                      makensis receive file-backed stdio instead
 *                                      of pipes (otherwise `spawn EPERM`)
 *   ELECTRON_BUILDER_CACHE=<dir>       where builder tools (NSIS/7zip) are cached
 */
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

const targetIndex = process.argv.indexOf('--target')
const explicitTarget = targetIndex >= 0 ? process.argv[targetIndex + 1] : undefined
const target = process.argv.includes('--dir') ? 'dir' : (explicitTarget ?? 'portable')

const ARTIFACTS = {
  portable: 'dist/CursorBridge-<version>-portable.exe',
  nsis: 'dist/CursorBridge-Setup-<version>.exe',
  dir: 'dist/win-unpacked/',
}

const cli = join(root, 'node_modules', 'electron-builder', 'cli.js')
if (!existsSync(cli)) {
  console.error('[package] electron-builder is not installed — run npm install first')
  process.exit(1)
}

/** True when this session forbids piped child stdio (sandboxed/hardened Windows). */
function pipesUnavailable() {
  try {
    const probe = spawnSync(process.execPath, ['-e', '0'], { stdio: 'pipe', timeout: 5000 })
    return Boolean(probe.error && probe.error.code === 'EPERM')
  } catch (error) {
    return error?.code === 'EPERM'
  }
}

const nodeArgs = []
const unpipeSetting = process.env.CURSOR_BRIDGE_UNPIPE_STDIO
const unpipeEnabled = unpipeSetting === '1' || (unpipeSetting !== '0' && pipesUnavailable())
if (unpipeEnabled) {
  const shim = join(root, 'scripts', 'unpipe-child-stdio.mjs')
  nodeArgs.push('--import', pathToFileURL(shim).href)
  console.log(
    `[package] file-backed child stdio shim enabled (${unpipeSetting === '1' ? 'CURSOR_BRIDGE_UNPIPE_STDIO=1' : 'auto-detected: pipes are unavailable'})`,
  )
}

const args = [cli, '--win', target]
const electronDist = process.env.ELECTRON_DIST ?? process.env.CURSOR_BRIDGE_ELECTRON_DIST
if (electronDist) {
  const normalized = resolve(electronDist).replace(/\\/g, '/')
  args.push(`--config.electronDist=${normalized}`)
  console.log(`[package] using local electron dist: ${normalized}`)
}
if (process.env.CURSOR_BRIDGE_SKIP_RCEDIT === '1') {
  args.push('--config.win.signAndEditExecutable=false')
  console.log('[package] skipping executable resource editing (CURSOR_BRIDGE_SKIP_RCEDIT=1)')
}
console.log(`[package] electron-builder ${args.slice(1).join(' ')}`)

const child = spawn(process.execPath, [...nodeArgs, ...args], {
  cwd: root,
  stdio: 'inherit',
  env: process.env,
  windowsHide: true,
})

child.on('error', (error) => {
  console.error('[package] failed to start electron-builder:', error)
  process.exit(1)
})

child.on('exit', (code, signal) => {
  if (code === 0) {
    console.log(`[package] done → ${ARTIFACTS[target] ?? `dist/ (target ${target})`}`)
    if (target === 'nsis' && !existsSync(join(root, 'dist'))) {
      console.warn('[package] dist/ is missing even though electron-builder succeeded')
    }
  } else {
    console.error(`[package] electron-builder failed (code=${code} signal=${signal})`)
    if (target === 'nsis' || target === 'portable') {
      console.error('[package] restricted session? retry with CURSOR_BRIDGE_UNPIPE_STDIO=1')
      console.error('[package] or use "npm run package:dir" + "npm run package:zip" instead')
    }
  }
  process.exit(code ?? 1)
})
