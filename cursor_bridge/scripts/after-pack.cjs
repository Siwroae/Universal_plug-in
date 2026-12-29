const { readdirSync, rmSync } = require('node:fs')
const { join } = require('node:path')

/**
 * Remove Electron's default_app.asar (and any other asar the packager left).
 * PC Manager keeps those files open after Cursor Bridge has exited, so the
 * extracted directory cannot be deleted.
 *
 * @param {{ appOutDir: string }} context
 */
module.exports = async function afterPack(context) {
  const resources = join(context.appOutDir, 'resources')
  const removed = []
  for (const name of readdirSync(resources)) {
    if (name === 'app.asar' || name === 'default_app.asar' || name.endsWith('.asar')) {
      rmSync(join(resources, name), { recursive: true, force: true })
      removed.push(name)
    }
  }
  if (removed.length === 0) {
    console.log('[after-pack] no asar files left in resources')
    return
  }
  console.log(`[after-pack] removed ${removed.join(', ')}`)
}
