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
  useMessage,
} from "naive-ui";
import { useAppStore } from "@/stores/app";
import * as api from "@/api/client";
import LazyThumb from "@/components/LazyThumb.vue";
import LibraryTools from "@/components/LibraryTools.vue";
import FavoritesPanel from "@/components/FavoritesPanel.vue";
import type { LibraryItem, SourceHealth, WallpaperItem } from "@/types";

const store = useAppStore();
const message = useMessage();
const settingsOpen = ref(false);
const draftProxy = ref("");
const draftWallhavenKey = ref("");
const errorsOpen = ref(false);
const proxyChecking = ref(false);
const filtersCollapsed = ref(false);
const searchInput = ref<{ focus: () => void } | null>(null);
const settingsSnapshot = ref("");
const libraryLoading = ref(false);
const favoritesOnly = ref(false);
const settingWallpaper = ref(false);
const health = ref<SourceHealth[] | null>(null);
const stages: Record<string, string> = {search: "搜索", thumbnail: "缩略图", preview: "预览", download: "下载"};
const draftPurity = ref("sfw");
const adultVisible = computed(() => store.config?.purity === "nsfw" && !!store.config?.wallhaven_api_key?.trim());
const saveOptions = computed(() =>
  store.categories
    .filter((c) => adultVisible.value || !c.adult)
    .map((c) => ({ label: c.name, value: c.id })),
);
const sourceLabel = computed<Record<string, string>>(() => ({local: "本机", ...store.config?.source_labels}));
const sourceOptions = computed(() => Object.entries(store.config?.source_labels || {}).map(([value, label]) => ({value, label})));
const sourceTabs = computed(() => [{label: "全部", value: "all"}, ...sourceOptions.value.filter(s => store.config?.sources.includes(s.value))]);
const sizeOptions = [
  { label: "尺寸不限", value: "any" },
  { label: "≥ 1280×720", value: "720p" },
  { label: "≥ 1920×1080", value: "1080p" },
  { label: "≥ 2560×1440", value: "1440p" },
  { label: "≥ 3840×2160", value: "4k" },
  { label: "16:9 横屏", value: "16x9" },
  { label: "9:16 竖屏", value: "9x16" },
  { label: "21:9 带鱼屏", value: "21x9" },
];
const libraryFilter = ref("");
const catKeyword = ref("");
const collapsed = ref(new Set<string>());
const draftSources = ref<string[]>([]);
const draftSize = ref("any");
let filtersDirty = false;
let applyTimer = 0;

const pinnedCats = computed(() => store.categories.filter((c) => c.pinned));

const groupedCats = computed(() => {
  const kw = catKeyword.value.trim().toLowerCase();
  const map = new Map<string, typeof store.categories>();
  for (const c of store.categories) {
    if (c.pinned || !c.group) continue;
    if (c.adult && !adultVisible.value) continue;
    if (kw && !`${c.group}${c.name}`.toLowerCase().includes(kw)) continue;
    const list = map.get(c.group) || [];
    list.push(c);
    map.set(c.group, list);
  }
  return [...map.entries()];
});

const currentCat = computed(() => store.categories.find((c) => c.id === store.categoryId));

const searchPlaceholder = computed(() => {
  if (currentCat.value) return `在「${currentCat.value.name}」中追加关键词`;
  return "关键词";
});

const sourceSummary = computed(() => {
  const names = store.sourceNames.map((s) => sourceLabel.value[s] || s);
  if (!names.length) return "";
  return `来自 ${names.join(" / ")}`;
});

const selectedCount = computed(() => store.selected.size);

const libraryItems = computed(() => {
  return store.library.filter(i => (!favoritesOnly.value || i.favorite)
    && (!libraryFilter.value || i.category === libraryFilter.value));
});

const viewportWidth = ref(typeof window === "undefined" ? 1440 : window.innerWidth);
const colCount = computed(() => {
  if (viewportWidth.value <= 1080) return 2;
  if (viewportWidth.value <= 1400) return 3;
  return 4;
});
const masonryStyle = computed(() => ({ "--cols": String(colCount.value) }));

function thumbWeight(width?: number, height?: number) {
  const ratio = Math.min(2.2, Math.max(0.55, (width || 4) / (height || 3)));
  return 1 / ratio + 0.38;
}

function packColumns<T>(items: T[], count: number, weight: (item: T) => number): T[][] {
  const cols = Array.from({ length: Math.max(1, count) }, () => ({ h: 0, items: [] as T[] }));
  for (const item of items) {
    let target = cols[0];
    for (let i = 1; i < cols.length; i++) {
      if (cols[i].h < target.h) target = cols[i];
    }
    target.items.push(item);
    target.h += weight(item);
  }
  return cols.map((col) => col.items);
}

const skeletonColumns = computed(() => packColumns(
  Array.from({ length: 12 }, (_, index) => index + 1),
  colCount.value,
  () => 1,
));
const browseColumns = computed(() => packColumns(
  store.items,
  colCount.value,
  (item) => thumbWeight(item.width, item.height),
));
const libraryColumns = computed(() => packColumns(
  libraryItems.value,
  colCount.value,
  (item) => thumbWeight(item.width, item.height),
));

function onViewportResize() {
  viewportWidth.value = window.innerWidth;
}

const previewList = computed((): WallpaperItem[] => {
  if (store.tab === "library") {
    return libraryItems.value.map((item) => ({
      ...item,
      origin: item.origin || item.source,
      id: item.id,
      source: "local",
      title: item.title,
      thumb: api.localUrl(item.path),
      url: api.localUrl(item.path),
      page_url: item.page_url || "",
      width: item.width,
      height: item.height,
      tags: [],
      category: item.category,
      path: item.path,
    }));
  }
  return store.items;
});

const previewIndex = computed(() => {
  if (!store.preview) return -1;
  return previewList.value.findIndex((i) => store.keyOf(i) === store.keyOf(store.preview!));
});

const previewThumbSrc = computed(() => {
  const p = store.preview;
  if (!p) return "";
  if (p.source === "local") return p.url;
  return api.imageSrc(p.thumb || p.url);
});

const fullAttempt = ref(0);
const previewFullSrc = computed(() => {
  const p = store.preview;
  if (!p) return "";
  if (p.source === "local") return p.url;
  const base = api.imageSrc(p.url || p.thumb, true);
  return fullAttempt.value ? `${base}&retry=${fullAttempt.value}` : base;
});

const fullReady = ref(false);
const fullFailed = ref(false);
const fullImg = ref<HTMLImageElement | null>(null);
const scroller = ref<HTMLElement | null>(null);
const sentinel = ref<HTMLElement | null>(null);
let observer: IntersectionObserver | null = null;

const groupOptions = computed(() => [
  { label: `所有目录 (${store.library.length})`, value: "" },
  ...Object.entries(store.groups).map(([name, count]) => ({
    label: `${name} (${count})`,
    value: name,
  })),
]);

watch(
  () => store.dlFinished,
  (s) => {
    if (!s) return;
    if (s.failed) {
      const reason = s.errors?.[0] ? ` ${s.errors[0]}` : "";
      message.warning(`下载结束：成功 ${s.done} 张，失败 ${s.failed} 张。${reason}`.trim());
    }
    else message.success(`已保存 ${s.done} 张到 ${store.config?.download_dir || "分类目录"}`);
  },
);

function mediaSrc(item: WallpaperItem, full: boolean) {
  if (item.source === "local") return item.url;
  return api.imageSrc(full ? item.url || item.thumb : item.thumb || item.url);
}

function preloadNeighbors() {
  const list = previewList.value;
  let idx = previewIndex.value;
  if (idx < 0) return;
  for (const off of [-1, 1]) {
    const item = list[(idx + off + list.length) % list.length];
    if (!item) continue;
    const thumb = new Image();
    thumb.src = mediaSrc(item, false);
  }
}

function onFullLoad() {
  fullReady.value = true;
}

function onFullError() {
  // 原图偶发超时时自动再试两次，避免一直停在糊的缩略图上。
  const p = store.preview;
  if (p && p.source !== "local" && fullAttempt.value < 2) {
    window.setTimeout(() => {
      if (store.preview) fullAttempt.value += 1;
    }, 700 * (fullAttempt.value + 1));
    return;
  }
  fullFailed.value = true;
}

watch(
  () => (store.preview ? store.keyOf(store.preview) : ""),
  async () => {
    const p = store.preview;
    fullAttempt.value = 0;
    fullFailed.value = false;
    fullReady.value = !p || p.source === "local" || previewThumbSrc.value === previewFullSrc.value;
    if (p) preloadNeighbors();
    await nextTick();
    const el = fullImg.value;
    if (el && el.complete && el.naturalWidth > 0) fullReady.value = true;
  },
);

function openPreview(item: WallpaperItem) {
  store.preview = item;
}

function openLocalPreview(item: (typeof store.library)[number]) {
  store.preview = {
    ...item,
    origin: item.origin || item.source,
    id: item.id,
    source: "local",
    title: item.title,
    thumb: api.localUrl(item.path),
    url: api.localUrl(item.path),
    page_url: item.page_url || "",
    width: item.width,
    height: item.height,
    tags: [],
    category: item.category,
    path: item.path,
  };
}

function shiftPreview(delta: number) {
  const list = previewList.value;
  if (!list.length) return;
  let idx = previewIndex.value;
  if (idx < 0 && store.preview) {
    idx = list.findIndex((i) => i.id === store.preview!.id);
  }
  if (idx < 0) idx = 0;
  if (store.tab === "browse" && idx + delta >= list.length - 2) {
    void store.loadMore();
  }
  store.preview = list[(idx + delta + list.length) % list.length];
}

function closePreview() {
  store.preview = null;
}

function onPreviewKey(e: KeyboardEvent) {
  const tag = (e.target as HTMLElement | null)?.tagName;
  const typing = tag === "INPUT" || tag === "TEXTAREA";
  if (store.preview) {
    if (e.key === "ArrowLeft" || e.key === "a" || e.key === "A") {
      e.preventDefault();
      shiftPreview(-1);
    } else if (e.key === "ArrowRight" || e.key === "d" || e.key === "D" || e.key === " ") {
      e.preventDefault();
      shiftPreview(1);
    } else if (e.key === "Enter" || e.key === "s" || e.key === "S") {
      e.preventDefault();
      if (store.preview.source !== "local") void downloadOne(store.preview);
    } else if (e.key === "Escape") {
      closePreview();
    }
    return;
  }
  if (settingsOpen.value && e.key === "Escape") {
    e.preventDefault();
    void closeSettings();
    return;
  }
  if (typing || settingsOpen.value || store.tab !== "browse") return;
  if (e.key === "/" || (e.key === "k" && (e.ctrlKey || e.metaKey))) {
    e.preventDefault();
    searchInput.value?.focus();
  } else if (e.key === "PageDown") {
    e.preventDefault();
    void store.loadMore();
  }
}

onMounted(async () => {
  window.addEventListener("resize", onViewportResize);
  window.addEventListener("keydown", onPreviewKey, true);
  try {
    await store.bootstrap();
    collapsed.value = new Set();
    if (store.config?.sources?.length) draftSources.value = [...store.config.sources];
    draftPurity.value = store.config?.purity === "nsfw" ? "nsfw" : "sfw";
    if (store.config?.size) draftSize.value = store.config.size;
    draftProxy.value = store.config?.http_proxy || "";
    await nextTick();
    bindObserver();
    scroller.value?.addEventListener("scroll", onScrollerScroll, { passive: true });
  } catch (e) {
    message.error("初始化失败，请确认后端已启动");
  }
});

onUnmounted(() => {
  observer?.disconnect();
  scroller.value?.removeEventListener("scroll", onScrollerScroll);
  window.removeEventListener("resize", onViewportResize);
  window.removeEventListener("keydown", onPreviewKey, true);
});

watch(settingsOpen, (open) => {
  if (open) {
    health.value = null;
    draftProxy.value = store.config?.http_proxy || "";
    draftWallhavenKey.value = store.config?.wallhaven_api_key || "";
    draftSources.value = [...(store.config?.sources || draftSources.value)];
    draftPurity.value = store.config?.purity === "nsfw" ? "nsfw" : "sfw";
    draftSize.value = store.config?.size || "any";
    settingsSnapshot.value = JSON.stringify(settingsDraft());
  }
});

function settingsDraft() {
  return {
    proxy: draftProxy.value,
    wallhavenKey: draftWallhavenKey.value.trim(),
    sources: draftSources.value,
    purity: draftPurity.value,
    size: draftSize.value,
  };
}

function settingsDirty() {
  return settingsSnapshot.value !== JSON.stringify(settingsDraft());
}

function restoreSettingsDraft() {
  draftProxy.value = store.config?.http_proxy || "";
  draftWallhavenKey.value = store.config?.wallhaven_api_key || "";
  draftSources.value = [...(store.config?.sources || [])];
  draftPurity.value = store.config?.purity === "nsfw" ? "nsfw" : "sfw";
  draftSize.value = store.config?.size || "any";
}

async function closeSettings() {
  if (settingsDirty() && !window.confirm("设置尚未保存，确定关闭？")) return;
  if (settingsDirty()) restoreSettingsDraft();
  settingsOpen.value = false;
}

function isGroupOpen(group: string) {
  return !!catKeyword.value.trim() || !collapsed.value.has(group);
}

function toggleGroup(group: string) {
  const next = new Set(collapsed.value);
  if (next.has(group)) next.delete(group);
  else next.add(group);
  collapsed.value = next;
}

async function pickCategory(id: string) {
  const cat = store.categories.find((c) => c.id === id);
  if (cat?.adult && !adultVisible.value) return;
  store.categoryId = id;
  store.query = "";
  await store.search(true);
  scroller.value?.scrollTo({ top: 0 });
}

async function doSearch() {
  await store.search(true);
  scroller.value?.scrollTo({ top: 0 });
}

async function goPage(delta: number) {
  const next = store.page + delta;
  if (next < 1 || next > store.lastPage) return;
  store.page = next;
  await store.search(false);
  scroller.value?.scrollTo({ top: 0 });
}

function maybeFillViewport() {
  const el = scroller.value;
  if (!el || store.tab !== "browse") return;
  if (store.page < store.lastPage && !store.loading && !store.loadingMore && el.scrollHeight <= el.clientHeight + 80) {
    void store.loadMore();
  }
}

function onScrollerScroll() {
  const el = scroller.value;
  if (!el || store.tab !== "browse") return;
  if (el.scrollTop + el.clientHeight >= el.scrollHeight - 360) {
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
    { root: scroller.value, rootMargin: "360px 0px", threshold: 0 },
  );
  observer.observe(sentinel.value);
  maybeFillViewport();
}

watch(
  () => [store.tab, store.items.length, store.lastPage, store.loading, sentinel.value],
  async () => {
    await nextTick();
    bindObserver();
    maybeFillViewport();
  },
);

function queueErrorText(e: unknown) {
  const detail = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
  if (typeof detail === "string" && detail) return detail;
  return e instanceof Error && e.message ? e.message : "请稍后重试";
}

async function downloadOne(item: WallpaperItem) {
  try {
    await store.downloadOne(item);
    message.info("已加入后台下载，可继续浏览");
  } catch (e) {
    message.error(`无法加入下载队列：${queueErrorText(e)}`);
  }
}

async function downloadBatch() {
  if (!selectedCount.value) {
    message.warning("请先勾选图片");
    return;
  }
  try {
    await store.downloadSelected();
    message.info("已加入后台下载，可继续浏览");
  } catch (e) {
    message.error(`无法加入下载队列：${queueErrorText(e)}`);
  }
}

async function pickSource(value: string) {
  store.browseSource = value;
  await store.search(true);
  scroller.value?.scrollTo({ top: 0 });
}

async function applyTag(tag: string) {
  const text = tag.trim();
  if (!text) return;
  store.query = text;
  closePreview();
  await store.search(true);
  scroller.value?.scrollTo({ top: 0 });
}

function openOrigin(item: WallpaperItem) {
  if (/^https?:\/\//i.test(item.page_url)) window.open(item.page_url, "_blank", "noopener");
}

async function copyReport(item: WallpaperItem) {
  const text = ["Wallpaper Hub 1.1.0 图片反馈 / 下架申请", item.title, item.origin || item.source, item.id,
    item.page_url, item.attribution, item.license, "原因及权属证明："].filter(Boolean).join("\n");
  try {
    await navigator.clipboard.writeText(text);
    message.success("已复制作品信息，请补充原因并提交给购买或下载渠道客服。尚未发送。");
  } catch {
    window.prompt("请复制下列信息并联系下载渠道客服", text);
  }
}

async function setDesktop(item: WallpaperItem) {
  if (settingWallpaper.value) return;
  settingWallpaper.value = true;
  const progress = message.loading(item.source === "local" ? "正在设置壁纸…" : "正在下载并校验原图，完成后将更换桌面…", {duration: 0});
  try {
    const category = store.saveCategory || item.category;
    const data = await api.setDesktopWallpaper({
      item,
      category_id: category,
      category_name: store.categories.find(c => c.id === category)?.name || "桌面",
    });
    message.success(data.path ? `已设为桌面：${data.path}` : "已设为桌面壁纸");
    if (store.tab === "library") await store.loadLibrary();
  } catch (e) {
    const detail = queueErrorText(e);
    message.error(detail.includes("设为桌面") ? detail : `设为桌面失败：${detail}`);
  } finally {
    settingWallpaper.value = false;
    progress.destroy();
  }
}

async function relaxSize() {
  draftSize.value = "any";
  filtersDirty = true;
  await applyDraftFilters();
}

async function chooseDir() {
  const path = await api.dialogFolder();
  if (!path) return;
  try {
    store.config = await api.saveConfig({ download_dir: path });
    message.success("保存目录已更新");
  } catch (e) {
    message.error(queueErrorText(e));
  }
}

async function openDownloadDir() {
  try {
    await api.openLibraryDir();
  } catch (e) {
    message.error(queueErrorText(e) || "无法打开目录");
  }
}

async function enableSuggestedProxy() {
  const proxy = store.config?.suggested_proxy;
  if (!proxy) return;
  draftProxy.value = proxy;
  try {
    store.config = await api.saveConfig({ http_proxy: proxy });
    message.success(`已启用代理 ${proxy}`);
    await store.search(true);
  } catch (e) {
    message.error(queueErrorText(e));
  }
}

async function saveSettings() {
  const sources = draftSources.value;
  if (!sources.length) return message.warning("请选择至少一个在线图源");
  if (draftPurity.value === "nsfw" && !draftWallhavenKey.value.trim()) {
    message.error("打开 18+ 需要填写 Wallhaven API Key");
    return;
  }
  try {
    store.config = await api.saveConfig({
      download_dir: store.config?.download_dir,
      http_proxy: draftProxy.value.trim(),
      wallhaven_api_key: draftWallhavenKey.value.trim(),
      sources,
      purity: draftPurity.value,
      size: draftSize.value,
    });
  } catch (e) {
    const detail = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    message.error(typeof detail === "string" && detail ? detail : e instanceof Error ? e.message : "保存设置失败");
    return;
  }
  if (store.config?.purity !== "nsfw") {
    if (store.categories.find((c) => c.id === store.categoryId)?.adult) store.categoryId = "beauty";
    if (store.categories.find((c) => c.id === store.saveCategory)?.adult) store.saveCategory = "";
  }
  filtersDirty = false;
  settingsSnapshot.value = JSON.stringify(settingsDraft());
  settingsOpen.value = false;
  message.success("设置已保存");
  await store.search(true);
  scroller.value?.scrollTo({ top: 0 });
}

async function showHealth() {
  proxyChecking.value = true;
  try {
    health.value = await api.checkNetwork();
  } catch {
    message.error("检测失败");
  } finally {
    proxyChecking.value = false;
  }
}

function markFiltersDirty() {
  filtersDirty = true;
}

function scheduleApplyFilters() {
  window.clearTimeout(applyTimer);
  applyTimer = window.setTimeout(() => {
    void applyDraftFilters();
  }, 120);
}

async function applyDraftFilters() {
  if (!filtersDirty) return;
  filtersDirty = false;
  const cfg = store.config;
  const sources = draftSources.value;
  if (!sources.length) {
    draftSources.value = [...(cfg?.sources || [])];
    return message.warning("请保留至少一个在线图源");
  }
  const payload: Record<string, unknown> = {};
  if (JSON.stringify(sources) !== JSON.stringify(cfg?.sources || [])) payload.sources = sources;
  if (draftSize.value !== cfg?.size) payload.size = draftSize.value;
  if (!Object.keys(payload).length) return;
  try {
    store.config = await api.saveConfig(payload);
    await store.search(true);
    scroller.value?.scrollTo({ top: 0 });
  } catch (e) {
    filtersDirty = true;
    message.error(queueErrorText(e));
  }
}

function onSourcesValue(values: string | string[]) {
  draftSources.value = Array.isArray(values) ? values : [values];
  markFiltersDirty();
}

function onAdultSwitch(on: boolean) {
  draftPurity.value = on ? "nsfw" : "sfw";
}

function onSizeValue(value: string | string[]) {
  draftSize.value = Array.isArray(value) ? value[0] : value;
  markFiltersDirty();
  scheduleApplyFilters();
}

function onFilterShow(show: boolean) {
  if (show || !filtersDirty) return;
  scheduleApplyFilters();
}

async function openLibrary() {
  store.tab = "library";
  libraryLoading.value = true;
  try {
    await store.loadLibrary();
  } finally {
    libraryLoading.value = false;
  }
}

function goBrowse() {
  store.tab = "browse";
}

function favoriteKey(item: WallpaperItem) {
  return `${item.origin || item.source}:${item.id}`;
}

function isFavorite(item: WallpaperItem) {
  return store.favoriteIds.has(store.keyOf(item)) || store.favoriteIds.has(favoriteKey(item));
}

async function toggleBrowseFavorite(item: WallpaperItem) {
  try {
    if (isFavorite(item)) {
      const id = store.favoriteIds.has(store.keyOf(item)) ? store.keyOf(item) : favoriteKey(item);
      await fetch(`/api/favorites/${encodeURIComponent(id)}`, { method: "DELETE" });
    } else {
      const response = await fetch("/api/favorites", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item, group_id: "default" }),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : "收藏失败");
      }
    }
    await store.loadFavoriteIds();
  } catch (error) {
    message.error(error instanceof Error ? error.message : "更新收藏失败");
  }
}

async function toggleFavorite(item: LibraryItem) {
  try {
    await api.setFavorite(item.id, !item.favorite);
    item.favorite = !item.favorite;
    await store.loadFavoriteIds();
  } catch {
    message.error("更新收藏失败，请刷新图库");
  }
}

async function removeLocal(item: LibraryItem) {
  if (item.managed && !window.confirm(`确认移除并删除下载的文件“${item.title}”？`)) return;
  try {
    await api.deleteLibrary(item.id, !!item.managed);
    await store.loadLibrary();
  } catch (e) {
    message.error(queueErrorText(e));
  }
}
</script>

<template>
  <div class="app">
    <aside class="side">
      <div class="brand">
        <div class="logo">W</div>
        <div>
          <div class="title">Wallpaper Hub</div>
          <div class="sub">1.1.0 · 桌面试用版</div>
        </div>
      </div>
      <div class="nav">
        <button :class="{ on: store.tab === 'browse' }" @click="store.tab = 'browse'">浏览下载</button>
        <button :class="{ on: store.tab === 'library' }" @click="openLibrary">本机图库</button>
        <button :class="{ on: store.tab === 'favorites' }" @click="store.tab = 'favorites'">壁纸收藏</button>
      </div>
      <div v-if="store.tab === 'browse'" class="cats">
        <input v-model="catKeyword" class="cat-search" placeholder="搜索分类，如 美女、性感" />
        <button
          v-for="c in pinnedCats"
          :key="c.id"
          class="cat pin"
          :class="{ on: store.categoryId === c.id }"
          @click="pickCategory(c.id)"
        >
          {{ c.name }}
        </button>
        <div
          v-for="[group, list] in groupedCats"
          :key="group"
          class="group"
          :class="{ open: isGroupOpen(group), active: list.some((c) => c.id === store.categoryId) }"
        >
          <button class="gname" type="button" @click="toggleGroup(group)">
            <svg class="gchev" viewBox="0 0 12 12" aria-hidden="true">
              <path d="M4.2 2.2 8.4 6 4.2 9.8" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            <span class="gtitle">{{ group }}</span>
            <span class="gcount">{{ list.length }}</span>
          </button>
          <div class="glist">
            <div class="glist-inner">
              <button
                v-for="c in list"
                :key="c.id"
                class="cat"
                :class="{ on: store.categoryId === c.id, adult: c.adult }"
                @click="pickCategory(c.id)"
              >
                {{ c.name }}
              </button>
            </div>
          </div>
        </div>
      </div>
      <div v-else class="lib-hint">
        <div class="lib-count">本机已存 {{ store.library.length }} 张</div>
        <div>下载会按分类自动放入对应文件夹</div>
      </div>
      <div class="credits">使用 Openverse API，未经 Openverse 背书或认证。图片权利请以作品原站为准。</div>
    </aside>

    <main class="main">
      <header class="bar">
        <template v-if="store.tab === 'browse'">
          <div class="bar-row">
            <NInput
              ref="searchInput"
              v-model:value="store.query"
              :placeholder="searchPlaceholder"
              clearable
              class="search-input"
              @keyup.enter="doSearch"
            />
            <NButton type="primary" @click="doSearch">搜索</NButton>
            <NButton quaternary @click="filtersCollapsed = !filtersCollapsed">
              {{ filtersCollapsed ? "展开筛选" : "收起筛选" }}
            </NButton>
            <div class="grow" />
            <NButton quaternary @click="settingsOpen = true">设置</NButton>
          </div>
          <div v-show="!filtersCollapsed" class="bar-row filters-row">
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
            <NSelect
              v-if="store.config && store.browseSource === 'all'"
              :value="draftSources"
              multiple
              :max-tag-count="1"
              :options="sourceOptions"
              :virtual-scroll="true"
              placeholder="全部混排图源"
              class="filter-src"
              @update:value="onSourcesValue"
              @update:show="onFilterShow"
            />
            <NSelect
              v-if="store.config"
              :value="draftSize"
              :options="sizeOptions"
              class="filter-md"
              @update:value="onSizeValue"
              @update:show="onFilterShow"
            />
          </div>
          <div class="bar-row subbar">
            <span class="crumb">{{ currentCat?.name || "全部" }}</span>
            <span class="dot" />
            <span>已加载 {{ store.items.length }} 张</span>
            <span v-if="store.loading && store.items.length">仍在获取其他图源…</span>
            <span v-if="store.page < store.lastPage" class="muted">还可继续下滑</span>
            <span v-if="sourceSummary" class="muted">{{ sourceSummary }}</span>
            <span v-if="store.sizeDropped" class="size-warn">当前尺寸筛掉 {{ store.sizeDropped }} 张</span>
            <span v-if="store.sizeUnknown">其中 {{ store.sizeUnknown }} 张尺寸未知</span>
            <NButton
              v-if="draftSize !== 'any' && (!store.items.length || store.sizeDropped)"
              size="tiny"
              type="primary"
              @click="relaxSize"
            >
              改为不限尺寸
            </NButton>
            <span v-if="selectedCount" class="picked-count">已选 {{ selectedCount }}</span>
            <div class="grow" />
            <span>保存至</span>
            <NSelect size="small" style="width: 114px" :options="saveOptions"
              :value="store.saveCategory || store.categoryId" @update:value="v => store.saveCategory = v" />
            <NButton size="small" :disabled="!store.items.length" @click="store.selectAll()">全选已加载</NButton>
            <NButton v-if="selectedCount" size="small" @click="store.clearSelection()">取消选择</NButton>
            <NButton type="primary" size="small" :disabled="!selectedCount" @click="downloadBatch">
              下载选中
            </NButton>
            <span v-if="store.dl.busy" class="dl-progress">
              后台 {{ store.dl.done + store.dl.failed }}/{{ store.dl.total }}
            </span>
          </div>
        </template>
        <template v-else-if="store.tab === 'favorites'">
          <div class="bar-row">
            <strong>壁纸收藏</strong>
            <span class="muted">收藏可分组查看、下载，并按分组定时更换桌面。</span>
          </div>
        </template>
        <template v-else>
          <div class="bar-row">
            <NSelect v-model:value="libraryFilter" :options="groupOptions" class="filter-md" />
            <div class="grow" />
            <span class="path" :title="store.config?.download_dir">已下载 {{ store.library.length }} 张 · {{ store.config?.download_dir }}</span>
            <NButton @click="openDownloadDir">打开目录</NButton>
            <NButton @click="chooseDir">改保存目录</NButton>
          </div>
          <LibraryTools v-model:favorites-only="favoritesOnly" @refresh="store.loadLibrary()" />
        </template>
      </header>

      <div v-if="store.dl.failed && !store.dl.busy" class="warn">
        <NButton size="small" @click="store.retryDownloads()">重试失败的 {{ store.dl.failed }} 项</NButton>
        <span class="err-detail">{{ store.dl.errors.join(" · ") }}</span>
      </div>
      <div v-if="store.tab === 'browse' && store.config?.suggested_proxy && !store.config?.http_proxy" class="proxy-bar">
        检测到系统代理 {{ store.config.suggested_proxy }}，国外图源可走它。
        <NButton size="tiny" type="primary" @click="enableSuggestedProxy">一键启用</NButton>
      </div>

      <div v-if="store.tab === 'browse' && store.errors.length" class="warn">
        <button type="button" class="err-line" @click="errorsOpen = !errorsOpen">
          {{ store.errors.length }} 条请求提示
        </button>
        <NButton size="tiny" quaternary @click="store.search(true)">重试</NButton>
        <div v-if="errorsOpen" class="err-detail">{{ store.errors.join(" · ") }}</div>
      </div>

      <div ref="scroller" class="scroller">
        <div v-if="store.tab === 'browse' && store.loading" class="loading-bar" />
        <div v-if="store.tab === 'browse'" class="spin">
          <div v-if="store.loading && !store.items.length" class="masonry" :style="masonryStyle">
            <div v-for="(col, ci) in skeletonColumns" :key="ci" class="masonry-col">
              <article v-for="n in col" :key="n" class="card skeleton">
                <div class="card-thumb sk-block" />
                <div class="meta">
                  <div class="sk-line" />
                  <div class="sk-line short" />
                </div>
              </article>
            </div>
          </div>
          <div v-else-if="!store.items.length && !store.loading" class="empty">
            <NEmpty :description="store.sizeDropped ? '尺寸筛选后没有匹配图片，可改为不限尺寸' : (store.errors.length ? '部分请求失败，暂无匹配图片' : '无匹配结果，请更换关键词或分类')" />
            <NButton style="margin-top: 12px" @click="store.search(true)">重新搜索</NButton>
            <NButton v-if="store.page < store.lastPage" :loading="store.loadingMore" @click="store.loadMore()">继续查找</NButton>
          </div>
          <div v-else class="masonry" :style="masonryStyle">
            <div v-for="(col, ci) in browseColumns" :key="ci" class="masonry-col">
            <article
              v-for="item in col"
              :key="store.keyOf(item)"
              class="card"
              :class="{ picked: store.selected.has(store.keyOf(item)) }"
            >
              <label class="check" @click.stop>
                <NCheckbox
                  :checked="store.selected.has(store.keyOf(item))"
                  @update:checked="store.toggle(item)"
                />
              </label>
              <div class="card-thumb">
                <LazyThumb
                  :src="api.imageSrc(item.thumb || item.url)"
                  :alt="item.title"
                  :width="item.width"
                  :height="item.height"
                  @click="openPreview(item)"
                />
                <div class="card-actions">
                  <button type="button" @click.stop="openPreview(item)">预览</button>
                  <button type="button" @click.stop="downloadOne(item)">下载</button>
                  <button type="button" @click.stop="toggleBrowseFavorite(item)">{{ isFavorite(item) ? '已收藏' : '收藏' }}</button>
                  <button type="button" :disabled="settingWallpaper" @click.stop="setDesktop(item)">设桌面</button>
                </div>
              </div>
              <div class="meta">
                <div class="name" :title="item.title">{{ item.title }}</div>
                <div class="row">
                  <NTag size="tiny" :bordered="false">{{ sourceLabel[item.source] || item.source }}</NTag>
                  <span v-if="item.width">{{ item.width }}×{{ item.height }}</span>
                </div>
              </div>
            </article>
            </div>
          </div>
          <div v-if="store.tab === 'browse'" ref="sentinel" class="sentinel">
            <span v-if="store.loadingMore" class="muted">正在加载更多…</span>
            <span v-else-if="store.page >= store.lastPage && store.items.length && !store.loading" class="muted">已经到底了</span>
          </div>
          <footer v-if="store.items.length" class="pager">
            <span class="muted">已加载 {{ store.items.length }} 张</span>
            <NButton
              v-if="store.page < store.lastPage"
              type="primary"
              :loading="store.loadingMore"
              :disabled="store.loading"
              @click="store.loadMore()"
            >
              加载更多
            </NButton>
            <span v-else class="muted">已经到底了</span>
            <span class="muted pager-tip">下滑自动加载 · / 聚焦搜索</span>
          </footer>
        </div>

        <FavoritesPanel
          v-else-if="store.tab === 'favorites'"
          @preview="openPreview"
          @desktop="setDesktop"
        />

        <div v-else class="spin">
          <div v-if="libraryLoading" class="empty muted">正在加载图库…</div>
          <div v-else-if="!libraryItems.length" class="empty">
            <NEmpty :description="favoritesOnly ? '当前没有收藏，取消筛选后可添加' : '还没有图片，可以导入本地文件夹或下载壁纸'" />
            <NButton type="primary" style="margin-top: 12px" @click="goBrowse">去浏览下载</NButton>
          </div>
          <div v-else class="masonry" :style="masonryStyle">
            <div v-for="(col, ci) in libraryColumns" :key="ci" class="masonry-col">
            <article v-for="item in col" :key="item.id" class="card">
              <div class="card-thumb">
                <LazyThumb
                  :src="api.localUrl(item.path)"
                  :alt="item.title"
                  :width="item.width"
                  :height="item.height"
                  @click="openLocalPreview(item)"
                />
              </div>
              <div class="meta">
                <div class="name">{{ item.title }}</div>
                <div class="row">
                  <NTag size="tiny" type="success" :bordered="false">{{ item.category }}</NTag>
                  <div class="grow" />
                  <NButton size="tiny" @click="setDesktop({
                    id: item.id,
                    source: 'local',
                    title: item.title,
                    thumb: api.localUrl(item.path),
                    url: api.localUrl(item.path),
                    page_url: item.page_url || '',
                    width: item.width,
                    height: item.height,
                    tags: [],
                    category: item.category,
                    path: item.path,
                  })">设为壁纸</NButton>
                  <NButton size="tiny" @click="toggleFavorite(item)">{{ item.favorite ? '取消收藏' : '收藏' }}</NButton>
                  <NButton size="tiny" @click="removeLocal(item)">{{ item.managed ? '删除文件' : '移出图库' }}</NButton>
                </div>
              </div>
            </article>
            </div>
          </div>
        </div>
      </div>
    </main>

    <NModal
      :show="settingsOpen"
      preset="card"
      title="设置"
      style="width: 600px; max-height: 88vh; overflow-y: auto"
      @update:show="(v: boolean) => (v ? (settingsOpen = true) : closeSettings())"
    >
      <NSpace vertical>
        <div class="switch-row">
          <div>
            <div class="switch-title">显示 18+ 成人内容</div>
            <div class="muted">开关在点击「保存并关闭」后才生效，侧边栏会在那时显示或隐藏成人分类。打开 18+ 时必须填写 Wallhaven API Key，否则无法保存。未成年人相关内容始终不会出现。</div>
          </div>
          <NSwitch :value="draftPurity === 'nsfw'" size="large" @update:value="onAdultSwitch" />
        </div>
        <div>Wallhaven API Key</div>
        <div class="muted">打开 18+ 后，Wallhaven 的 NSFW 图片要用这个 Key 才能搜索和显示。Key 只保存在本机，并需要在 Wallhaven 账号里开启 NSFW。</div>
        <NInput
          v-model:value="draftWallhavenKey"
          type="password"
          show-password-on="click"
          placeholder="粘贴 Wallhaven API Key"
        />
        <div>保存目录：{{ store.config?.download_dir }}</div>
        <NSpace>
          <NButton @click="chooseDir">选择文件夹</NButton>
          <NButton @click="openDownloadDir">打开目录</NButton>
        </NSpace>
        <div>启用的图源</div>
        <div class="muted">默认使用 Wallhaven 人物、360 美女和美女人像。博物馆图源仍可手动打开，但内容以风景和馆藏为主。</div>
        <NSelect
          :value="draftSources"
          multiple
          :options="sourceOptions"
          :max-tag-count="3"
          placeholder="勾选要启用的图源"
          @update:value="onSourcesValue"
        />
        <div>尺寸筛选</div>
        <NSelect :value="draftSize" :options="sizeOptions" @update:value="onSizeValue" />
        <div>本地代理（Clash / v2rayN 的 HTTP 或 SOCKS5）</div>
        <NInput
          v-model:value="draftProxy"
          placeholder="例如 http://127.0.0.1:7890 或 socks5://127.0.0.1:7891"
        />
        <div v-if="store.config?.suggested_proxy && !store.config?.http_proxy" class="size-hint">
          检测到系统代理 {{ store.config.suggested_proxy }}
          <NButton size="tiny" type="primary" @click="enableSuggestedProxy">一键启用</NButton>
        </div>
        <NSpace>
          <NButton type="primary" @click="saveSettings">保存并关闭</NButton>
          <NButton :loading="proxyChecking" @click="showHealth">查看实际请求统计</NButton>
          <NButton quaternary @click="closeSettings">取消</NButton>
        </NSpace>
        <div v-if="health" class="muted">
          本次运行 · 成功次数 / 请求次数 · 平均耗时（不含缓存）
          <p v-if="!health.length">暂时没有请求记录</p>
          <div v-for="h in health" :key="h.source + h.stage">
            {{ sourceLabel[h.source] }} · {{ stages[h.stage] }} {{ h.success }}/{{ h.count }} · {{ h.avg_ms }} ms {{ h.error }}
          </div>
        </div>
        <div class="muted">Wallpaper Hub 1.1.0 试用版 · 仅展示通过安全规则筛选的候选作品。许可标记来自图源，不保证所有第三方权利。</div>
        <div class="muted">图库、收藏、代理配置与缓存保存在本机。在线搜索词和图片请求会发往所选图源与图片托管站，代理失败可能直连。无自动上报。试用版未开放购买。</div>
      </NSpace>
    </NModal>

    <Teleport to="body">
      <div v-if="store.preview" class="lightbox" tabindex="-1" @click.self="closePreview">
        <div class="lightbox-head">
          <div class="preview-title" :title="store.preview.title">{{ store.preview.title }}</div>
          <span class="muted">
            {{ previewIndex + 1 }} / {{ previewList.length }}
            · {{ sourceLabel[store.preview.source] || store.preview.source }}
            <template v-if="store.preview.width"> · {{ store.preview.width }}×{{ store.preview.height }}</template>
          </span>
          <span class="muted">← → 切换 · S 下载 · Esc 关闭</span>
        </div>
        <div class="lightbox-stage">
          <button class="nav-btn prev" type="button" @click.stop="shiftPreview(-1)">‹</button>
          <div class="preview-frame">
            <img class="preview-thumb" :class="{ 'is-hidden': fullReady }" :src="previewThumbSrc" :alt="store.preview.title" />
            <img
              ref="fullImg"
              class="preview-full"
              :class="{ 'is-ready': fullReady }"
              :src="previewFullSrc"
              :alt="store.preview.title"
              @load="onFullLoad"
              @error="onFullError"
            />
            <div v-if="fullFailed" class="preview-loading">原图加载失败，请检查文件或打开原站</div>
            <div v-else-if="!fullReady" class="preview-loading">原图加载中…</div>
          </div>
          <button class="nav-btn next" type="button" @click.stop="shiftPreview(1)">›</button>
        </div>
        <div class="lightbox-tags">
          <span>{{ sourceLabel[store.preview.origin || ''] || store.preview.origin }} · {{ store.preview.attribution || store.preview.author || "署名未知" }}</span>
          <a v-if="store.preview.license === 'CC0'" href="https://creativecommons.org/publicdomain/zero/1.0/" target="_blank" rel="noopener">CC0 1.0</a>
          <span v-else>许可未核实</span>
          <button
            v-for="tag in store.preview.tags"
            :key="tag"
            type="button"
            class="tag-chip"
            @click="applyTag(tag)"
          >
            {{ tag }}
          </button>
        </div>
        <div class="lightbox-foot">
          <NButton v-if="store.preview.source !== 'local'" type="primary" @click="downloadOne(store.preview)">
            下载原图
          </NButton>
          <NButton type="primary" :loading="settingWallpaper" @click="setDesktop(store.preview)">设为桌面</NButton>
          <NButton v-if="store.preview.page_url" @click="openOrigin(store.preview)">打开原站</NButton>
          <NButton v-if="store.preview.page_url" @click="copyReport(store.preview)">反馈 / 下架申请</NButton>
          <NButton @click="closePreview">关闭</NButton>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.credits { margin-top: auto; padding: 12px 6px; color: #d5c6f5; font-size: 12px; line-height: 1.6; }
.lightbox-tags a { color: #ddd6fe; }
.app {
  display: grid;
  grid-template-columns: 252px minmax(0, 1fr);
  grid-template-rows: minmax(0, 1fr);
  height: 100%;
  height: 100vh;
  height: 100dvh;
  max-height: 100vh;
  overflow: hidden;
  background: #f3eef9;
  color: #1f1630;
}
.side {
  background: linear-gradient(180deg, #2a0d5c 0%, #1e0b42 100%);
  color: #f5f3ff;
  padding: 16px 12px 12px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  border-right: 1px solid rgba(255, 255, 255, 0.06);
}
.brand,
.nav {
  flex-shrink: 0;
}
.brand {
  display: flex;
  gap: 10px;
  align-items: center;
}
.logo {
  width: 38px;
  height: 38px;
  border-radius: 12px;
  background: linear-gradient(145deg, #a78bfa, #7c3aed);
  display: grid;
  place-items: center;
  font-weight: 800;
  box-shadow: 0 8px 18px rgba(124, 58, 237, 0.35);
}
.title {
  font-weight: 700;
}
.sub {
  font-size: 12px;
  opacity: 0.7;
}
.nav {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
}
.nav button {
  border: 0;
  background: rgba(255, 255, 255, 0.06);
  color: inherit;
  text-align: center;
  padding: 8px 6px;
  border-radius: 9px;
  cursor: pointer;
  font-size: 12px;
  transition: background 0.15s ease, transform 0.12s ease;
}
.nav button:hover {
  background: rgba(255, 255, 255, 0.1);
}
.nav button.on {
  background: #7c3aed;
  box-shadow: 0 6px 14px rgba(124, 58, 237, 0.35);
}
.cat {
  width: 100%;
  border: 0;
  background: transparent;
  color: rgba(245, 243, 255, 0.78);
  text-align: left;
  padding: 7px 10px 7px 12px;
  border-radius: 7px;
  cursor: pointer;
  font-size: 13px;
  line-height: 1.3;
  position: relative;
}
.cat:hover {
  background: rgba(255, 255, 255, 0.08);
  color: #fff;
}
.cat.on {
  background: rgba(167, 139, 250, 0.22);
  color: #fff;
  font-weight: 600;
}
.cat.pin {
  font-weight: 650;
  margin-bottom: 8px;
  padding: 9px 12px;
  background: rgba(255, 255, 255, 0.08);
}
.cat.pin.on {
  background: #7c3aed;
}
.cat.adult::after {
  content: "";
  position: absolute;
  right: 10px;
  top: 50%;
  width: 5px;
  height: 5px;
  margin-top: -2.5px;
  border-radius: 50%;
  background: #f9a8d4;
}
.group {
  margin: 0 -2px 2px;
}
.gname {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  border: 0;
  background: transparent;
  color: rgba(237, 233, 254, 0.92);
  font-size: 12px;
  font-weight: 650;
  letter-spacing: 0.04em;
  padding: 8px 8px 8px 6px;
  cursor: pointer;
  border-radius: 8px;
}
.gname:hover {
  background: rgba(255, 255, 255, 0.06);
}
.group.active .gname {
  color: #fff;
}
.gchev {
  width: 12px;
  height: 12px;
  color: #c4b5fd;
  flex-shrink: 0;
  transition: transform 0.18s ease;
}
.group.open .gchev {
  transform: rotate(90deg);
}
.gtitle {
  flex: 1;
  text-align: left;
}
.gcount {
  font-size: 11px;
  font-weight: 500;
  color: rgba(196, 181, 253, 0.7);
  font-variant-numeric: tabular-nums;
}
.glist {
  display: grid;
  grid-template-rows: 0fr;
  transition: grid-template-rows 0.18s ease;
}
.group.open .glist {
  grid-template-rows: 1fr;
}
.glist-inner {
  overflow: hidden;
  min-height: 0;
  margin: 0 4px 4px 10px;
  padding: 2px 0 4px 10px;
  border-left: 1px solid rgba(196, 181, 253, 0.22);
  display: grid;
  gap: 1px;
}
.cat-search {
  position: sticky;
  top: 0;
  z-index: 1;
  width: 100%;
  margin-bottom: 10px;
  border: 0;
  border-radius: 8px;
  padding: 8px 10px;
  background: #3b176e;
  color: #fff;
  outline: none;
}
.cat-search::placeholder {
  color: rgba(255, 255, 255, 0.45);
}
.cats {
  flex: 1 1 0;
  height: 0;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding-right: 2px;
}
.cats::-webkit-scrollbar {
  width: 6px;
}
.cats::-webkit-scrollbar-thumb {
  background: rgba(196, 181, 253, 0.28);
  border-radius: 999px;
}
.hint,
.muted {
  font-size: 12px;
  opacity: 0.7;
}
.lib-hint {
  font-size: 12px;
  line-height: 1.55;
  color: rgba(245, 243, 255, 0.72);
  padding: 10px 8px;
}
.lib-count {
  font-size: 14px;
  font-weight: 650;
  color: #fff;
  margin-bottom: 4px;
}
.main {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: 100%;
  overflow: hidden;
}
.bar {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 16px 10px;
  background: rgba(255, 255, 255, 0.86);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid #eadff7;
  flex-shrink: 0;
}
.bar-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.subbar {
  color: #6b7280;
  font-size: 12px;
}
.crumb {
  font-weight: 650;
  color: #5b21b6;
}
.dot {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: #c4b5fd;
}
.picked-count {
  color: #6d28d9;
  font-weight: 650;
}
.search-input {
  width: min(320px, 100%);
}
.filter-src {
  width: 200px;
}
.source-tabs {
  display: flex;
  gap: 4px;
  background: #efe7fb;
  border-radius: 10px;
  padding: 3px;
}
.src-tab {
  border: 0;
  background: transparent;
  color: #5b21b6;
  border-radius: 8px;
  padding: 6px 10px;
  cursor: pointer;
  font-size: 12px;
  font-weight: 650;
}
.src-tab.on {
  background: #fff;
  color: #4c1d95;
  box-shadow: 0 2px 8px rgba(88, 28, 135, 0.12);
}
.size-warn,
.size-hint {
  color: #9a3412;
  font-size: 12px;
}
.size-hint {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  background: #fff7ed;
  border-radius: 8px;
}
.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 14px;
  border: 1px solid rgba(124, 58, 237, 0.28);
  border-radius: 10px;
  background: #faf5ff;
}
.switch-title {
  font-weight: 650;
}
.switch-row .muted {
  margin-top: 4px;
  line-height: 1.45;
}
.filter-md {
  width: 168px;
}
.path {
  max-width: 46vw;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  color: #6b7280;
}
.grow {
  flex: 1;
  min-width: 8px;
}
.dl-progress {
  font-size: 12px;
  color: #6d28d9;
  white-space: nowrap;
}
.warn {
  margin: 8px 16px 0;
  padding: 8px 10px;
  background: #fff7ed;
  color: #9a3412;
  border-radius: 8px;
  font-size: 12px;
  flex-shrink: 0;
  line-height: 1.5;
  word-break: break-word;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.err-line {
  border: 0;
  background: transparent;
  color: #9a3412;
  cursor: pointer;
  font-size: 13px;
  padding: 0;
}
.err-detail { width: 100%; }
.proxy-bar {
  margin: 8px 16px 0;
  padding: 8px 10px;
  background: #eef2ff;
  color: #3730a3;
  border-radius: 8px;
  font-size: 12px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 8px;
}
.scroller {
  flex: 1 1 0;
  height: 0;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
}
.loading-bar {
  position: sticky;
  top: 0;
  z-index: 2;
  height: 3px;
  background: linear-gradient(90deg, #7c3aed, #c084fc, #7c3aed);
  background-size: 200% 100%;
  animation: loading-move 1s linear infinite;
}
@keyframes loading-move {
  from { background-position: 100% 0; }
  to { background-position: -100% 0; }
}
.spin {
  padding: 16px 18px 24px;
}
.masonry {
  display: grid;
  grid-template-columns: repeat(var(--cols), minmax(0, 1fr));
  gap: 14px;
  align-items: start;
}
.masonry-col {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}
.card {
  margin: 0;
  background: #fff;
  border-radius: 14px;
  overflow: hidden;
  position: relative;
  box-shadow: 0 8px 22px rgba(88, 28, 135, 0.06);
  border: 1px solid rgba(124, 58, 237, 0.06);
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.card:hover {
  transform: translateY(-2px);
  box-shadow: 0 14px 28px rgba(88, 28, 135, 0.12);
}
.card.picked {
  border-color: #7c3aed;
  box-shadow: 0 0 0 2px rgba(124, 58, 237, 0.28);
}
.card-thumb {
  background: #140a28;
  position: relative;
}
.filters-row {
  flex-wrap: wrap;
}
.card-actions {
  position: absolute;
  inset: auto 8px 8px;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 6px;
  opacity: 0.95;
}
.card-hover {
  position: absolute;
  inset: auto 8px 8px;
  display: none;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 8px;
  background: rgba(8, 4, 18, 0.72);
  color: #fff;
  font-size: 12px;
}
.card:hover .card-hover {
  display: flex;
}
.card-actions button {
  border: 0;
  background: #7c3aed;
  color: #fff;
  border-radius: 6px;
  padding: 4px 10px;
  cursor: pointer;
  font-size: 12px;
}
.check {
  position: absolute;
  top: 8px;
  left: 8px;
  z-index: 2;
  background: rgba(255, 255, 255, 0.92);
  border-radius: 8px;
  padding: 2px 4px;
  box-shadow: 0 4px 10px rgba(0, 0, 0, 0.12);
}
.meta {
  padding: 8px 10px 10px;
}
.name {
  font-size: 13px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-bottom: 6px;
}
.row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  font-size: 12px;
  color: #6b7280;
}
.pager {
  display: flex;
  justify-content: center;
  gap: 12px;
  align-items: center;
  padding: 20px 0 8px;
}
.page-num {
  min-width: 72px;
  text-align: center;
  font-variant-numeric: tabular-nums;
  font-weight: 650;
}
.pager-tip {
  margin-left: 8px;
}
.sentinel {
  display: flex;
  justify-content: center;
  padding: 12px 0 4px;
}
.card.skeleton {
  pointer-events: none;
  box-shadow: none;
}
.sk-block {
  height: 180px;
  background: linear-gradient(90deg, #efe7fb 25%, #f6f0ff 50%, #efe7fb 75%);
  background-size: 200% 100%;
  animation: loading-move 1.2s linear infinite;
}
.sk-line {
  height: 12px;
  border-radius: 6px;
  margin: 4px 0;
  background: linear-gradient(90deg, #efe7fb 25%, #f6f0ff 50%, #efe7fb 75%);
  background-size: 200% 100%;
  animation: loading-move 1.2s linear infinite;
}
.sk-line.short {
  width: 46%;
}
.empty {
  padding: 80px 0;
}
.lightbox {
  position: fixed;
  inset: 0;
  z-index: 4000;
  background: rgba(8, 4, 16, 0.94);
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto auto;
  color: #f5f3ff;
}
.lightbox-tags {
  display: flex;
  max-height: 16vh;
  overflow-y: auto;
  flex-wrap: wrap;
  gap: 6px;
  padding: 0 20px 8px;
}
.tag-chip {
  border: 0;
  background: rgba(167, 139, 250, 0.22);
  color: #ede9fe;
  border-radius: 999px;
  padding: 4px 10px;
  cursor: pointer;
  font-size: 12px;
}
.tag-chip:hover {
  background: #7c3aed;
}
.lightbox-head,
.lightbox-foot {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 20px;
  flex-shrink: 0;
}
.lightbox-head .preview-title {
  flex: 1;
  min-width: 0;
  font-weight: 650;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.lightbox-foot {
  flex-wrap: wrap;
  padding-bottom: 16px;
}
.lightbox-stage {
  min-height: 0;
  position: relative;
  overflow: hidden;
}
.preview-frame {
  position: absolute;
  inset: 8px 72px;
  background: #05030a;
}
.preview-frame img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
  object-position: center;
  display: block;
}
.preview-thumb.is-hidden {
  opacity: 0;
}
.preview-full {
  opacity: 0;
  transition: opacity 0.16s ease;
}
.preview-full.is-ready {
  opacity: 1;
}
.preview-loading {
  position: absolute;
  right: 12px;
  bottom: 12px;
  z-index: 3;
  font-size: 12px;
  color: rgba(245, 243, 255, 0.7);
  pointer-events: none;
}
.nav-btn {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  z-index: 6;
  width: 48px;
  height: 72px;
  border: 0;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
  font-size: 36px;
  line-height: 1;
  cursor: pointer;
}
.nav-btn:hover {
  background: rgba(124, 58, 237, 0.85);
}
.nav-btn.prev {
  left: 12px;
}
.nav-btn.next {
  right: 12px;
}
</style>

