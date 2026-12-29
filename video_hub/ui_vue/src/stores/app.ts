import { defineStore } from "pinia";
import { ref } from "vue";
import * as api from "@/api/client";
import type { AppConfig, Category, LibraryItem, VideoItem } from "@/types";

export const useAppStore = defineStore("app", () => {
  const categories = ref<Category[]>([]);
  const config = ref<AppConfig | null>(null);
  const items = ref<VideoItem[]>([]);
  const page = ref(1);
  const lastPage = ref(1);
  const hasMore = ref(false);
  const query = ref("");
  const categoryId = ref("all");
  const loading = ref(false);
  const loadingMore = ref(false);
  const errors = ref<string[]>([]);
  const tab = ref<"browse" | "library">("browse");
  const library = ref<LibraryItem[]>([]);
  const groups = ref<Record<string, number>>({});
  const playing = ref<VideoItem | null>(null);
  const browseSource = ref("all");
  const youtubeMode = ref<"search" | "channel">("channel");
  const bootstrapError = ref<string | null>(null);
  const bootstrapping = ref(false);
  let searchSeq = 0;

  const keyOf = (item: { source: string; id: string }) => `${item.source}:${item.id}`;

  async function bootstrap() {
    bootstrapping.value = true;
    bootstrapError.value = null;
    try {
      config.value = await api.fetchConfig();
      if (config.value.youtube_mode) youtubeMode.value = config.value.youtube_mode;
      categories.value = await api.fetchCategories();
      await search();
    } catch (err) {
      bootstrapError.value = err instanceof Error ? err.message : "启动失败，请检查后端服务";
      throw err;
    } finally {
      bootstrapping.value = false;
    }
  }

  async function reloadCategories() {
    categories.value = await api.fetchCategories();
    if (!categories.value.some((c) => c.id === categoryId.value)) {
      categoryId.value = "all";
    }
  }

  async function search(resetPage = true) {
    if (resetPage) page.value = 1;
    const seq = ++searchSeq;
    const timer = window.setTimeout(() => {
      if (seq === searchSeq) loading.value = true;
    }, 180);
    errors.value = [];
    try {
      const data = await api.searchVideos({
        category_id: categoryId.value,
        query: query.value,
        page: page.value,
        sources: browseSource.value === "all" ? undefined : [browseSource.value],
      });
      if (seq !== searchSeq) return;
      items.value = data.items;
      lastPage.value = data.last_page;
      hasMore.value = Boolean(data.has_more ?? data.last_page > data.page);
      errors.value = data.errors || [];
      if (data.youtube_mode) youtubeMode.value = data.youtube_mode;
    } catch (err) {
      if (seq !== searchSeq) return;
      errors.value = [err instanceof Error ? err.message : "搜索失败，请重试"];
    } finally {
      window.clearTimeout(timer);
      if (seq === searchSeq) loading.value = false;
    }
  }

  async function loadMore() {
    if (tab.value !== "browse" || loading.value || loadingMore.value || !hasMore.value) return;
    loadingMore.value = true;
    const seq = searchSeq;
    try {
      let emptySkips = 0;
      while (emptySkips < 3) {
        const next = page.value + 1;
        const data = await api.searchVideos({
          category_id: categoryId.value,
          query: query.value,
          page: next,
          sources: browseSource.value === "all" ? undefined : [browseSource.value],
        });
        if (seq !== searchSeq) return;
        const seen = new Set(items.value.map(keyOf));
        const extra = data.items.filter((item) => !seen.has(keyOf(item)));
        page.value = next;
        lastPage.value = data.last_page;
        hasMore.value = Boolean(data.has_more ?? data.last_page > data.page);
        if (extra.length) {
          items.value = [...items.value, ...extra];
          break;
        }
        if (!data.has_more && !(data.last_page > data.page)) {
          hasMore.value = false;
          break;
        }
        emptySkips += 1;
      }
      if (emptySkips >= 3) {
        hasMore.value = false;
      }
    } catch (err) {
      errors.value = [...errors.value, err instanceof Error ? err.message : "加载更多失败，请重试"];
    } finally {
      loadingMore.value = false;
    }
  }

  async function loadLibrary() {
    const data = await api.fetchLibrary();
    library.value = data.items;
    groups.value = data.groups;
  }

  async function favorite(item: VideoItem) {
    const cat = categories.value.find((c) => c.id === categoryId.value);
    await api.addFavorite(item, cat?.name || "未分类");
    if (tab.value === "library") await loadLibrary();
  }

  return {
    categories,
    config,
    items,
    page,
    lastPage,
    hasMore,
    query,
    categoryId,
    loading,
    loadingMore,
    errors,
    tab,
    library,
    groups,
    playing,
    browseSource,
    youtubeMode,
    bootstrapError,
    bootstrapping,
    keyOf,
    bootstrap,
    reloadCategories,
    search,
    loadMore,
    loadLibrary,
    favorite,
  };
});
