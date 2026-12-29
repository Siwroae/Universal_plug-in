import { copyFileSync, existsSync, mkdirSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const target = join(root, 'dist-node', 'electron')
const source = join(root, 'electron', 'preload.cjs')

if (!existsSync(join(root, 'dist-node', 'electron', 'main.js'))) {
  console.error('[postbuild-node] dist-node/electron/main.js missing — run tsc first')
  process.exit(1)
}

mkdirSync(target, { recursive: true })
copyFileSync(source, join(target, 'preload.cjs'))
console.log('[postbuild-node] copied preload.cjs → dist-node/electron/preload.cjs')

// Tray PNGs must live under dist-node: electron-builder ships that tree and
// does not pack build/ (buildResources) into resources/app.
for (const name of ['tray-icon-16.png', 'tray-icon-32.png']) {
  const asset = join(root, 'electron', name)
  if (!existsSync(asset)) {
    console.error(`[postbuild-node] missing tray icon ${asset}`)
    process.exit(1)
  }
  copyFileSync(asset, join(target, name))
  console.log(`[postbuild-node] copied ${name} → dist-node/electron/${name}`)
}
