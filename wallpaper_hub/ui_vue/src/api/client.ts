import axios from "axios";
import type { AppConfig, Category, DownloadStatus, LibraryItem, SearchResult, SourceHealth, WallpaperItem } from "@/types";

const http = axios.create({ timeout: 25000 });

export function imageSrc(url: string, preview = false) {
  if (!url) return "";
  return `/api/proxy?url=${encodeURIComponent(url)}&preview=${preview}`;
}

export function localUrl(path: string) {
  return `/api/local?path=${encodeURIComponent(path)}`;
}

export async function fetchCategories() {
  const { data } = await http.get<{ categories: Category[] }>("/api/categories");
  return data.categories;
}

export async function fetchConfig() {
  const { data } = await http.get<AppConfig>("/api/config");
  return data;
}

export async function saveConfig(payload: Partial<AppConfig> & Record<string, unknown>) {
  const { data } = await http.post<AppConfig>("/api/config", payload);
  return data;
}

export async function dialogFolder() {
  const { data } = await http.post<{ path: string | null }>("/api/dialog/folder");
  return data.path;
}

export async function searchWallpapers(payload: {
  category_id: string;
  query: string;
  page: number;
  sources?: string[];
}, signal?: AbortSignal) {
  const { data } = await http.post<SearchResult>("/api/search", payload, { signal, timeout: 35000 });
  return data;
}

export async function setDesktopWallpaper(payload: {
  item: WallpaperItem & { path?: string };
  category_id?: string;
  category_name?: string;
}) {
  // 在线设置包括完整原图下载与校验，不能套用搜索的 25 秒超时。
  const { data } = await http.post<{ ok: boolean; path: string }>("/api/wallpaper/set", payload, {timeout: 0});
  return data;
}

export async function enqueueDownload(payload: {
  items: WallpaperItem[];
  category_id: string;
  category_name: string;
}) {
  const { data } = await http.post<DownloadStatus>("/api/download", payload);
  return data;
}

export async function fetchDownloadStatus() {
  const { data } = await http.get<DownloadStatus>("/api/download/status");
  return data;
}

export async function fetchLibrary() {
  const { data } = await http.get<{ items: LibraryItem[]; groups: Record<string, number> }>(
    "/api/library",
  );
  return data;
}

export async function checkNetwork() {
  const { data } = await http.get<{ results: SourceHealth[] }>("/api/network/check");
  return data.results;
}

export async function retryFailed() {
  return (await http.post<DownloadStatus>("/api/download/retry")).data;
}

export async function setFavorite(record_id: string, favorite: boolean) {
  await http.post("/api/library/favorite", null, { params: {record_id, favorite} });
}

export async function deleteLibrary(record_id: string, remove_file = false) {
  const { data } = await http.post("/api/library/delete", null, {
    params: { record_id, remove_file },
  });
  return data;
}

export async function openLibraryDir() {
  const { data } = await http.post<{ ok: boolean; path: string }>("/api/library/open");
  return data;
}
