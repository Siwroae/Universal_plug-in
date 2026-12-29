import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import { resolve } from "path";
import { readFileSync } from "fs";

const pkg = JSON.parse(readFileSync(resolve(__dirname, "package.json"), "utf-8")) as { version: string };

export default defineConfig({
  plugins: [vue()],
  define: {
    __APP_VERSION__: JSON.stringify(pkg.version || "1.0.0"),
  },
  resolve: {
    alias: {
      "@": resolve(__dirname, "src"),
    },
  },
  server: {
    port: 5177,
    host: "127.0.0.1",
    watch: {
      ignored: ["**/dist/**", "**/build/**", "**/.venv/**"],
    },
  },
  base: "./",
  build: {
    outDir: "web",
    emptyOutDir: true,
    target: "es2020",
    minify: "esbuild",
    sourcemap: false,
  },
});
