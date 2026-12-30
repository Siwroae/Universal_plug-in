import { defineStore } from "pinia";
import { ref } from "vue";
import * as api from "@/api/client";
import type { AppConfig, Category, DownloadStatus, LibraryItem, WallpaperItem } from "@/types";

const emptyDl: DownloadStatus = {
  busy: false,
  queued: 0,
  total: 0,
  done: 0,
  failed: 0,
  current: "",
  finish_id: 0,
  errors: [],
};

export const useAppStore = defineStore("app", () => {
  const categories = ref<Category[]>([]);
  const config = ref<AppConfig | null>(null);
  const items = ref<WallpaperItem[]>([]);
  const selected = ref<Set<string>>(new Set());
  const page = ref(1);
  const lastPage = ref(1);
  const query = ref("");
  const categoryId = ref("beauty");
  const loading = ref(false);
  const loadingMore = ref(false);
  const dl = ref<DownloadStatus>({ ...emptyDl });
  const dlFinished = ref<DownloadStatus | null>(null);
  const errors = ref<string[]>([]);
  const tab = ref<"browse" | "library" | "favorites">("browse");
  const favoriteIds = ref<Set<string>>(new Set());
  const library = ref<LibraryItem[]>([]);
  const groups = ref<Record<string, number>>({});
  const preview = ref<WallpaperItem | null>(null);
  const browseSource = ref("all");
  const saveCategory = ref("");
  const rawCount = ref(0);
  const sizeDropped = ref(0);
  const sizeUnknown = ref(0);
  const sourceNames = ref<string[]>([]);
  let searchSeq = 0;
  let request: AbortController | undefined;
  let criteria = {category_id: "all", query: "", sources: [] as string[]};
  const ends = new Map<string, number>();
  let pollTimer = 0;
  let lastFinishId = -1;

  const keyOf = (item: WallpaperItem) => `${item.source}:${item.id}`;

  function applyDl(data: DownloadStatus) {
    dl.value = data;
    if (lastFinishId < 0) {
      lastFinishId = data.finish_id;
      return;
    }
    if (data.finish_id > lastFinishId && !data.busy) {
      lastFinishId = data.finish_id;
      dlFinished.value = data;
      if (tab.value === "library") void loadLibrary();
    }
  }

  function startDlPoll() {
    if (pollTimer) return;
    pollTimer = window.setInterval(() => {
      void pollDl();
    }, 600);
  }

  function stopDlPoll() {
    if (!pollTimer) return;
    window.clearInterval(pollTimer);
    pollTimer = 0;
  }

  async function pollDl() {
    try {
      const data = await api.fetchDownloadStatus();
      applyDl(data);
      if (!data.busy) stopDlPoll();
    } catch {
      /* 轮询失败时下一轮再试 */
    }
  }

  async function bootstrap() {
    categories.value = await api.fetchCategories();
    config.value = await api.fetchConfig();
    if (categories.value.length && !categories.value.some((c) => c.id === categoryId.value)) {
      categoryId.value = categories.value[0].id;
    }
    try {
      const data = await api.fetchDownloadStatus();
      applyDl(data);
      if (data.busy) startDlPoll();
    } catch {
      /* ignore */
    }
    void search();
    void loadFavoriteIds();
  }

  async function loadFavoriteIds() {
    try {
      const response = await fetch("/api/favorites");
      const data = await response.json() as { items: { id: string }[] };
      favoriteIds.value = new Set((data.items || []).map((item) => item.id));
    } catch {
      favoriteIds.value = new Set();
    }
  }

  async function fetchPage(seq: number, target: number) {
    const {category_id, query, sources} = criteria;
    const seen = new Set(items.value.flatMap(item => [keyOf(item), item.url]));
    await Promise.all(sources.map(async source => {
      if ((ends.get(source) ?? Infinity) < target) return;
      try {
        const data = await api.searchWallpapers({category_id, query, page: target, sources: [source]}, request?.signal);
        if (seq !== searchSeq) return;
        if (!data.errors?.length) ends.set(source, data.last_page);
        lastPage.value = Math.max(lastPage.value, data.last_page);
        errors.value = [...new Set([...errors.value, ...data.errors])];
        rawCount.value += data.raw_count ?? data.items.length;
        sizeDropped.value += data.size_dropped || 0;
        sizeUnknown.value += data.size_unknown || 0;
        const batch = [];
        for (const item of data.items) {
          if (seen.has(keyOf(item)) || seen.has(item.url)) continue;
          seen.add(keyOf(item));
          seen.add(item.url);
          batch.push(item);
        }
        if (batch.length) items.value.push(...batch);
        if (data.items.length && !sourceNames.value.includes(source)) sourceNames.value.push(source);
      } catch {
        if (seq === searchSeq) errors.value.push(`${config.value?.source_labels[source] || source}：请求失败`);
      }
    }));
    if (seq === searchSeq) page.value = target;
  }

  function shouldRetry(messages: string[]) {
    return messages.some((text) => /超时|繁忙|连接|请求失败|限流|解析失败/.test(text));
  }

  async function search(resetPage = true) {
    const seq = ++searchSeq;
    request?.abort();
    request = new AbortController();
    const enabled = config.value?.sources || [];
    if (!enabled.includes(browseSource.value)) browseSource.value = "all";
    criteria = {
      category_id: categoryId.value, query: query.value.trim(),
      sources: browseSource.value === "all" ? [...enabled] : [browseSource.value],
    };
    if (resetPage) page.value = 1;
    lastPage.value = page.value;
    ends.clear();
    errors.value = [];
    items.value = [];
    sourceNames.value = [];
    preview.value = null;
    selected.value.clear();
    saveCategory.value = "";
    rawCount.value = sizeDropped.value = sizeUnknown.value = 0;
    loadingMore.value = false;
    loading.value = true;
    try {
      await fetchPage(seq, page.value);
      // 第一次常因超时先得到空页，成功结果紧接着才进入缓存。这里自动再查一次，不用用户点「重新搜索」。
      if (seq === searchSeq && !items.value.length && shouldRetry(errors.value)) {
        errors.value = [];
        await new Promise((resolve) => window.setTimeout(resolve, 700));
        if (seq !== searchSeq) return;
        await fetchPage(seq, page.value);
      }
    } finally {
      if (seq === searchSeq) loading.value = false;
    }
  }

  async function loadMore() {
    if (tab.value !== "browse" || loading.value || loadingMore.value) return;
    if (page.value >= lastPage.value) return;
    loadingMore.value = true;
    const seq = searchSeq;
    try {
      const before = items.value.length;
      for (let i = 0; i < 3 && page.value < lastPage.value; i++) {
        await fetchPage(seq, page.value + 1);
        if (seq !== searchSeq || items.value.length > before) break;
      }
    } finally {
      if (seq === searchSeq) loadingMore.value = false;
    }
  }

  function toggle(item: WallpaperItem) {
    const key = keyOf(item);
    const next = new Set(selected.value);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    selected.value = next;
  }

  function selectAll() {
    selected.value = new Set(items.value.map(keyOf));
  }

  function clearSelection() {
    selected.value = new Set();
  }

  async function enqueueItems(picked: WallpaperItem[]) {
    if (!picked.length) return null;
    const chosen = saveCategory.value || picked[0].category;
    const cat = categories.value.find((c) => c.id === chosen);
    const data = await api.enqueueDownload({
      items: picked,
      category_id: chosen,
      category_name: cat?.name || "未分类",
    });
    applyDl(data);
    if (data.busy) startDlPoll();
    return data;
  }

  async function downloadSelected() {
    const picked = items.value.filter((i) => selected.value.has(keyOf(i)));
    const data = await enqueueItems(picked);
    selected.value = new Set();
    return data;
  }

  async function downloadOne(item: WallpaperItem) {
    return enqueueItems([item]);
  }

  async function retryDownloads() {
    applyDl(await api.retryFailed());
    if (dl.value.busy) startDlPoll();
  }

  async function loadLibrary() {
    const data = await api.fetchLibrary();
    library.value = data.items;
    groups.value = data.groups;
  }

  return {
    categories,
    config,
    items,
    selected,
    page,
    lastPage,
    query,
    categoryId,
    loading,
    loadingMore,
    dl,
    dlFinished,
    errors,
    tab,
    favoriteIds,
    loadFavoriteIds,
    library,
    groups,
    preview,
    browseSource,
    rawCount,
    sizeDropped,
    sizeUnknown,
    saveCategory,
    retryDownloads,
    sourceNames,
    keyOf,
    bootstrap,
    search,
    loadMore,
    toggle,
    selectAll,
    clearSelection,
    downloadSelected,
    downloadOne,
    loadLibrary,
    startDlPoll,
  };
});
