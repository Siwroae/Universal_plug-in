/**
 * In-process replacement for the handful of `define` values Vite would normally
 * substitute with esbuild (see `vite:define` in Vite's source).
 *
 * Why: esbuild is a child process that talks over stdio pipes; sessions that
 * forbid named pipes (the DSH sandbox on Windows) cannot start it, and the whole
 * renderer build dies with `spawn EPERM`. Replacing the values in a `pre` plugin
 * means Vite's own define plugin finds nothing left to substitute and never
 * calls esbuild.
 *
 * The replacement is lexical: strings, comments and template literals are
 * preserved, so `"process.env.NODE_ENV"` inside a string is left untouched.
 *
 * @returns {import('vite').Plugin}
 */
export function vueDefinesPlugin() {
  const envLiteral =
    '{BASE_URL:"./",MODE:"production",DEV:false,PROD:true,SSR:false}'

  /** @type {Array<[string, string]>} */
  const replacements = [
    ['process.env.NODE_ENV', '"production"'],
    ['process.env', `(${envLiteral})`],
    ['import.meta.env', `(${envLiteral})`],
    ['import.meta.hot', 'undefined'],
    ['__VUE_OPTIONS_API__', 'true'],
    ['__VUE_PROD_DEVTOOLS__', 'false'],
    ['__VUE_PROD_HYDRATION_MISMATCH_DETAILS__', 'false'],
  ]

  return {
    name: 'cursor-bridge:vue-defines',
    enforce: 'pre',
    transform(code, id) {
      const file = id.split('?')[0] ?? ''
      if (!/\.(?:[cm]?[jt]sx?|vue)(?:$|\?)/.test(id)) return null
      if (/\.d\.ts$/.test(file)) return null
      if (!/(process\.env|import\.meta|__VUE_)/.test(code)) return null
      return { code: replaceInCodeContext(code, replacements), map: null }
    },
  }
}

/**
 * @param {string} code
 * @param {Array<[string, string]>} replacements
 * @returns {string}
 */
function replaceInCodeContext(code, replacements) {
  /** @type {string[]} */
  const preserved = []
  let masked = ''
  let index = 0
  while (index < code.length) {
    const char = code[index]
    if (char === '"' || char === "'" || char === '`') {
      let end = index + 1
      while (end < code.length) {
        if (code[end] === '\\') {
          end += 2
          continue
        }
        if (code[end] === char) {
          end += 1
          break
        }
        end += 1
      }
      preserved.push(code.slice(index, end))
      masked += `\u0000${preserved.length - 1}\u0000`
      index = end
      continue
    }
    if (char === '/' && code[index + 1] === '/') {
      const newline = code.indexOf('\n', index)
      const end = newline < 0 ? code.length : newline
      preserved.push(code.slice(index, end))
      masked += `\u0000${preserved.length - 1}\u0000`
      index = end
      continue
    }
    if (char === '/' && code[index + 1] === '*') {
      const close = code.indexOf('*/', index + 2)
      const end = close < 0 ? code.length : close + 2
      preserved.push(code.slice(index, end))
      masked += `\u0000${preserved.length - 1}\u0000`
      index = end
      continue
    }
    masked += char
    index += 1
  }

  for (const [key, value] of replacements) {
    const escaped = key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\\\./g, '\\??\\.')
    masked = masked.replace(new RegExp(`(?<![\\w$.])${escaped}(?![\\w$])`, 'g'), value)
  }

  let output = masked.replace(/\u0000(\d+)\u0000/g, (_, slot) => preserved[Number(slot)] ?? '')

  // Safety net: any surviving key (typically inside a string we masked) would
  // make Vite's own define plugin call esbuild again. Replace the leftovers
  // verbatim — the only casualty would be a message that mentions these names.
  for (const [key, value] of replacements) {
    if (output.includes(key)) output = output.split(key).join(value)
  }
  return output
}
