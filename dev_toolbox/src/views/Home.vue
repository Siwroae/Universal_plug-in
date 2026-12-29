<script setup lang="ts">
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import { NButton, NEmpty } from "naive-ui";
import { categories, getTool, searchTools, tools } from "@/data/catalog";
import { formatJson } from "@/utils/json";
import { useSearchStore } from "@/stores/search";
import { useRecentsStore } from "@/stores/recents";
import { useFavoritesStore } from "@/stores/favorites";

const router = useRouter();
const search = useSearchStore();
const recents = useRecentsStore();
const favorites = useFavoritesStore();
const q = computed(() => search.q);
const jsonInput = ref(`{
  "name": "码工箱",
  "from": "sojson.com 风格的本地工具箱",
  "ready": true
}`);
const jsonOut = ref("");
const jsonMsg = ref("在首页即可校验和格式化 JSON");
const jsonOk = ref(true);

const visible = computed(() => searchTools(q.value));
const groups = computed(() =>
  categories
    .map((c) => ({ ...c, items: visible.value.filter((t) => t.category === c.id) }))
    .filter((c) => c.items.length),
);
const noMatch = computed(() => Boolean(q.value.trim()) && visible.value.length === 0);
const recentTools = computed(() =>
  recents.list.map((id) => getTool(id)).filter(Boolean).slice(0, 8),
);
const lifeShortcuts = computed(() =>
  ["media-parse", "date-calc", "income-tax", "mortgage", "kinship", "id-card", "bill-split", "bmi"]
    .map((id) => getTool(id))
    .filter(Boolean),
);

function format() {
  const res = formatJson(jsonInput.value, 2);
  if (!res.ok) {
    jsonOk.value = false;
    jsonMsg.value = res.error.line
      ? `${res.error.message}（第 ${res.error.line} 行第 ${res.error.column} 列）`
      : res.error.message;
    return;
  }
  jsonOut.value = res.text;
  jsonOk.value = true;
  jsonMsg.value = "JSON 合法，已格式化";
}

function go(id: string) {
  search.q = "";
  router.push(`/tool/${id}`);
}
</script>

<template>
  <div class="page">
    <section class="hero panel panel-pad">
      <div class="hero-copy">
        <p class="eyebrow">本地 · 即时 · 不上传</p>
        <h1>开发与生活工具箱</h1>
        <p>JSON、编码、图片、正则，以及个税、房贷、日期、记事等日常计算，全部在本机完成。</p>
      </div>
      <div class="hero-editors">
        <textarea v-model="jsonInput" class="box" spellcheck="false" />
        <textarea :value="jsonOut" class="box" readonly placeholder="格式化结果会显示在这里" />
      </div>
      <div class="toolbar">
        <NButton type="primary" @click="format">校验并格式化</NButton>
        <NButton @click="go('json-format')">打开完整 JSON 工具</NButton>
        <span :class="jsonOk ? 'ok' : 'err'">{{ jsonMsg }}</span>
      </div>
    </section>

    <section v-if="recentTools.length && !q.trim()" class="recents">
      <div class="page-head">
        <h2>最近使用</h2>
        <p>快速回到上次打开的工具</p>
      </div>
      <div class="recent-row">
        <button
          v-for="tool in recentTools"
          :key="'r-' + tool!.id"
          type="button"
          class="recent-chip"
          @click="go(tool!.id)"
        >
          <span class="dot" :style="{ background: tool!.accent }" />
          {{ tool!.name }}
          <span v-if="favorites.has(tool!.id)" class="star">★</span>
        </button>
      </div>
    </section>

    <section v-if="lifeShortcuts.length && !q.trim()" class="recents">
      <div class="page-head">
        <h2>生活常用</h2>
        <p>日期、个税、房贷、称呼、证件与记事</p>
      </div>
      <div class="recent-row">
        <button
          v-for="tool in lifeShortcuts"
          :key="'life-' + tool!.id"
          type="button"
          class="recent-chip"
          @click="go(tool!.id)"
        >
          <span class="dot" :style="{ background: tool!.accent }" />
          {{ tool!.name }}
        </button>
      </div>
    </section>

    <div v-if="noMatch" class="panel panel-pad empty-wrap">
      <NEmpty description="没有匹配的工具，试试换个关键词" />
    </div>

    <section v-for="cat in groups" :key="cat.id">
      <div class="page-head">
        <h2>{{ cat.name }}</h2>
        <p>{{ cat.desc }}</p>
      </div>
      <div class="tool-grid">
        <button
          v-for="tool in cat.items"
          :key="tool.id"
          type="button"
          class="tool-card"
          @click="go(tool.id)"
        >
          <span class="mark" :style="{ background: tool.accent }">{{ tool.name.slice(0, 1) }}</span>
          <h3>
            {{ tool.name }}
            <span v-if="favorites.has(tool.id)" class="fav">★</span>
          </h3>
          <p>{{ tool.desc }}</p>
        </button>
      </div>
    </section>

    <p class="hint">共 {{ tools.length }} 个工具。未收录 JS 混淆/加密类功能。</p>
  </div>
</template>

<style scoped>
.hero { display: flex; flex-direction: column; gap: 16px; }
.hero-copy h1 { margin: 6px 0 8px; font-size: 32px; letter-spacing: -0.04em; }
.hero-copy p { margin: 0; color: var(--muted); max-width: 720px; }
.eyebrow { font-size: 12px; letter-spacing: .16em; text-transform: uppercase; color: #b45309; }
.hero-editors { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.hero-editors .box { min-height: 220px; }
.page-head h2 { margin: 18px 0 4px; font-size: 18px; }
.recent-row { display: flex; flex-wrap: wrap; gap: 8px; }
.recent-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--line);
  background: #fff;
  border-radius: 999px;
  padding: 8px 14px;
  cursor: pointer;
  font-size: 13px;
}
.recent-chip:hover { border-color: #e8a317; }
.dot { width: 8px; height: 8px; border-radius: 50%; }
.star, .fav { color: #e8a317; font-size: 12px; }
.empty-wrap { margin-top: 12px; }
@media (max-width: 900px) {
  .hero-editors { grid-template-columns: 1fr; }
  .hero-copy h1 { font-size: 26px; }
}
</style>
