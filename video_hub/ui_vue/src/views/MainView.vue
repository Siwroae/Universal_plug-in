<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import {
  NButton,
  NCheckbox,
  NEmpty,
  NInput,
  NModal,
  NSelect,
  NSpace,
  NSwitch,
  NTag,
  useDialog,
  useMessage,
} from "naive-ui";
import { useAppStore } from "@/stores/app";
import * as api from "@/api/client";
import ThumbCover from "@/components/ThumbCover.vue";
import type { LibraryItem, VideoItem } from "@/types";

const store = useAppStore();
const message = useMessage();
const dialog = useDialog();
const settingsOpen = ref(false);
const searchInputRef = ref<{ focus: () => void } | null>(null);
const draftProxy = ref("");
const draftSources = ref<string[]>([]);
const draftYoutubeKey = ref("");
const draftPexelsKey = ref("");
const draftPixabayKey = ref("");
const draftInstagramKey = ref("");
const draftForeignOnly = ref(true);
const draftNsfw = ref(false);
const DEFAULT_MAX_DURATION = 60;
const MAX_DURATION_OPTIONS = [
  { label: "60 秒（默认，短视频）", value: 60 },
  { label: "3 分钟", value: 180 },
  { label: "10 分钟（适合 B 站）", value: 600 },
  { label: "不限", value: 0 },
];
const MAX_DURATION_VALUES = MAX_DURATION_OPTIONS.map((opt) => opt.value);
const draftMaxDuration = ref(DEFAULT_MAX_DURATION);

/**
 * 后端只认 60 / 180 / 600 / 0（0 = 不限），其余值一律回落到 60。
 * 接口把 max_duration 写成字符串、null、数组、NaN、负数、超大数时都不会让设置面板炸掉。
 */
function normalizeMaxDuration(raw: unknown): number {
  let value: number;
  if (typeof raw === "number") {
    value = raw;
  } else if (typeof raw === "string" && /^\s*\d+\s*$/.test(raw)) {
    value = Number(raw);
  } else {
    // null / undefined / 布尔 / 数组 / 对象 / 空串 / 非数字串：一律按默认值处理
    return DEFAULT_MAX_DURATION;
  }
  if (!Number.isFinite(value)) return DEFAULT_MAX_DURATION;
  return MAX_DURATION_VALUES.includes(value) ? value : DEFAULT_MAX_DURATION;
}

const maxDurationText = computed(() => durationLabel(normalizeMaxDuration(store.config?.max_duration)));

function durationLabel(seconds: number) {
  if (!seconds) return "不限时长";
  return seconds % 60 === 0 ? `${seconds / 60} 分钟` : `${seconds} 秒`;
}
const END_LIST_COPY = "已加载全部内容";
const proxyChecking = ref(false);
const netResults = ref<Record<string, { ok: boolean; status: number }>>({});
const hoverKey = ref("");
let hoverTimer = 0;

function previewEnter(item: VideoItem) {
  window.clearTimeout(hoverTimer);
  if (!item.media_url) {
    hoverKey.value = "";
    return;
  }
  const key = store.keyOf(item);
  hoverTimer = window.setTimeout(() => {
    hoverKey.value = key;
  }, 320);
}

function previewLeave() {
  window.clearTimeout(hoverTimer);
  hoverKey.value = "";
}
const libraryFilter = ref("全部");
const errorsOpen = ref(false);
const playbackFailed = ref(false);
const embedStalled = ref(false);
let embedTimer = 0;
const sourceTabs = computed(() => {
  const cfg = store.config;
  const enabled = new Set(cfg?.sources || []);
  const browse = cfg?.browse_sources?.length
    ? cfg.browse_sources
    : [
        "youtube",
        "bilibili",
        "dailymotion",
        "peertube",
        "archive",
        "odysee",
        "wikimedia",
        "pexels",
        "pixabay",
      ];
  const labels: Record<string, string> = {
    dailymotion: "Dailymotion",
    peertube: "PeerTube",
    archive: "Archive",
    odysee: "Odysee",
    wikimedia: "维基",
    pexels: "Pexels",
    pixabay: "Pixabay",
    bilibili: "哔哩哔哩",
  };
  const tabs: { label: string; value: string }[] = [{ label: "推荐", value: "all" }];
  for (const id of browse) {
    if (!enabled.has(id)) continue;
    if (id === "youtube") {
      if (cfg?.youtube_api_key) tabs.push({ label: "YouTube", value: "youtube" });
      tabs.push({ label: "频道", value: "channels" });
      continue;
    }
    tabs.push({ label: labels[id] || id, value: id });
  }
  return tabs;
});
const scroller = ref<HTMLElement | null>(null);
const sentinel = ref<HTMLElement | null>(null);
const feedEl = ref<HTMLElement | null>(null);
let observer: IntersectionObserver | null = null;
let wheelLock = 0;
let touchStartY = 0;

const sourceOptions = [
  { label: "YouTube（搜索需 Key，频道在顶栏单独看）", value: "youtube" },
  { label: "哔哩哔哩（国内，免 Key，≤10 分钟）", value: "bilibili" },
  { label: "Dailymotion（免 Key）", value: "dailymotion" },
  { label: "PeerTube（免 Key）", value: "peertube" },
  { label: "Internet Archive（免 Key）", value: "archive" },
  { label: "Odysee（免 Key）", value: "odysee" },
  { label: "维基视频（免 Key）", value: "wikimedia" },
  { label: "Pexels（需 API Key）", value: "pexels" },
  { label: "Pixabay（需 API Key）", value: "pixabay" },
];

const linkOnlySources = [
  { label: "TikTok（仅支持粘贴链接，不能刷关键词流）", value: "tiktok" },
  { label: "Instagram（仅支持粘贴链接，不能刷关键词流）", value: "instagram" },
  { label: "抖音（仅支持粘贴链接，不能刷关键词流）", value: "douyin" },
  { label: "快手（仅支持粘贴链接，不能刷关键词流）", value: "kuaishou" },
];

const sourceLabel: Record<string, string> = {
  youtube: "YouTube",
  bilibili: "哔哩哔哩",
  tiktok: "TikTok",
  instagram: "Instagram",
  douyin: "抖音",
  kuaishou: "快手",
  dailymotion: "Dailymotion",
  peertube: "PeerTube",
  archive: "Archive",
  odysee: "Odysee",
  wikimedia: "维基",
  pexels: "Pexels",
  pixabay: "Pixabay",
};

const groupedCats = computed(() => {
  const map = new Map<string, typeof store.categories>();
  for (const c of store.categories) {
    if (c.pinned) continue;
    const list = map.get(c.group) || [];
    list.push(c);
    map.set(c.group, list);
  }
  return [...map.entries()];
});

const currentCat = computed(() => store.categories.find((c) => c.id === store.categoryId));

const libraryItems = computed(() => {
  if (libraryFilter.value === "全部") return store.library;
  return store.library.filter((i) => i.category === libraryFilter.value);
});

const displayItems = computed(() => {
  if (store.tab === "library") {
    return libraryItems.value.map(libraryToVideo);
  }
  return store.items;
});

const groupOptions = computed(() => [
  { label: `全部 (${store.library.length})`, value: "全部" },
  ...Object.entries(store.groups).map(([name, count]) => ({
    label: `${name} (${count})`,
    value: name,
  })),
]);

const feedIndex = computed(() => {
  const cur = store.playing;
  if (!cur) return -1;
  return displayItems.value.findIndex((i) => store.keyOf(i) === store.keyOf(cur));
});

function libraryToVideo(item: LibraryItem): VideoItem {
  return {
    id: String(item.id).includes(":") ? String(item.id).split(":").slice(1).join(":") : item.id,
    source: item.source,
    title: item.title,
    author: item.author,
    thumb: item.thumb,
    page_url: item.page_url,
    embed_url: item.embed_url,
    media_url: item.media_url || "",
    duration: item.duration,
    tags: [],
    category: item.category,
    region: item.region,
  };
}

function mediaSrc(url: string) {
  return url ? api.imageSrc(url) : "";
}

function playbackSrc(url: string) {
  return api.mediaPlaySrc(url);
}

const foreignDown = computed(
  () => Boolean(store.config?.suggested_proxy) && !store.config?.http_proxy && store.errors.length > 0,
);

const noEmbedHint = computed(() => {
  const source = store.playing?.source || "";
  if (source === "bilibili") {
    return "B 站播放器没加载出来。B 站是直连的，确认能打开 player.bilibili.com，或点「原站打开」。";
  }
  return "画面没有出来。国内看嵌入页通常要先开代理。";
});

watch(
  () => (store.playing ? store.keyOf(store.playing) : ""),
  () => {
    playbackFailed.value = false;
    embedStalled.value = false;
    window.clearTimeout(embedTimer);
    const item = store.playing;
    if (item && !item.media_url && item.embed_url) {
      embedTimer = window.setTimeout(() => {
        embedStalled.value = true;
      }, 8000);
    }
  },
);

watch(
  () => store.errors.join("\n"),
  () => {
    errorsOpen.value = false;
  },
);

function looksLikeUrl(text: string) {
  const value = text.trim();
  return (
    /^https?:\/\//i.test(value) ||
    /^(www\.|youtu\.be\/|v\.douyin|v\.kuaishou|b23\.tv\/|bilibili\.com\/)/i.test(value)
  );
}

function playFrame(item: VideoItem) {
  if (item.media_url) return "";
  // 嵌入播放器必须直连：B 站 / YouTube 会校验 Referer 与顶层窗口，经 /api/proxy 必然拒播。
  return api.embedSrc(item.embed_url);
}

function formatDuration(sec: number) {
  if (!sec) return "";
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

function settingsDraftSnapshot() {
  return {
    http_proxy: draftProxy.value.trim(),
    sources: [...draftSources.value].sort().join(","),
    youtube_api_key: draftYoutubeKey.value.trim(),
    pexels_api_key: draftPexelsKey.value.trim(),
    pixabay_api_key: draftPixabayKey.value.trim(),
    instagram_access_token: draftInstagramKey.value.trim(),
    proxy_foreign_only: draftForeignOnly.value,
    purity: draftNsfw.value ? "nsfw" : "sfw",
    max_duration: normalizeMaxDuration(draftMaxDuration.value),
  };
}

function configSnapshot() {
  const cfg = store.config;
  if (!cfg) return null;
  return {
    http_proxy: (cfg.http_proxy || cfg.suggested_proxy || "").trim(),
    sources: [...(cfg.sources || [])].sort().join(","),
    youtube_api_key: (cfg.youtube_api_key || "").trim(),
    pexels_api_key: (cfg.pexels_api_key || "").trim(),
    pixabay_api_key: (cfg.pixabay_api_key || "").trim(),
    instagram_access_token: (cfg.instagram_access_token || "").trim(),
    proxy_foreign_only: cfg.proxy_foreign_only ?? true,
    purity: cfg.purity === "nsfw" ? "nsfw" : "sfw",
    max_duration: normalizeMaxDuration(cfg.max_duration),
  };
}

const settingsDirty = computed(() => {
  const saved = configSnapshot();
  if (!saved) return false;
  return JSON.stringify(settingsDraftSnapshot()) !== JSON.stringify(saved);
});

function openSettings() {
  draftProxy.value = store.config?.http_proxy || store.config?.suggested_proxy || "";
  draftSources.value = [...(store.config?.sources || [])];
  draftYoutubeKey.value = store.config?.youtube_api_key || "";
  draftPexelsKey.value = store.config?.pexels_api_key || "";
  draftPixabayKey.value = store.config?.pixabay_api_key || "";
  draftInstagramKey.value = store.config?.instagram_access_token || "";
  draftForeignOnly.value = store.config?.proxy_foreign_only ?? true;
  draftNsfw.value = store.config?.purity === "nsfw";
  draftMaxDuration.value = normalizeMaxDuration(store.config?.max_duration);
  settingsOpen.value = true;
}

function requestCloseSettings() {
  if (!settingsDirty.value) {
    settingsOpen.value = false;
    return;
  }
  dialog.warning({
    title: "放弃未保存的更改？",
    content: "设置已修改，关闭将丢失更改。",
    positiveText: "放弃",
    negativeText: "继续编辑",
    onPositiveClick: () => {
      settingsOpen.value = false;
    },
  });
}

function onSettingsShowUpdate(show: boolean) {
  if (show) {
    settingsOpen.value = true;
    return;
  }
  requestCloseSettings();
}

const browseIds = [
  "youtube",
  "bilibili",
  "dailymotion",
  "peertube",
  "archive",
  "odysee",
  "wikimedia",
  "pexels",
  "pixabay",
];

async function saveSettings() {
  store.config = await api.saveConfig({
    http_proxy: draftProxy.value,
    youtube_api_key: draftYoutubeKey.value,
    pexels_api_key: draftPexelsKey.value,
    pixabay_api_key: draftPixabayKey.value,
    instagram_access_token: draftInstagramKey.value,
    sources: draftSources.value.filter((s) => browseIds.includes(s)),
    proxy_foreign_only: draftForeignOnly.value,
    purity: draftNsfw.value ? "nsfw" : "sfw",
    max_duration: normalizeMaxDuration(draftMaxDuration.value),
  });
  settingsOpen.value = false;
  message.success("设置已保存");
  await store.reloadCategories();
  await store.search();
}

async function retryBootstrap() {
  try {
    await store.bootstrap();
    message.success("已重新连接");
  } catch {
    message.error(store.bootstrapError || "启动失败，请重试");
  }
}

async function enableSuggestedProxy() {
  const proxy = store.config?.suggested_proxy;
  if (!proxy) return;
  draftProxy.value = proxy;
  store.config = await api.saveConfig({ http_proxy: proxy });
  message.success(`已启用代理 ${proxy}`);
  await store.search();
}

async function pingNetwork() {
  proxyChecking.value = true;
  try {
    const data = await api.checkNetwork();
    netResults.value = data.results;
    const ok = Object.values(data.results).filter((x) => x.ok).length;
    message.info(`连通 ${ok}/${Object.keys(data.results).length} 个平台`);
  } catch {
    message.error("网络检测失败");
  } finally {
    proxyChecking.value = false;
  }
}

async function chooseCat(id: string) {
  store.categoryId = id;
  store.tab = "browse";
  await store.search();
}

async function doSearch() {
  store.tab = "browse";
  const q = store.query.trim();
  if (looksLikeUrl(q)) {
    try {
      const item = await api.resolveUrl(q.startsWith("http") ? q : `https://${q}`);
      if (item) {
        play(item);
        return;
      }
    } catch {
      /* 回退到搜索接口识别链接 */
    }
  }
  await store.search();
  if (looksLikeUrl(q) && store.items.length === 1) play(store.items[0]);
}

async function pickSource(value: string) {
  store.browseSource = value;
  store.tab = "browse";
  await store.search();
}

function play(item: VideoItem) {
  store.playing = item;
}

function closeFeed() {
  store.playing = null;
}

async function feedNext() {
  if (!store.playing) return;
  const i = feedIndex.value;
  if (i >= displayItems.value.length - 3 && store.tab === "browse") {
    await store.loadMore();
  }
  const next = displayItems.value[i + 1];
  if (next) store.playing = next;
}

function feedPrev() {
  const i = feedIndex.value;
  if (i > 0) store.playing = displayItems.value[i - 1];
}

function onFeedWheel(e: WheelEvent) {
  if (Math.abs(e.deltaY) < 24) return;
  const now = Date.now();
  if (now - wheelLock < 520) return;
  wheelLock = now;
  if (e.deltaY > 0) void feedNext();
  else feedPrev();
}

function onFeedTouchStart(e: TouchEvent) {
  touchStartY = e.changedTouches[0]?.clientY || 0;
}

function onFeedTouchEnd(e: TouchEvent) {
  const y = e.changedTouches[0]?.clientY || 0;
  const dy = touchStartY - y;
  if (Math.abs(dy) < 56) return;
  if (dy > 0) void feedNext();
  else feedPrev();
}

function isTypingTarget(target: EventTarget | null) {
  const el = target as HTMLElement | null;
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || el.isContentEditable;
}

function onKey(e: KeyboardEvent) {
  if (e.key === "Escape") {
    if (settingsOpen.value) {
      e.preventDefault();
      requestCloseSettings();
      return;
    }
    if (store.playing) {
      e.preventDefault();
      closeFeed();
    }
    return;
  }
  if (e.key === "/" && !store.playing && !settingsOpen.value && !isTypingTarget(e.target)) {
    e.preventDefault();
    searchInputRef.value?.focus();
    return;
  }
  if (!store.playing) return;
  if (e.key === "ArrowDown" || e.key === "ArrowRight" || e.key === " ") {
    e.preventDefault();
    void feedNext();
  } else if (e.key === "ArrowUp" || e.key === "ArrowLeft") {
    e.preventDefault();
    feedPrev();
  }
}

function openOrigin(item: VideoItem) {
  if (item.page_url) window.open(item.page_url, "_blank");
}

async function fav(item: VideoItem) {
  try {
    await store.favorite(item);
    message.success("已收藏");
  } catch (e) {
    message.error(e instanceof Error ? e.message : "收藏失败");
  }
}

async function unfav(item: LibraryItem | VideoItem) {
  const id = "saved_at" in item ? item.id : store.keyOf(item);
  await api.deleteLibrary(id);
  await store.loadLibrary();
  message.success("已取消收藏");
}

async function showLibrary() {
  store.tab = "library";
  closeFeed();
  await store.loadLibrary();
}

function maybeFillViewport() {
  const el = scroller.value;
  if (!el || store.tab !== "browse") return;
  if (store.hasMore && !store.loading && !store.loadingMore && el.scrollHeight <= el.clientHeight + 80) {
    void store.loadMore();
  }
}

function onScrollerScroll() {
  const el = scroller.value;
  if (!el || store.tab !== "browse") return;
  if (el.scrollTop + el.clientHeight >= el.scrollHeight - 320) {
    void store.loadMore();
  }
}

function bindObserver() {
  observer?.disconnect();
  if (!sentinel.value) return;
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((e) => e.isIntersecting)) void store.loadMore();
    },
    { root: scroller.value, rootMargin: "320px 0px", threshold: 0 },
  );
  observer.observe(sentinel.value);
  maybeFillViewport();
}

watch(
  () => [store.tab, store.items.length, store.hasMore, store.loading, sentinel.value],
  async () => {
    await nextTick();
    bindObserver();
    maybeFillViewport();
  },
);

onMounted(() => {
  void store.bootstrap().catch(() => {
    message.error(store.bootstrapError || "应用启动失败，请重试");
  });
  void nextTick().then(() => {
    bindObserver();
    scroller.value?.addEventListener("scroll", onScrollerScroll, { passive: true });
  });
  window.addEventListener("keydown", onKey);
});

onUnmounted(() => {
  observer?.disconnect();
  scroller.value?.removeEventListener("scroll", onScrollerScroll);
  window.removeEventListener("keydown", onKey);
  window.clearTimeout(embedTimer);
  window.clearTimeout(hoverTimer);
});
</script>

<template>
  <div class="app">
    <aside class="side">
      <div class="brand">
        <div class="logo">VH</div>
        <div>
          <div class="title">Video Hub</div>
          <div class="sub">短视频聚合</div>
        </div>
      </div>
      <button class="nav" :class="{ on: store.tab === 'browse' }" @click="store.tab = 'browse'">发现</button>
      <button class="nav" :class="{ on: store.tab === 'library' }" @click="showLibrary">收藏</button>
      <div class="cats">
        <button
          v-for="c in store.categories.filter((x) => x.pinned)"
          :key="c.id"
          class="cat"
          :class="{ on: store.categoryId === c.id && store.tab === 'browse' }"
          @click="chooseCat(c.id)"
        >
          {{ c.name }}
        </button>
        <div v-for="[group, list] in groupedCats" :key="group" class="group">
          <div class="gname">{{ group }}</div>
          <button
            v-for="c in list"
            :key="c.id"
            class="cat"
            :class="{ on: store.categoryId === c.id && store.tab === 'browse' }"
            @click="chooseCat(c.id)"
          >
            {{ c.name }}
          </button>
        </div>
      </div>
    </aside>

    <main class="main">
      <header class="search-row">
        <NInput
          ref="searchInputRef"
          v-model:value="store.query"
          clearable
          placeholder="搜索公开短片关键词；抖音 / 快手 / TikTok / Instagram 请粘贴链接"
          @keyup.enter="doSearch"
        />
        <NButton type="primary" :loading="store.loading" @click="doSearch">搜索</NButton>
        <NButton @click="openSettings">设置 / 代理</NButton>
      </header>

      <div v-if="store.bootstrapError" class="bootstrap-bar">
        <span>{{ store.bootstrapError }}</span>
        <NButton type="primary" size="small" :loading="store.bootstrapping" @click="retryBootstrap">
          重试连接
        </NButton>
      </div>

      <div v-if="foreignDown" class="proxy-bar">
        {{ store.errors.length }} 个源不可用。检测到系统代理 {{ store.config?.suggested_proxy }}。
        <NButton size="small" type="primary" @click="enableSuggestedProxy">启用代理并重试</NButton>
      </div>
      <div v-else-if="store.config?.suggested_proxy && !store.config?.http_proxy" class="proxy-bar">
        检测到系统代理 {{ store.config.suggested_proxy }}，国外源可走它。
        <NButton size="tiny" type="primary" @click="enableSuggestedProxy">一键启用</NButton>
      </div>

      <div v-if="store.tab === 'library'" class="filters-row">
        <NSelect v-model:value="libraryFilter" :options="groupOptions" style="width: 220px" />
      </div>
      <div v-else class="filters-row">
        <div class="source-tabs">
          <button
            v-for="tab in sourceTabs"
            :key="tab.value"
            type="button"
            class="src-tab"
            :class="{ on: store.browseSource === tab.value }"
            @click="pickSource(tab.value)"
          >
            {{ tab.label }}
          </button>
        </div>
        <span class="hint">
          {{ currentCat?.name || "推荐" }}
          · 左右按钮切换
          <template v-if="store.browseSource === 'channels'"> · 频道更新，不是短视频</template>
        </span>
      </div>

      <div v-if="store.errors.length && !foreignDown" class="errors">
        <button type="button" class="err-line" @click="errorsOpen = !errorsOpen">
          {{ store.errors.length }} 个源不可用
        </button>
        <NButton size="tiny" quaternary @click="store.search()">重试</NButton>
        <div v-if="errorsOpen" class="err-detail">
          <NTag v-for="err in store.errors" :key="err" type="warning" size="small">{{ err }}</NTag>
        </div>
      </div>

      <div ref="scroller" class="scroller">
        <div v-if="store.loading && !displayItems.length" class="grid">
          <article v-for="n in 10" :key="'sk-' + n" class="card skeleton">
            <div class="thumb sk-block" />
            <div class="meta">
              <div class="sk-line" />
              <div class="sk-line short" />
            </div>
          </article>
        </div>
        <div v-else-if="!displayItems.length" class="empty">
          <NEmpty
            :description="
              store.bootstrapError
                ? '应用未就绪，请先重试连接或检查后端服务。'
                : foreignDown
                  ? '国外源连不上。先启用系统代理再看推荐。'
                  : store.errors.length
                    ? `${store.errors.length} 个源不可用`
                    : `暂无${maxDurationText}的视频。换个源，或粘贴抖音 / 快手 / TikTok / 哔哩哔哩链接。`
            "
          />
          <NSpace style="margin-top: 12px">
            <NButton
              v-if="store.bootstrapError"
              type="primary"
              :loading="store.bootstrapping"
              @click="retryBootstrap"
            >
              重试连接
            </NButton>
            <NButton v-else-if="foreignDown" type="primary" @click="enableSuggestedProxy">启用代理并重试</NButton>
            <NButton v-else type="primary" :loading="store.loading" @click="store.search()">重新搜索</NButton>
            <NButton v-if="!foreignDown" @click="openSettings">打开设置</NButton>
          </NSpace>
        </div>
        <div v-else class="grid">
          <article
            v-for="item in displayItems"
            :key="store.keyOf(item)"
            class="card"
            @click="play(item)"
            @mouseenter="previewEnter(item)"
            @mouseleave="previewLeave"
          >
            <div class="thumb">
              <ThumbCover
                v-if="item.thumb"
                :src="mediaSrc(item.thumb)"
                :fallback="api.imageFallback(item.thumb)"
                :label="sourceLabel[item.source] || item.source"
              />
              <div v-else class="ph">{{ sourceLabel[item.source] || item.source }}</div>
              <video
                v-if="item.media_url && hoverKey === store.keyOf(item)"
                :src="playbackSrc(item.media_url)"
                muted
                loop
                autoplay
                playsinline
              />
              <span v-if="item.duration" class="dur">{{ formatDuration(item.duration) }}</span>
              <span class="src">{{ sourceLabel[item.source] || item.source }}</span>
              <button
                v-if="store.tab !== 'library'"
                type="button"
                class="fav"
                @click.stop="fav(item)"
              >
                收藏
              </button>
            </div>
            <div class="meta">
              <div class="name" :title="item.title">{{ item.title }}</div>
              <div class="author">{{ item.author || "未知作者" }}</div>
            </div>
          </article>
        </div>
        <div v-if="store.tab === 'browse'" ref="sentinel" class="sentinel" aria-hidden="true" />
      </div>
      <div v-if="store.tab === 'browse' && displayItems.length" class="load-more-row">
        <NButton
          v-if="store.hasMore"
          type="primary"
          :loading="store.loadingMore"
          :disabled="store.loading"
          @click="store.loadMore()"
        >
          {{ store.loadingMore ? "加载中…" : "加载更多" }}
        </NButton>
        <span v-else-if="!store.loading" class="end">{{ END_LIST_COPY }}</span>
      </div>
    </main>

    <NModal
      :show="settingsOpen"
      title="设置"
      preset="card"
      style="width: 560px"
      :bordered="false"
      @update:show="onSettingsShowUpdate"
    >
      <div class="form">
        <label>HTTP / SOCKS 代理（国外源）</label>
        <NInput v-model:value="draftProxy" placeholder="http://127.0.0.1:7890 或 socks5://127.0.0.1:7890" />
        <p v-if="store.config?.suggested_proxy && !store.config?.http_proxy" class="note">
          检测到系统代理 {{ store.config.suggested_proxy }}，已预填，保存后国外源会走它。
        </p>
        <div class="row">
          <span>仅国外源走代理</span>
          <NSwitch v-model:value="draftForeignOnly" />
        </div>
        <div class="row">
          <span>限制级（YouTube / Dailymotion / PeerTube 官方分级）</span>
          <NSwitch v-model:value="draftNsfw" />
        </div>
        <div class="row">
          <span>时长上限（推荐流只收不超过此时长的视频）</span>
          <NSelect
            v-model:value="draftMaxDuration"
            :options="MAX_DURATION_OPTIONS"
            style="width: 220px"
          />
        </div>
        <p class="note">
          推荐流只收不超过「{{ durationLabel(draftMaxDuration) }}」、能播放的视频（哔哩哔哩自有 10 分钟上限）。没填 YouTube Key 时，频道更新在顶栏「频道」里，不进推荐。Pexels / Pixabay 需要 Key 才会出现在顶栏。
        </p>
        <label>启用平台（可刷流）</label>
        <NSpace>
          <NCheckbox
            v-for="opt in sourceOptions"
            :key="opt.value"
            :checked="draftSources.includes(opt.value)"
            @update:checked="(v: boolean) => {
              draftSources = v
                ? [...new Set([...draftSources, opt.value])]
                : draftSources.filter((s) => s !== opt.value);
            }"
          >
            {{ opt.label }}
          </NCheckbox>
        </NSpace>
        <label>链接解析平台（不可刷流）</label>
        <NSpace>
          <NTag v-for="opt in linkOnlySources" :key="opt.value" size="small" type="info">
            {{ opt.label }}
          </NTag>
        </NSpace>
        <label>YouTube Data API Key（关键词搜索用，可空）</label>
        <NInput v-model:value="draftYoutubeKey" type="password" show-password-on="click" placeholder="可选" />
        <label>Instagram Access Token（链接解析用，可空）</label>
        <NInput v-model:value="draftInstagramKey" type="password" show-password-on="click" placeholder="可选" />
        <label>Pexels API Key（可空）</label>
        <NInput v-model:value="draftPexelsKey" type="password" show-password-on="click" placeholder="可选" />
        <label>Pixabay API Key（可空）</label>
        <NInput v-model:value="draftPixabayKey" type="password" show-password-on="click" placeholder="可选" />
        <div v-if="Object.keys(netResults).length" class="net">
          <NTag
            v-for="(r, name) in netResults"
            :key="name"
            :type="r.ok ? 'success' : 'error'"
            size="small"
          >
            {{ name }} {{ r.ok ? "通" : "不通" }}
          </NTag>
        </div>
      </div>
      <template #footer>
        <NSpace justify="end">
          <NButton :loading="proxyChecking" @click="pingNetwork">检测连通</NButton>
          <NButton @click="requestCloseSettings">取消</NButton>
          <NButton type="primary" @click="saveSettings">保存</NButton>
        </NSpace>
      </template>
    </NModal>

    <div
      v-if="store.playing"
      ref="feedEl"
      class="feed"
      @wheel.prevent="onFeedWheel"
      @touchstart.passive="onFeedTouchStart"
      @touchend.passive="onFeedTouchEnd"
    >
      <button class="feed-close" type="button" @click="closeFeed">关闭 Esc</button>
      <div class="feed-body">
        <div class="stage">
          <button class="edge left" type="button" :disabled="feedIndex <= 0" @click.stop="feedPrev">上一条</button>
          <button
            class="edge right"
            type="button"
            :disabled="feedIndex < 0 || feedIndex >= displayItems.length - 1"
            @click.stop="feedNext"
          >
            下一条
          </button>
          <video
            v-if="store.playing.media_url && !playbackFailed"
            :key="'m-' + store.keyOf(store.playing)"
            :src="playbackSrc(store.playing.media_url)"
            autoplay
            loop
            playsinline
            controls
            @error="playbackFailed = true"
          />
          <iframe
            v-else-if="playFrame(store.playing) && !embedStalled && !playbackFailed"
            :key="'e-' + store.keyOf(store.playing)"
            :src="playFrame(store.playing)"
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
            allowfullscreen
          />
          <div v-else class="no-embed">
            <p>{{ noEmbedHint }}</p>
            <NButton type="primary" @click="openOrigin(store.playing)">原站打开</NButton>
          </div>
        </div>
      </div>
      <div class="feed-bar">
        <div class="feed-meta">
          <div class="feed-src">{{ sourceLabel[store.playing.source] || store.playing.source }}</div>
          <div class="feed-title">{{ store.playing.title }}</div>
          <div class="feed-author">{{ store.playing.author || "未知作者" }}</div>
          <p v-if="store.playing.hint" class="feed-hint">{{ store.playing.hint }}</p>
        </div>
        <NSpace class="feed-actions">
          <NButton
            size="small"
            :type="playbackFailed || embedStalled ? 'primary' : 'default'"
            @click="openOrigin(store.playing)"
          >
            原站打开
          </NButton>
          <NButton v-if="store.tab !== 'library'" size="small" type="primary" @click="fav(store.playing)">收藏</NButton>
          <NButton v-else size="small" @click="unfav(store.playing)">取消收藏</NButton>
        </NSpace>
        <div class="feed-tip">左右按钮或方向键切换 · {{ feedIndex + 1 }} / {{ displayItems.length }}</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.app {
  display: flex;
  height: 100%;
  /* 兜底：不依赖父级高度链，直接钉在视口上，保证列表区域一定可滚动 */
  height: 100vh;
  height: 100dvh;
  min-height: 0;
  overflow: hidden;
  background: radial-gradient(1200px 500px at 10% -10%, #16324a 0%, transparent 50%), #0b0d12;
  color: #e5e7eb;
}
.side {
  width: 220px;
  flex-shrink: 0;
  min-height: 0;
  padding: 18px 14px;
  border-right: 1px solid #1f2937;
  display: flex;
  flex-direction: column;
  gap: 8px;
  overflow: hidden;
}
.brand {
  display: flex;
  gap: 10px;
  align-items: center;
  margin-bottom: 10px;
}
.logo {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: linear-gradient(135deg, #22d3ee, #6366f1);
  display: grid;
  place-items: center;
  font-weight: 800;
  color: #081018;
}
.title { font-weight: 700; }
.sub { font-size: 12px; color: #94a3b8; }
.nav, .cat {
  border: 0;
  background: transparent;
  color: #cbd5e1;
  text-align: left;
  padding: 8px 10px;
  border-radius: 10px;
  cursor: pointer;
}
.nav.on, .cat.on { background: #1e293b; color: #22d3ee; }
.cats { overflow: auto; flex: 1; min-height: 0; }
.group { margin-top: 10px; }
.gname { font-size: 12px; color: #64748b; padding: 4px 10px; }
.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}
.search-row {
  display: flex;
  gap: 10px;
  padding: 16px 18px 10px;
  flex-shrink: 0;
  border-bottom: 1px solid #1f2937;
}
.filters-row {
  padding: 10px 18px 8px;
  color: #94a3b8;
  font-size: 13px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.bootstrap-bar {
  margin: 0 18px 8px;
  padding: 10px 12px;
  background: #3f1d1d;
  color: #fecaca;
  border: 1px solid #7f1d1d;
  border-radius: 8px;
  font-size: 13px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.source-tabs {
  display: flex;
  gap: 4px;
  background: #111827;
  border-radius: 10px;
  padding: 3px;
}
.src-tab {
  border: 0;
  background: transparent;
  color: #94a3b8;
  border-radius: 8px;
  padding: 5px 10px;
  cursor: pointer;
  font-size: 12px;
}
.src-tab.on {
  background: #1e293b;
  color: #67e8f9;
}
.errors { display: flex; gap: 6px; flex-wrap: wrap; padding: 0 18px 8px; flex-shrink: 0; align-items: center; }
.err-line {
  border: 0;
  background: transparent;
  color: #fbbf24;
  cursor: pointer;
  font-size: 13px;
  padding: 0;
}
.err-detail { display: flex; gap: 6px; flex-wrap: wrap; width: 100%; }
.proxy-bar {
  margin: 0 18px 8px;
  padding: 8px 10px;
  background: #122033;
  color: #67e8f9;
  border-radius: 8px;
  font-size: 12px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 8px;
}
.scroller {
  flex: 1;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 8px 18px 18px;
  -webkit-overflow-scrolling: touch;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  gap: 14px;
}
.card {
  background: #121826;
  border: 1px solid #1f2937;
  border-radius: 14px;
  overflow: hidden;
  cursor: pointer;
}
.card:hover { border-color: #22d3ee66; }
.thumb {
  position: relative;
  aspect-ratio: 9 / 12;
  background: #0f172a;
}
.thumb video {
  position: absolute;
  inset: 0;
  z-index: 1;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.ph { height: 100%; display: grid; place-items: center; color: #64748b; }
.dur, .src {
  position: absolute;
  bottom: 8px;
  z-index: 2;
  padding: 2px 6px;
  border-radius: 6px;
  font-size: 11px;
  background: #0009;
}
.dur { right: 8px; }
.src { left: 8px; color: #67e8f9; }
.fav {
  position: absolute;
  top: 8px;
  right: 8px;
  z-index: 2;
  border: 0;
  border-radius: 8px;
  padding: 4px 8px;
  font-size: 12px;
  background: #000c;
  color: #e5e7eb;
  cursor: pointer;
  opacity: 1;
  backdrop-filter: blur(4px);
  box-shadow: 0 1px 4px #0008;
}
.fav:hover { background: #22d3ee; color: #082f49; }
.card.skeleton { pointer-events: none; }
.sk-block {
  background: linear-gradient(90deg, #121826 25%, #1e293b 50%, #121826 75%);
  background-size: 200% 100%;
  animation: sk 1.2s linear infinite;
}
.sk-line {
  height: 10px;
  border-radius: 6px;
  margin: 4px 0;
  background: linear-gradient(90deg, #121826 25%, #1e293b 50%, #121826 75%);
  background-size: 200% 100%;
  animation: sk 1.2s linear infinite;
}
.sk-line.short { width: 42%; }
@keyframes sk {
  from { background-position: 100% 0; }
  to { background-position: -100% 0; }
}
.meta { padding: 10px; }
.name {
  font-size: 13px;
  line-height: 1.4;
  height: 2.8em;
  overflow: hidden;
}
.author { font-size: 12px; color: #94a3b8; margin-top: 4px; }
.sentinel {
  height: 1px;
  pointer-events: none;
}
.load-more-row {
  flex-shrink: 0;
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 12px;
  padding: 10px 18px 14px;
  border-top: 1px solid #1f2937;
  background: #0b0d12;
}
.end { font-size: 12px; color: #64748b; }
.form { display: flex; flex-direction: column; gap: 10px; }
.form label { font-size: 13px; color: #94a3b8; }
.note { font-size: 12px; color: #64748b; line-height: 1.5; }
.row { display: flex; justify-content: space-between; align-items: center; }
.net { display: flex; gap: 6px; flex-wrap: wrap; }
.empty { height: 100%; display: grid; place-items: center; }

.feed {
  position: fixed;
  inset: 0;
  z-index: 80;
  background: #05070c;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.feed-close {
  position: absolute;
  top: 18px;
  right: 18px;
  z-index: 3;
  border: 0;
  background: #1f2937cc;
  color: #e5e7eb;
  border-radius: 999px;
  padding: 8px 14px;
  cursor: pointer;
  backdrop-filter: blur(6px);
}
.feed-body {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 56px 18px 12px;
}
.stage {
  position: relative;
  width: min(420px, 92vw);
  height: 100%;
  max-height: min(calc(100vh - 180px), 820px);
  aspect-ratio: 9 / 16;
  background: #000;
  border-radius: 18px;
  overflow: hidden;
}
.edge {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 72px;
  z-index: 2;
  border: 0;
  color: #f8fafc;
  cursor: pointer;
  font-size: 13px;
}
.edge.left { left: 0; background: linear-gradient(90deg, #000000b8, transparent); }
.edge.right { right: 0; background: linear-gradient(270deg, #000000b8, transparent); }
.edge:disabled { opacity: 0.35; cursor: default; }
.stage video, .stage iframe { width: 100%; height: 100%; border: 0; background: #000; object-fit: contain; }
.no-embed {
  height: 100%;
  display: grid;
  place-items: center;
  gap: 12px;
  color: #cbd5e1;
  padding: 24px;
  text-align: center;
}
.feed-bar {
  flex-shrink: 0;
  padding: 12px 18px 18px;
  background: linear-gradient(180deg, transparent 0%, #05070cf0 24%, #05070c 100%);
  border-top: 1px solid #1f2937;
}
.feed-meta {
  max-width: 720px;
  margin: 0 auto 10px;
}
.feed-src { color: #67e8f9; font-size: 12px; margin-bottom: 6px; }
.feed-title { font-weight: 700; line-height: 1.4; margin-bottom: 6px; }
.feed-author, .feed-hint { font-size: 12px; color: #94a3b8; margin: 4px 0 8px; }
.feed-actions { justify-content: center; margin-bottom: 8px; }
.feed-tip { font-size: 12px; color: #64748b; text-align: center; }
</style>
