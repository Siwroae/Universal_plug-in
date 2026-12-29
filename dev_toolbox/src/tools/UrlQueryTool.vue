<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { NButton, NInput, useMessage } from "naive-ui";
import { copyWithToast } from "@/utils/clipboard";

interface Pair { key: string; value: string }

const SAMPLE = "https://api.example.com/search?q=%E7%A0%81%E5%B7%A5%E7%AE%B1&page=1&sort=desc";
const raw = ref(SAMPLE);
const base = ref("");
const pairs = ref<Pair[]>([]);
const message = useMessage();
const err = ref("");

function parse() {
  err.value = "";
  try {
    let urlStr = raw.value.trim();
    if (!urlStr) {
      base.value = "";
      pairs.value = [];
      return;
    }
    if (!/^https?:\/\//i.test(urlStr) && !urlStr.startsWith("?")) {
      if (urlStr.includes("=") && !urlStr.includes("://")) urlStr = `https://example.com/?${urlStr.replace(/^\?/, "")}`;
      else urlStr = `https://${urlStr}`;
    }
    if (urlStr.startsWith("?")) urlStr = `https://example.com/${urlStr}`;
    const u = new URL(urlStr);
    base.value = `${u.origin}${u.pathname}`;
    pairs.value = [...u.searchParams.entries()].map(([key, value]) => ({ key, value }));
    if (!pairs.value.length && u.search) {
      // fallback
      pairs.value = u.search.replace(/^\?/, "").split("&").filter(Boolean).map((p) => {
        const i = p.indexOf("=");
        return { key: decodeURIComponent(i < 0 ? p : p.slice(0, i)), value: decodeURIComponent(i < 0 ? "" : p.slice(i + 1)) };
      });
    }
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  }
}

const built = computed(() => {
  const qs = pairs.value
    .filter((p) => p.key)
    .map((p) => `${encodeURIComponent(p.key)}=${encodeURIComponent(p.value)}`)
    .join("&");
  if (!base.value) return qs ? `?${qs}` : "";
  return qs ? `${base.value}?${qs}` : base.value;
});

watch(raw, parse, { immediate: true });

function addRow() {
  pairs.value.push({ key: "", value: "" });
}

function removeRow(i: number) {
  pairs.value.splice(i, 1);
}

function applyBuilt() {
  raw.value = built.value;
  parse();
}
</script>

<template>
  <div class="query-page">
    <div class="toolbar">
      <NButton type="primary" @click="parse">解析</NButton>
      <NButton @click="applyBuilt">写回 URL</NButton>
      <NButton @click="addRow">加参数</NButton>
      <NButton quaternary @click="raw = SAMPLE">示例</NButton>
      <NButton @click="copyWithToast(built, message)">复制结果</NButton>
    </div>
    <label class="hint">完整 URL 或 query 字符串</label>
    <NInput v-model:value="raw" type="textarea" :autosize="{ minRows: 2, maxRows: 4 }" class="mono" />
    <p v-if="err" class="err">{{ err }}</p>
    <div class="panel panel-pad">
      <label>路径（不含 query）</label>
      <NInput v-model:value="base" class="mono" placeholder="https://example.com/path" />
      <div class="rows">
        <div v-for="(p, i) in pairs" :key="i" class="row">
          <NInput v-model:value="p.key" placeholder="key" class="mono" />
          <NInput v-model:value="p.value" placeholder="value" class="mono" />
          <NButton text type="error" @click="removeRow(i)">删</NButton>
        </div>
      </div>
    </div>
    <div class="panel panel-pad">
      <label>生成结果</label>
      <pre class="mono result">{{ built || "（空）" }}</pre>
    </div>
  </div>
</template>

<style scoped>
.query-page { display: flex; flex-direction: column; gap: 10px; }
.rows { display: flex; flex-direction: column; gap: 8px; margin-top: 12px; }
.row { display: grid; grid-template-columns: 1fr 1fr auto; gap: 8px; align-items: center; }
.result { margin: 8px 0 0; white-space: pre-wrap; word-break: break-all; }
</style>
