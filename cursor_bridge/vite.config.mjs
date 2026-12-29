import { fileURLToPath, URL } from 'node:url'
import ts from 'typescript'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'
import { vueDefinesPlugin } from './scripts/vite-plugin-vue-defines.mjs'

/**
 * TypeScript transform that never spawns a child process.
 *
 * Vite's built-in TS support delegates to esbuild, which talks to its binary
 * through stdio pipes. In locked-down Windows sessions (the DSH sandbox forbids
 * named pipes) that spawn fails with EPERM before the first byte is built. This
 * plugin transpiles with the TypeScript compiler API instead, in-process, so
 * both `npm run build` paths work everywhere:
 *   - `esbuild: false` disables the native esbuild transform;
 *   - CSS minification and JS minification are handled by terser / plain output.
 *
 * It only strips types (isolated modules): type checking is `npm run typecheck`.
 */
function typescriptTranspile() {
  return {
    name: 'cursor-bridge:ts-transpile',
    enforce: 'pre',
    transform(code, id) {
      const file = id.split('?')[0]
      if (!file || /\.d\.ts$/.test(file)) return null
      if (file.endsWith('.vue')) return transpileVueSfc(code)
      const isTypeScript = /\.[cm]?tsx?$/.test(file) || /[?&]lang\.tsx?(&|$)/.test(id)
      if (!isTypeScript) return null
      return { code: transpile(code, file), map: null }
    },
  }
}

const TRANSPILE_OPTIONS = {
  target: ts.ScriptTarget.ES2022,
  module: ts.ModuleKind.ESNext,
  moduleResolution: ts.ModuleResolutionKind.Bundler,
  jsx: ts.JsxEmit.Preserve,
  isolatedModules: true,
  esModuleInterop: true,
  useDefineForClassFields: true,
  sourceMap: false,
  inlineSourceMap: false,
  // Keep value imports that the script itself never mentions. Vue templates use
  // them, but transpileModule cannot see the template; without this it drops
  // `import { NButton } from 'naive-ui'` and the page renders inert custom tags.
  verbatimModuleSyntax: true,
}

function transpile(code, fileName) {
  const result = ts.transpileModule(code, { fileName, compilerOptions: TRANSPILE_OPTIONS })
  return result.outputText
}

/**
 * Strip `lang="ts"` from an SFC by transpiling its script block ourselves.
 *
 * @vitejs/plugin-vue hands `<script lang="ts">` to Vite's `transformWithEsbuild`,
 * i.e. back to the esbuild binary. Pre-transpiling here keeps the whole build
 * in-process and plugin-vue only ever sees plain JavaScript.
 */
function transpileVueSfc(code) {
  if (!/\slang=["']tsx?["']/.test(code)) return null
  let changed = false
  const output = code.replace(
    /<script\b([^>]*)>([\s\S]*?)<\/script>/g,
    (match, attrs, body) => {
      if (!/\slang=["']tsx?["']/.test(attrs)) return match
      changed = true
      const stripped = attrs.replace(/\s+lang=["']tsx?["']/, '')
      return `<script${stripped}>${transpile(body, 'component.ts')}</script>`
    },
  )
  return changed ? { code: output, map: null } : null
}

/**
 * Renderer build only. The Electron main process and the gateway are compiled
 * by `tsc -p tsconfig.node.json` (see `npm run build:node`).
 */
export default defineConfig({
  base: './',
  plugins: [typescriptTranspile(), vueDefinesPlugin(), vue()],
  resolve: {
    alias: {
      '@shared': fileURLToPath(new URL('./shared', import.meta.url)),
    },
  },
  esbuild: false,
  build: {
    // Deliberately outside `dist/`: that is electron-builder's output directory
    // and everything inside it is excluded from the package. With the renderer
    // in `dist/renderer` the asar contained no UI at all (P0-2).
    outDir: 'dist-renderer',
    emptyOutDir: true,
    target: 'chrome130',
    sourcemap: false,
    minify: 'terser',
    cssMinify: false,
    // Renderer assets are opened from file:// inside the packaged app; the CSP
    // in index.html forbids inline scripts, so skip the modulepreload polyfill.
    modulePreload: { polyfill: false },
    assetsInlineLimit: 4096,
  },
  server: {
    port: 5173,
    strictPort: true,
  },
})
