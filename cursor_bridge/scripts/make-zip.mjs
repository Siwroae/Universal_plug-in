import { createHash } from 'node:crypto'
import {
  closeSync,
  existsSync,
  mkdirSync,
  openSync,
  readFileSync,
  readdirSync,
  renameSync,
  rmSync,
  statSync,
  writeSync,
} from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { deflateRawSync } from 'node:zlib'

/**
 * Minimal, dependency-free ZIP writer used for the "no self-extraction" fallback
 * artifact: `dist/CursorBridge-<version>-win-x64.zip` is a plain archive of
 * `dist/win-unpacked`, so users can extract it and run `CursorBridge.exe`
 * directly when the NSIS portable wrapper refuses to write its temp folder.
 *
 * Why not `Compress-Archive` or 7za: this must work in hardened sessions that
 * forbid piped child processes (and it keeps the build deterministic).
 *
 * Usage:
 *   node scripts/make-zip.mjs [--src dist/win-unpacked] [--out dist/CursorBridge-<ver>-win-x64.zip]
 */

const CRC_TABLE = (() => {
  const table = new Uint32Array(256)
  for (let index = 0; index < 256; index += 1) {
    let value = index
    for (let bit = 0; bit < 8; bit += 1) {
      value = value & 1 ? 0xedb88320 ^ (value >>> 1) : value >>> 1
    }
    table[index] = value >>> 0
  }
  return table
})()

function crc32(buffer) {
  let crc = 0xffffffff
  for (let index = 0; index < buffer.length; index += 1) {
    crc = CRC_TABLE[(crc ^ buffer[index]) & 0xff] ^ (crc >>> 8)
  }
  return (crc ^ 0xffffffff) >>> 0
}

function dosDateTime(date) {
  const year = Math.max(1980, date.getFullYear())
  return {
    time: ((date.getHours() & 0x1f) << 11) | ((date.getMinutes() & 0x3f) << 5) | ((date.getSeconds() / 2) & 0x1f),
    date: (((year - 1980) & 0x7f) << 9) | (((date.getMonth() + 1) & 0x0f) << 5) | (date.getDate() & 0x1f),
  }
}

function listFiles(root) {
  const files = []
  const walk = (dir) => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const full = join(dir, entry.name)
      if (entry.isDirectory()) walk(full)
      else if (entry.isFile()) files.push(full)
    }
  }
  walk(root)
  return files.sort()
}

export function writeZip(sourceDir, outFile, options = {}) {
  const level = options.level ?? 6
  if (!existsSync(sourceDir)) throw new Error(`source directory not found: ${sourceDir}`)
  mkdirSync(dirname(outFile), { recursive: true })
  const tmpFile = `${outFile}.tmp`

  const files = listFiles(sourceDir)
  let offset = 0
  let rawBytes = 0
  let compressedBytes = 0
  const central = []
  const fd = openSync(tmpFile, 'w')
  try {
    for (const file of files) {
      const data = readFileSync(file)
      const deflated = deflateRawSync(data, { level })
      const useDeflate = deflated.length < data.length
      const payload = useDeflate ? deflated : data
      const method = useDeflate ? 8 : 0
      const name = Buffer.from(relative(sourceDir, file).split('\\').join('/'), 'utf8')
      const { time, date } = dosDateTime(statSync(file).mtime)
      const crc = crc32(data)

      const header = Buffer.alloc(30)
      header.writeUInt32LE(0x04034b50, 0)
      header.writeUInt16LE(20, 4)
      header.writeUInt16LE(0x0800, 6) // UTF-8 names
      header.writeUInt16LE(method, 8)
      header.writeUInt16LE(time, 10)
      header.writeUInt16LE(date, 12)
      header.writeUInt32LE(crc, 14)
      header.writeUInt32LE(payload.length, 18)
      header.writeUInt32LE(data.length, 22)
      header.writeUInt16LE(name.length, 26)
      header.writeUInt16LE(0, 28)

      writeSync(fd, header)
      writeSync(fd, name)
      writeSync(fd, payload)

      central.push({ name, crc, csize: payload.length, usize: data.length, method, time, date, offset })
      offset += header.length + name.length + payload.length
      rawBytes += data.length
      compressedBytes += payload.length
    }

    const centralStart = offset
    for (const entry of central) {
      const header = Buffer.alloc(46)
      header.writeUInt32LE(0x02014b50, 0)
      header.writeUInt16LE(0x0014, 4) // made by: MS-DOS, v2.0
      header.writeUInt16LE(20, 6)
      header.writeUInt16LE(0x0800, 8)
      header.writeUInt16LE(entry.method, 10)
      header.writeUInt16LE(entry.time, 12)
      header.writeUInt16LE(entry.date, 14)
      header.writeUInt32LE(entry.crc, 16)
      header.writeUInt32LE(entry.csize, 20)
      header.writeUInt32LE(entry.usize, 24)
      header.writeUInt16LE(entry.name.length, 28)
      header.writeUInt16LE(0, 30) // extra
      header.writeUInt16LE(0, 32) // comment
      header.writeUInt16LE(0, 34) // disk
      header.writeUInt16LE(0, 36) // internal attrs
      header.writeUInt32LE(0, 38) // external attrs
      header.writeUInt32LE(entry.offset, 42)
      writeSync(fd, header)
      writeSync(fd, entry.name)
      offset += header.length + entry.name.length
    }

    const end = Buffer.alloc(22)
    end.writeUInt32LE(0x06054b50, 0)
    end.writeUInt16LE(0, 4)
    end.writeUInt16LE(0, 6)
    end.writeUInt16LE(central.length, 8)
    end.writeUInt16LE(central.length, 10)
    end.writeUInt32LE(offset - centralStart, 12)
    end.writeUInt32LE(centralStart, 16)
    end.writeUInt16LE(0, 20)
    writeSync(fd, end)
    offset += end.length
  } finally {
    closeSync(fd)
  }

  if (existsSync(outFile)) rmSync(outFile, { force: true })
  renameSync(tmpFile, outFile)

  const hash = createHash('sha256').update(readFileSync(outFile)).digest('hex')
  return {
    outFile,
    entries: central.length,
    rawBytes,
    zipBytes: statSync(outFile).size,
    compressedBytes,
    sha256: hash,
  }
}

function argValue(flag, fallback) {
  const index = process.argv.indexOf(flag)
  if (index >= 0 && process.argv[index + 1]) return process.argv[index + 1]
  return fallback
}

const isEntryPoint =
  Boolean(process.argv[1]) && pathToFileURL(resolve(process.argv[1])).href === import.meta.url

if (isEntryPoint) {
  const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
  const version = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8')).version
  const sourceDir = argValue('--src', join(root, 'dist', 'win-unpacked'))
  const outFile = argValue('--out', join(root, 'dist', `CursorBridge-${version}-win-x64.zip`))
  if (!existsSync(sourceDir)) {
    console.error(`[make-zip] source directory not found: ${sourceDir}`)
    console.error('[make-zip] run "npm run package:dir" (or "pack.bat dir") first')
    process.exit(1)
  }
  const result = writeZip(sourceDir, outFile)
  console.log(`[make-zip] ${result.outFile}`)
  console.log(
    `[make-zip] entries=${result.entries} raw=${(result.rawBytes / 1024 / 1024).toFixed(1)} MB zip=${(result.zipBytes / 1024 / 1024).toFixed(1)} MB`,
  )
  console.log(`[make-zip] sha256=${result.sha256}`)
}
