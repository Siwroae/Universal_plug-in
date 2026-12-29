<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { NButton, NEmpty, NIcon, NInput, NModal } from "naive-ui";
import { SearchOutline, MenuOutline, InformationCircleOutline, Star } from "@vicons/ionicons5";
import { categories, getTool, searchTools, tools, type CategoryId } from "@/data/catalog";
import { useSearchStore } from "@/stores/search";
import { useFavoritesStore } from "@/stores/favorites";
import { useRecentsStore } from "@/stores/recents";

const APP_VERSION = typeof __APP_VERSION__ !== "undefined" ? __APP_VERSION__ : "1.0.0";

const route = useRoute();
const router = useRouter();
const search = useSearchStore();
const favorites = useFavoritesStore();
const recents = useRecentsStore();
const q = computed({
  get: () => search.q,
  set: (v: string) => { search.q = v; },
});
const mobileOpen = ref(false);
const aboutOpen = ref(false);
const opened = ref<Record<string, boolean>>({});

const filtered = computed(() => searchTools(q.value));
const grouped = computed(() =>
  categories.map((c) => ({
    ...c,
    items: filtered.value.filter((t) => t.category === c.id),
  })).filter((c) => c.items.length),
);

const favTools = computed(() =>
  favorites.list.map((id) => getTool(id)).filter(Boolean).filter((t) => {
    if (!q.value.trim()) return true;
    return filtered.value.some((f) => f.id === t!.id);
  }),
);

const noMatch = computed(() => Boolean(q.value.trim()) && filtered.value.length === 0);

function goHome() {
  q.value = "";
  router.push("/");
  mobileOpen.value = false;
}

function goTool(id: string) {
  q.value = "";
  router.push(`/tool/${id}`);
  mobileOpen.value = false;
}

function isActive(id: string) {
  return route.params.id === id;
}

function currentCategory(): CategoryId | undefined {
  return tools.find((t) => t.id === route.params.id)?.category;
}

function catActive(id: CategoryId) {
  return currentCategory() === id;
}

function expanded(id: string) {
  if (q.value.trim()) return true;
  if (id in opened.value) return opened.value[id];
  return id === currentCategory();
}

function toggleCat(id: string) {
  if (q.value.trim()) return;
  opened.value = { ...opened.value, [id]: !expanded(id) };
}

watch(
  () => route.params.id,
  () => {
    const id = currentCategory();
    if (id) opened.value = { ...opened.value, [id]: true };
  },
  { immediate: true },
);
</script>

<template>
  <div class="shell">
    <aside class="side" :class="{ open: mobileOpen }">
      <button class="brand" type="button" @click="goHome">
        <span class="logo">{ }</span>
        <span>
          <strong>码工箱</strong>
          <small>v{{ APP_VERSION }} · 本地工具</small>
        </span>
      </button>
      <div class="side-search">
        <NInput v-model:value="q" size="small" clearable placeholder="搜索工具">
          <template #prefix>
            <NIcon :component="SearchOutline" />
          </template>
        </NInput>
      </div>
      <nav class="nav">
        <section v-if="favTools.length">
          <h4>收藏</h4>
          <button
            v-for="tool in favTools"
            :key="'fav-' + tool!.id"
            type="button"
            class="nav-item"
            :class="{ on: isActive(tool!.id) }"
            @click="goTool(tool!.id)"
          >
            <NIcon :component="Star" :size="12" style="margin-right: 4px; color: #e8a317" />
            {{ tool!.name }}
          </button>
        </section>
        <div v-if="noMatch" class="nav-empty">
          <NEmpty description="没有匹配的工具" size="small" />
        </div>
        <section v-for="cat in grouped" :key="cat.id">
          <button type="button" class="cat-btn" :class="{ on: catActive(cat.id) }" @click="toggleCat(cat.id)">
            <span>{{ expanded(cat.id) ? "▾" : "▸" }}</span>
            {{ cat.name }}
          </button>
          <template v-if="expanded(cat.id)">
            <button
              v-for="tool in cat.items"
              :key="tool.id"
              type="button"
              class="nav-item"
              :class="{ on: isActive(tool.id) }"
              @click="goTool(tool.id)"
            >
              {{ tool.name }}
            </button>
          </template>
        </section>
      </nav>
    </aside>
    <div v-if="mobileOpen" class="mask" @click="mobileOpen = false" />
    <div class="main">
      <header class="top">
        <NButton class="menu-btn" quaternary @click="mobileOpen = !mobileOpen">
          <template #icon><NIcon :component="MenuOutline" /></template>
        </NButton>
        <div class="top-search">
          <NInput v-model:value="q" round placeholder="搜索 JSON、个税、房贷、图片…">
            <template #prefix>
              <NIcon :component="SearchOutline" />
            </template>
          </NInput>
        </div>
        <button class="badge" type="button" @click="aboutOpen = true">
          本地处理 · v{{ APP_VERSION }}
          <NIcon :component="InformationCircleOutline" :size="14" />
        </button>
      </header>
      <div class="content">
        <slot />
      </div>
    </div>

    <NModal v-model:show="aboutOpen" preset="card" title="关于码工箱" style="width: 420px" :bordered="false">
      <p><strong>码工箱</strong> v{{ APP_VERSION }}</p>
      <p>本地工具箱，覆盖开发与日常生活计算，共 {{ tools.length }} 个工具。</p>
      <ul class="about-list">
        <li>全部在本地处理，不上传网络</li>
        <li>可打包为 Windows 桌面程序</li>
        <li>最近使用 {{ recents.list.length }} 个 · 收藏 {{ favorites.list.length }} 个</li>
      </ul>
      <template #footer>
        <NButton type="primary" @click="aboutOpen = false">知道了</NButton>
      </template>
    </NModal>
  </div>
</template>

<style scoped>
.shell {
  display: flex;
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
}
.side {
  width: 248px;
  flex-shrink: 0;
  height: 100%;
  background: linear-gradient(180deg, var(--navy), #0d1c2c);
  color: #e8eef5;
  padding: 18px 14px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  overflow: hidden;
}
.brand {
  display: flex;
  gap: 10px;
  align-items: center;
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
  text-align: left;
  flex-shrink: 0;
}
.logo {
  width: 38px;
  height: 38px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  background: var(--amber);
  color: #12263a;
  font-family: var(--mono);
  font-weight: 700;
}
.brand strong { display: block; font-size: 16px; }
.brand small { color: #9aa8b8; font-size: 12px; }
.side-search { flex-shrink: 0; }
.side-search :deep(.n-input) { --n-color: #1b3a55; --n-border: #27445f; --n-text-color: #fff; }
.nav {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding-right: 2px;
  scrollbar-width: thin;
  scrollbar-color: rgba(232, 163, 23, 0.35) transparent;
}
.nav::-webkit-scrollbar { width: 6px; }
.nav::-webkit-scrollbar-track { background: transparent; margin: 4px 0; }
.nav::-webkit-scrollbar-thumb {
  background: rgba(148, 163, 184, 0.28);
  border-radius: 999px;
  border: 1px solid transparent;
  background-clip: padding-box;
}
.nav::-webkit-scrollbar-thumb:hover { background: rgba(232, 163, 23, 0.55); }
.nav::-webkit-scrollbar-thumb:active { background: rgba(232, 163, 23, 0.75); }
.nav::-webkit-scrollbar-corner { background: transparent; }
.nav section { margin-bottom: 14px; }
.nav h4 {
  margin: 0 0 6px;
  font-size: 11px;
  letter-spacing: .12em;
  text-transform: uppercase;
  color: #8ea0b3;
}
.cat-btn {
  width: 100%;
  margin: 0 0 6px;
  padding: 4px 2px;
  border: 0;
  background: transparent;
  text-align: left;
  font-size: 11px;
  letter-spacing: .12em;
  text-transform: uppercase;
  color: #8ea0b3;
  cursor: pointer;
}
.cat-btn span { display: inline-block; width: 14px; letter-spacing: 0; }
.cat-btn.on, .cat-btn:hover { color: var(--amber); }
.nav-item {
  width: 100%;
  text-align: left;
  border: 0;
  background: transparent;
  color: #d5deea;
  padding: 7px 10px;
  border-radius: 8px;
  cursor: pointer;
  display: flex;
  align-items: center;
}
.nav-item:hover { background: rgba(255,255,255,.06); }
.nav-item.on { background: rgba(232, 163, 23, .16); color: #ffd36a; }
.nav-empty { padding: 24px 8px; opacity: .85; }
.nav-empty :deep(.n-empty .n-empty__description) { color: #9aa8b8; }
.main {
  flex: 1;
  min-width: 0;
  height: 100%;
  overflow: auto;
  display: flex;
  flex-direction: column;
}
.top {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px 22px 8px;
  flex-shrink: 0;
  position: sticky;
  top: 0;
  z-index: 5;
  background:
    linear-gradient(180deg, rgba(243, 239, 230, 0.96), rgba(243, 239, 230, 0.88));
  backdrop-filter: blur(8px);
}
.top-search { flex: 1; max-width: 560px; }
.badge {
  margin-left: auto;
  height: 34px;
  box-sizing: border-box;
  font-size: 12px;
  color: var(--muted);
  background: rgba(255,255,255,.7);
  border: 1px solid var(--line);
  padding: 0 12px;
  border-radius: 999px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.badge:hover { border-color: #e8a317; color: #b45309; }
.content { padding: 8px 22px 28px; flex: 1; }
.menu-btn { display: none; }
.mask { display: none; }
.about-list { margin: 12px 0 0; padding-left: 18px; color: var(--muted); line-height: 1.7; }

@media (max-width: 960px) {
  .side {
    position: fixed;
    inset: 0 auto 0 0;
    z-index: 20;
    height: 100vh;
    height: 100dvh;
    transform: translateX(-100%);
    transition: transform .2s ease;
  }
  .side.open { transform: none; }
  .menu-btn { display: inline-flex; }
  .mask { display: block; position: fixed; inset: 0; background: rgba(0,0,0,.35); z-index: 19; }
  .badge { display: none; }
}
</style>
