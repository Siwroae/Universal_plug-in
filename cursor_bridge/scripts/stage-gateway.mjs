import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, statSync, readdirSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

/**
 * Stage everything the gateway child process needs into `.staging/gateway`
 * (K3: keep it out of electron-builder's `buildResources`), which
 * electron-builder ships as `resources/gateway` (outside the asar archive, so
 * `.node` addons and `rg.exe` stay real files on disk).
 *
 * Layout (mirrors the repo so relative imports keep working):
 *   .staging/gateway/package.json                { "type": "module" }
 *   .staging/gateway/dist-node/gateway/*.js      compiled gateway
 *   .staging/gateway/dist-node/shared/*.js       compiled shared helpers
 *   .staging/gateway/dist-node/node_modules/**   runtime dependency closure
 *
 * `node_modules` deliberately sits under `dist-node`: electron-builder's file
 * filter drops a *root* `node_modules` directory of an extraResources source,
 * and Node still resolves it from `dist-node/gateway/server.js` by walking up.
 */
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const out = join(root, '.staging', 'gateway')
const require = createRequire(join(root, 'package.json'))

const ROOT_DEPENDENCIES = ['@cursor/sdk', 'zod']

if (!existsSync(join(root, 'dist-node', 'gateway', 'server.js'))) {
  console.error('[stage-gateway] dist-node/gateway/server.js missing — run npm run build:node first')
  process.exit(1)
}

rmSync(out, { recursive: true, force: true })
mkdirSync(out, { recursive: true })

// 1. compiled JavaScript
cpSync(join(root, 'dist-node', 'gateway'), join(out, 'dist-node', 'gateway'), { recursive: true })
cpSync(join(root, 'dist-node', 'shared'), join(out, 'dist-node', 'shared'), { recursive: true })

// 2. package.json so Node treats the staged tree as ESM
const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'))
writeFileSync(
  join(out, 'package.json'),
  `${JSON.stringify(
    {
      name: 'cursor-bridge-gateway',
      private: true,
      version: pkg.version ?? '0.0.0',
      type: 'module',
      description: 'Cursor Bridge gateway runtime (staged for extraResources)',
    },
    null,
    2,
  )}\n`,
  'utf8',
)

/**
 * Resolve a package directory without relying on `package.json` being exported
 * (`@cursor/sdk` hides it behind an `exports` map).
 */
function resolvePackageDir(name, fromDir) {
  const requireFrom = createRequire(join(fromDir, 'package.json'))
  const candidates = []
  try {
    candidates.push(requireFrom.resolve(name))
  } catch {
    /* not resolvable from here */
  }
  for (const candidate of candidates) {
    let dir = dirname(candidate)
    while (dir !== dirname(dir)) {
      const manifest = join(dir, 'package.json')
      if (existsSync(manifest)) {
        try {
          if (JSON.parse(readFileSync(manifest, 'utf8')).name === name) return dir
        } catch {
          /* keep walking */
        }
      }
      dir = dirname(dir)
    }
  }
  for (const candidate of [join(fromDir, 'node_modules', name), join(root, 'node_modules', name)]) {
    if (existsSync(join(candidate, 'package.json'))) return candidate
  }
  return null
}

// 3. dependency closure (dependencies + optionalDependencies present here)
const resolvedDirs = new Map()
const queue = ROOT_DEPENDENCIES.map((name) => ({ name, fromDir: root }))
while (queue.length > 0) {
  const { name, fromDir } = queue.shift()
  if (!name || resolvedDirs.has(name)) continue
  const dir = resolvePackageDir(name, fromDir)
  if (!dir) {
    console.warn(`[stage-gateway] skip ${name} (not installed for this platform)`)
    continue
  }
  resolvedDirs.set(name, dir)
  let manifest = {}
  try {
    manifest = JSON.parse(readFileSync(join(dir, 'package.json'), 'utf8'))
  } catch {
    manifest = {}
  }
  for (const dep of Object.keys({ ...manifest.dependencies, ...manifest.optionalDependencies })) {
    if (!resolvedDirs.has(dep)) queue.push({ name: dep, fromDir: dir })
  }
}

let copied = 0
let bytes = 0
for (const [name, dir] of resolvedDirs) {
  const target = join(out, 'dist-node', 'node_modules', name)
  mkdirSync(dirname(target), { recursive: true })
  cpSync(dir, target, { recursive: true })
  copied += 1
  bytes += directorySize(dir)
}

console.log(
  `[stage-gateway] staged ${copied} package(s), ${(bytes / 1024 / 1024).toFixed(1)} MB → ${out}`,
)
console.log(`[stage-gateway] packages: ${[...resolvedDirs.keys()].join(', ')}`)

function directorySize(dir) {
  let total = 0
  const stack = [dir]
  while (stack.length > 0) {
    const current = stack.pop()
    let entries
    try {
      entries = readdirSync(current, { withFileTypes: true })
    } catch {
      continue
    }
    for (const entry of entries) {
      const path = join(current, entry.name)
      if (entry.isDirectory()) {
        stack.push(path)
        continue
      }
      try {
        total += statSync(path).size
      } catch {
        /* ignore */
      }
    }
  }
  return total
}


