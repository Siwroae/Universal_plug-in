<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NCheckbox, NInput, useMessage } from "naive-ui";
import { copyWithToast } from "@/utils/clipboard";

const pattern = ref("\\b\\w+@\\w+\\.\\w+\\b");
const replacement = ref("***");
const flags = ref({ g: true, i: true, m: false, s: false });
const text = ref("联系 Ada@example.com 或 team@toolbox.dev 试试。");
const message = useMessage();
const MAX_MATCHES = 500;

const presets = [
  { name: "邮箱", value: "[\\w.+-]+@[\\w-]+\\.[\\w.-]+" },
  { name: "手机", value: "1[3-9]\\d{9}" },
  { name: "URL", value: "https?:\\/\\/[^\\s]+" },
  { name: "IPv4", value: "(?:\\d{1,3}\\.){3}\\d{1,3}" },
  { name: "中文", value: "[\\u4e00-\\u9fa5]+" },
];

const flagStr = computed(
  () => `${flags.value.g ? "g" : ""}${flags.value.i ? "i" : ""}${flags.value.m ? "m" : ""}${flags.value.s ? "s" : ""}`,
);

const result = computed(() => {
  try {
    const re = new RegExp(pattern.value, flagStr.value);
    const matches: { index: number; text: string; groups: string[]; named?: Record<string, string> }[] = [];
    if (flags.value.g) {
      for (const m of text.value.matchAll(re)) {
        const named: Record<string, string> = {};
        if (m.groups) Object.assign(named, m.groups);
        matches.push({
          index: m.index ?? 0,
          text: m[0],
          groups: m.slice(1),
          named: Object.keys(named).length ? named : undefined,
        });
        if (matches.length >= MAX_MATCHES) break;
      }
    } else {
      const m = text.value.match(re);
      if (m) {
        const named: Record<string, string> = {};
        if (m.groups) Object.assign(named, m.groups);
        matches.push({
          index: m.index ?? 0,
          text: m[0],
          groups: m.slice(1),
          named: Object.keys(named).length ? named : undefined,
        });
      }
    }
    let replaced = "";
    try {
      replaced = text.value.replace(re, replacement.value);
    } catch {
      replaced = text.value;
    }
    return { ok: true as const, matches, truncated: matches.length >= MAX_MATCHES, replaced };
  } catch (e) {
    return { ok: false as const, message: e instanceof Error ? e.message : String(e) };
  }
});

const highlighted = computed(() => {
  if (!result.value.ok) return text.value;
  try {
    return text.value.replace(new RegExp(pattern.value, flagStr.value), (m) => `⟦${m}⟧`);
  } catch {
    return text.value;
  }
});

async function copyMatches() {
  if (!result.value.ok || !result.value.matches.length) {
    message.warning("没有匹配可复制");
    return;
  }
  await copyWithToast(result.value.matches.map((m) => m.text).join("\n"), message, "已复制匹配列表");
}

function applyReplace() {
  if (result.value.ok) text.value = result.value.replaced;
}
</script>

<template>
  <div class="regex-page">
    <div class="toolbar">
      <NInput v-model:value="pattern" class="mono" placeholder="正则表达式" />
      <NCheckbox v-model:checked="flags.g">g</NCheckbox>
      <NCheckbox v-model:checked="flags.i">i</NCheckbox>
      <NCheckbox v-model:checked="flags.m">m</NCheckbox>
      <NCheckbox v-model:checked="flags.s">s</NCheckbox>
      <NButton size="small" @click="copyMatches">复制匹配</NButton>
    </div>
    <div class="toolbar">
      <NButton v-for="p in presets" :key="p.name" size="small" @click="pattern = p.value">{{ p.name }}</NButton>
    </div>
    <div class="toolbar">
      <NInput v-model:value="replacement" class="mono" placeholder="替换为（可用 $1）" style="flex:1" />
      <NButton type="primary" size="small" :disabled="!result.ok" @click="applyReplace">执行替换</NButton>
    </div>
    <textarea v-model="text" class="box" style="min-height:160px" spellcheck="false" />
    <div class="panel panel-pad" v-if="result.ok">
      <label>替换预览</label>
      <pre class="mono highlight">{{ result.replaced }}</pre>
      <NButton size="tiny" text @click="copyWithToast(result.replaced, message)">复制替换结果</NButton>
    </div>
    <div class="panel panel-pad">
      <p v-if="!result.ok" class="err">{{ result.message }}</p>
      <template v-else>
        <p :class="result.matches.length ? 'ok' : 'hint'">
          匹配 {{ result.matches.length }} 处
          <span v-if="result.truncated">（已截断至 {{ MAX_MATCHES }}）</span>
          <span v-if="!result.matches.length"> · 试试换个表达式或文本</span>
        </p>
        <pre class="mono highlight">{{ highlighted }}</pre>
        <div
          v-for="(m, i) in result.matches"
          :key="i"
          class="match"
          title="点击复制"
          @click="copyWithToast(m.text, message)"
        >
          #{{ i + 1 }} @{{ m.index }}　{{ m.text }}
          <span v-if="m.groups.length">　组：{{ m.groups.join(" | ") }}</span>
          <span v-if="m.named">　命名：{{ JSON.stringify(m.named) }}</span>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.regex-page { display: flex; flex-direction: column; gap: 12px; }
.highlight { white-space: pre-wrap; word-break: break-all; }
.match { font-family: var(--mono); font-size: 13px; padding: 4px 0; cursor: pointer; }
.match:hover { color: #b45309; }
</style>
