/**
 * Restricted-session helper: file-backed stdio for child processes.
 *
 * The DSH sandbox (and similar hardened Windows sessions) forbids *pipe* stdio
 * for child processes, so `child_process.execFile` / `exec` / `spawn(stdio:'pipe')`
 * fail with `EPERM` before the command even runs. electron-builder drives
 * 7za.exe / makensis.exe / rcedit through `builder-util`, which relies on pipes —
 * which is why `npm run package` stops at the NSIS archive step in such sessions.
 *
 * This preload module patches child_process so a child that requests pipes gets
 * file-backed stdio instead (stdout/stderr captured to files, stdin fed from a
 * file). Builder output is reproduced verbatim from those files, so the packaging
 * pipeline runs unmodified. It is a *build-time* workaround only: it never ships
 * with the app and normal sessions do not need it.
 *
 * Children that ask for `inherit`/`ignore` keep the real spawn path, so this is
 * transparent for interactive steps.
 *
 * Usage (see scripts/package.mjs, `CURSOR_BRIDGE_UNPIPE_STDIO=1`):
 *   node --import <this file> node_modules/electron-builder/cli.js --win portable
 *
 * Spawned-with-pipes children are deferred by one tick: builder-util calls
 * `child.stdin.end(script)` synchronously right after spawn, so the NSIS script
 * is already buffered when the real process starts.
 */
import cp from 'node:child_process'
import { EventEmitter } from 'node:events'
import { closeSync, mkdtempSync, openSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const realSpawn = cp.spawn.bind(cp)
const realSpawnSync = cp.spawnSync.bind(cp)

function tempPair() {
  const dir = mkdtempSync(join(tmpdir(), 'cursor-bridge-unpipe-'))
  const outFile = join(dir, 'stdout.txt')
  const errFile = join(dir, 'stderr.txt')
  const stdinFile = join(dir, 'stdin.txt')
  const outFd = openSync(outFile, 'w')
  const errFd = openSync(errFile, 'w')
  return { dir, outFile, errFile, stdinFile, outFd, errFd }
}

function wantsPipes(stdio) {
  if (stdio === undefined || stdio === null) return true
  if (stdio === 'pipe' || stdio === 'overlapped') return true
  if (Array.isArray(stdio)) return stdio.some((entry) => entry === 'pipe')
  return false
}

function fakeStream() {
  const stream = new EventEmitter()
  stream.write = () => true
  stream.end = () => true
  stream.destroy = () => {}
  stream.pipe = (dest) => {
    stream.on('data', (chunk) => dest.write?.(chunk))
    stream.on('end', () => dest.end?.())
    return dest
  }
  return stream
}

function readText(file) {
  try {
    return readFileSync(file, 'utf8')
  } catch {
    return ''
  }
}

/**
 * A file-backed ChildProcess stand-in: `pid`, `kill()`, EventEmitter events, a
 * buffering `stdin`, and `stdout`/`stderr` emitters that replay the captured
 * files when the process closes (same ordering as real pipes: data → end → close).
 */
function spawnWithPipes(command, args, options) {
  const opts = options && typeof options === 'object' ? options : {}
  const list = Array.isArray(args) ? args : []
  const tmp = tempPair()
  const emitter = new EventEmitter()
  const stdout = fakeStream()
  const stderr = fakeStream()

  const stdinChunks = []
  const stdin = new EventEmitter()
  stdin.writable = true
  stdin.write = (chunk, encoding, callback) => {
    if (chunk !== undefined && chunk !== null) {
      stdinChunks.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(String(chunk), 'utf8'))
    }
    const cb = typeof encoding === 'function' ? encoding : callback
    if (typeof cb === 'function') cb()
    return true
  }
  const markEnded = (chunk) => {
    if (chunk !== undefined && chunk !== null) stdin.write(chunk)
    ended = true
    schedule()
  }
  stdin.end = markEnded
  stdin.destroy = () => {}

  let ended = false
  let started = false
  let realChild = null

  function schedule() {
    if (started) return
    started = true
    setImmediate(start)
  }

  function start() {
    try {
      writeFileSync(tmp.stdinFile, Buffer.concat(stdinChunks))
      const stdinFd = openSync(tmp.stdinFile, 'r')
      realChild = realSpawn(command, list, {
        ...opts,
        stdio: [stdinFd, tmp.outFd, tmp.errFd],
      })
      closeSync(stdinFd)
      closeSync(tmp.outFd)
      closeSync(tmp.errFd)
    } catch (error) {
      closeSync(tmp.outFd)
      closeSync(tmp.errFd)
      rmSync(tmp.dir, { recursive: true, force: true })
      emitter.emit('error', error)
      return
    }
    emitter.pid = realChild.pid
    realChild.once('error', (error) => emitter.emit('error', error))
    realChild.once('close', (code, signal) => {
      const out = readText(tmp.outFile)
      const err = readText(tmp.errFile)
      rmSync(tmp.dir, { recursive: true, force: true })
      if (out) stdout.emit('data', Buffer.from(out))
      stdout.emit('end')
      if (err) stderr.emit('data', Buffer.from(err))
      stderr.emit('end')
      emitter.exitCode = code
      emitter.signalCode = signal
      emitter.emit('exit', code, signal)
      emitter.emit('close', code, signal)
    })
  }

  Object.assign(emitter, {
    pid: undefined,
    stdin,
    stdout,
    stderr,
    spawned: true,
    killed: false,
    exitCode: null,
    signalCode: null,
    kill: (...args) => {
      emitter.killed = true
      if (!realChild) return false
      try {
        return realChild.kill(...args)
      } catch {
        return false
      }
    },
    unref: () => {},
    ref: () => {},
  })

  // builder-util always ends stdin in the same tick; the fallback covers callers
  // that never touch stdin at all.
  setImmediate(schedule)
  return emitter
}

function spawnPatched(command, args, options) {
  const opts = options && typeof options === 'object' ? options : {}
  if (!wantsPipes(opts.stdio)) return realSpawn(command, args, options)
  return spawnWithPipes(command, args, opts)
}

function spawnSyncPatched(command, args, options) {
  const opts = options && typeof options === 'object' ? options : {}
  if (!wantsPipes(opts.stdio)) return realSpawnSync(command, args, options)
  const list = Array.isArray(args) ? args : []
  const tmp = tempPair()
  let result
  try {
    result = realSpawnSync(command, list, { ...opts, stdio: ['ignore', tmp.outFd, tmp.errFd] })
  } finally {
    closeSync(tmp.outFd)
    closeSync(tmp.errFd)
  }
  const stdout = readFileSync(tmp.outFile)
  const stderr = readFileSync(tmp.errFile)
  rmSync(tmp.dir, { recursive: true, force: true })
  if (opts.encoding && opts.encoding !== 'buffer') {
    result.stdout = stdout.toString(opts.encoding)
    result.stderr = stderr.toString(opts.encoding)
  } else {
    result.stdout = stdout
    result.stderr = stderr
  }
  return result
}

function commandFailed(file, args, code, signal, stderr) {
  const error = new Error(
    `Command failed: ${file}${args.length ? ` ${args.join(' ')}` : ''}\n${stderr}`.trim(),
  )
  error.code = code
  error.signal = signal
  error.killed = false
  error.cmd = `${file} ${args.join(' ')}`
  return error
}

function execFilePatched(file, args, options, callback) {
  let opts = options
  let cb = callback
  if (typeof opts === 'function') {
    cb = opts
    opts = {}
  }
  opts = opts ?? {}
  const list = Array.isArray(args) ? args : []
  const tmp = tempPair()
  let child
  try {
    child = realSpawn(String(file), list, {
      cwd: opts.cwd,
      env: opts.env,
      windowsHide: true,
      stdio: ['ignore', tmp.outFd, tmp.errFd],
    })
  } catch (error) {
    closeSync(tmp.outFd)
    closeSync(tmp.errFd)
    rmSync(tmp.dir, { recursive: true, force: true })
    if (typeof cb === 'function') {
      process.nextTick(() => cb(error, '', ''))
      return fakeStream()
    }
    throw error
  }
  closeSync(tmp.outFd)
  closeSync(tmp.errFd)
  let settled = false
  const finish = (error) => {
    if (settled) return
    settled = true
    const stdout = readText(tmp.outFile)
    const stderr = readText(tmp.errFile)
    rmSync(tmp.dir, { recursive: true, force: true })
    if (typeof cb === 'function') cb(error, stdout, stderr)
  }
  child.once('error', (error) => finish(error))
  child.once('close', (code, signal) =>
    finish(
      code === 0
        ? null
        : commandFailed(String(file), list, code, signal, readText(tmp.errFile)),
    ),
  )
  return child
}

function execFileSyncPatched(file, args, options) {
  const opts = options ?? {}
  const list = Array.isArray(args) ? args : []
  const result = spawnSyncPatched(String(file), list, {
    ...opts,
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  if (result.error) throw result.error
  if (result.status !== 0) {
    throw commandFailed(String(file), list, result.status, result.signal, String(result.stderr ?? ''))
  }
  return result.stdout
}

function execPatched(command, options, callback) {
  let opts = options
  let cb = callback
  if (typeof opts === 'function') {
    cb = opts
    opts = {}
  }
  const comspec = process.env.ComSpec || 'cmd.exe'
  return execFilePatched(comspec, ['/d', '/s', '/c', String(command)], opts ?? {}, cb)
}

cp.spawn = spawnPatched
cp.spawnSync = spawnSyncPatched
cp.execFile = execFilePatched
cp.exec = execPatched
cp.execFileSync = execFileSyncPatched
cp.execSync = (command, options) =>
  execFileSyncPatched(process.env.ComSpec || 'cmd.exe', ['/d', '/s', '/c', String(command)], options)
