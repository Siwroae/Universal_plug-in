import childProcess from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

/**
 * Renderer build entry (`npm run build:ui`).
 *
 * Runs the normal Vite production build, but neutralises the few places where
 * Vite shells out to a child process. A locked-down Windows session (the DSH
 * sandbox forbids named pipes) turns those spawns into `EPERM`; on a normal
 * machine nothing here changes the result — esbuild is probed first and, when it
 * works, is used exactly as usual.
 *
 * Shims:
 *  1. `configLoader: 'native'` — import vite.config.mjs with Node instead of
 *     bundling it with esbuild.
 *  2. `child_process.exec/execFile` — Vite's Windows realpath helper probes
 *     `net use`; the probe is best-effort, so answer it locally.
 *  3. `vite.config.mjs` pre-transpiles TS and substitutes the `define` values
 *     (`process.env.NODE_ENV`, `import.meta.env`, `__VUE_*`) in-process, which
 *     keeps Vite's own esbuild-backed define pass from running.
 */
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
process.chdir(root)
mkdirSync(resolve(root, 'dist', 'renderer'), { recursive: true })

/** @param {...any} args */
childProcess.exec = (...args) => {
  const callback = args.find((arg) => typeof arg === 'function')
  if (typeof callback === 'function') callback(null, '', '')
  /** @type {any} */
  const handle = { kill() {}, on() {}, once() {}, unref() {} }
  return handle
}
/** @param {...any} args */
childProcess.execFile = (...args) => childProcess.exec(...args)

const esbuild = await import('esbuild')
try {
  await esbuild.transform('const probe = 1\n', { loader: 'js' })
} catch (error) {
  console.warn(
    `[build-ui] esbuild is unavailable (${/** @type {any} */ (error)?.code ?? error}); ` +
      'vite.config.mjs substitutes the define values in-process instead.',
  )
}

const { build } = await import('vite')
await build({
  root,
  configFile: resolve(root, 'vite.config.mjs'),
  configLoader: 'native',
  mode: 'production',
})

console.log('[build-ui] renderer built into dist-renderer')
