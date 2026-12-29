<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, useMessage } from "naive-ui";
import { marked } from "marked";
import PaneActions from "@/components/PaneActions.vue";
import { downloadText, downloadWithToast } from "@/utils/clipboard";

const SAMPLE = `# 码工箱

本地开发工具箱。

## 特性

- **本地处理**，不上传
- 支持 JSON / 编码 / 前端工具

\`\`\`ts
const ok = true;
\`\`\`

> 粘贴 Markdown 即可预览
`;

const input = ref(SAMPLE);
const message = useMessage();

marked.setOptions({ breaks: true, gfm: true });

const html = computed(() => {
  try {
    return marked.parse(input.value) as string;
  } catch (e) {
    return `<p class="err">${e instanceof Error ? e.message : String(e)}</p>`;
  }
});

const fullHtml = computed(
  () => `<!DOCTYPE html><html><head><meta charset="utf-8"><title>preview</title>
<style>body{font-family:system-ui,sans-serif;max-width:720px;margin:24px auto;line-height:1.6;padding:0 16px}
pre{background:#1e2433;color:#d7deea;padding:12px;border-radius:8px;overflow:auto}
code{font-family:ui-monospace,monospace}blockquote{border-left:4px solid #e8a317;margin:0;padding-left:12px;color:#667085}</style>
</head><body>${html.value}</body></html>`,
);

async function downloadHtml() {
  await downloadWithToast(message, () => downloadText("preview.html", fullHtml.value, "text/html"));
}
</script>

<template>
  <div class="md-page">
    <div class="toolbar">
      <NButton type="primary" @click="downloadHtml">导出 HTML</NButton>
      <NButton quaternary @click="input = SAMPLE">填入示例</NButton>
    </div>
    <div class="editor-grid">
      <div class="editor-col">
        <PaneActions label="Markdown" :value="input" @clear="input = ''" />
        <textarea v-model="input" class="box" spellcheck="false" />
      </div>
      <div class="editor-col panel panel-pad preview" v-html="html" />
    </div>
  </div>
</template>

<style scoped>
.md-page { display: flex; flex-direction: column; gap: 12px; }
.preview {
  overflow: auto;
  min-height: 360px;
  line-height: 1.65;
}
.preview :deep(h1), .preview :deep(h2), .preview :deep(h3) { margin: 0.8em 0 0.4em; }
.preview :deep(pre) {
  background: #1e2433;
  color: #d7deea;
  padding: 12px;
  border-radius: 8px;
  overflow: auto;
}
.preview :deep(code) { font-family: var(--mono); font-size: 13px; }
.preview :deep(blockquote) {
  border-left: 4px solid #e8a317;
  margin: 0;
  padding-left: 12px;
  color: var(--muted);
}
</style>
