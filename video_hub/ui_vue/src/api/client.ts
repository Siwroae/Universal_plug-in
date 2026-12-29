import axios from "axios";
import type { AppConfig, Category, LibraryItem, VideoItem } from "@/types";


const http = axios.create({ timeout: 25000 });

export function proxyUrl(url: string) {
  if (!url) return "";
  return `/api/proxy?url=${encodeURIComponent(url)}`;
}

// 允许直连的图床：这些站点的缩略图/CDN 直连更快，走代理反而容易 403 或拖慢首屏。
// hdslb.com / biliimg.com 是哔哩哔哩的图片 CDN，bilibili.com 兜底；直连失败时 ThumbCover 会回退到 /api/proxy。
const DIRECT_HOST =
  /(^|\.)(ytimg\.com|ggpht\.com|dmcdn\.net|dailymotion\.com|pexels\.com|pixabay\.com|archive\.org|odycdn\.com|lbry\.com|wikimedia\.org|hdslb\.com|bilibili\.com|biliimg\.com)$/i;

/** B 站的 pic 偶尔是 //i0.hdslb.com/... 这种协议相对地址，补成 https 才能正确判定与代理。 */
function absoluteUrl(url: string) {
  const value = (url || "").trim();
  return value.startsWith("//") ? `https:${value}` : value;
}

export function isDirectImage(url: string) {
  try {
    return DIRECT_HOST.test(new URL(absoluteUrl(url)).hostname);
  } catch {
    return false;
  }
}

export function imageSrc(url: string) {
  const value = absoluteUrl(url);
  if (!value) return "";
  return isDirectImage(value) ? value : proxyUrl(value);
}

export function imageFallback(url: string) {
  return isDirectImage(url) ? proxyUrl(absoluteUrl(url)) : "";
}

/** 直链视频文件（mp4/webm）走代理，绕开跨域与防盗链。 */
export function mediaPlaySrc(url: string) {
  const value = absoluteUrl(url);
  if (!value) return "";
  return proxyUrl(value);
}

/**
 * iframe 播放器地址：必须直连，绝不包 /api/proxy。
 * 哔哩哔哩 / YouTube 等站点的 embed 会校验 Referer 与顶层窗口，经代理会被拒播，
 * 所以这里原样返回；万一是历史遗留的代理地址，剥回原始地址（剥不干净就返回空串交给兜底 UI）。
 */
export function embedSrc(url: string) {
  const value = (url || "").trim();
  if (!value) return "";
  const wrapped = /^\/api\/proxy\?url=(.+)$/i.exec(value);
  if (!wrapped) return value;
  try {
    return decodeURIComponent(wrapped[1]);
  } catch {
    return "";
  }
}

export async function resolveUrl(url: string) {
  const { data } = await http.post<{ item: VideoItem }>("/api/resolve", null, { params: { url } });
  return data.item;
}

export async function fetchCategories() {
  const { data } = await http.get<{ categories: Category[] }>("/api/categories");
  return data.categories;
}

export async function fetchConfig() {
  const { data } = await http.get<AppConfig>("/api/config");
  return data;
}

export async function saveConfig(payload: Partial<AppConfig>) {
  const { data } = await http.post<AppConfig>("/api/config", payload);
  return data;
}

export async function searchVideos(payload: {
  category_id: string;
  query: string;
  page: number;
  sources?: string[];
}) {
  const { data } = await http.post<{
    items: VideoItem[];
    page: number;
    last_page: number;
    has_more?: boolean;
    errors: string[];
    youtube_mode?: "search" | "channel";
    source_names?: string[];
  }>("/api/search", payload);
  return data;
}

export async function fetchLibrary() {
  const { data } = await http.get<{ items: LibraryItem[]; groups: Record<string, number> }>(
    "/api/library",
  );
  return data;
}

export async function addFavorite(item: VideoItem, category_name = "") {
  const { data } = await http.post("/api/library", { item, category_name });
  return data;
}

export async function deleteLibrary(record_id: string) {
  const { data } = await http.post("/api/library/delete", null, {
    params: { record_id },
  });
  return data;
}

export async function checkNetwork() {
  const { data } = await http.get<{
    proxy: string;
    results: Record<string, { ok: boolean; status: number }>;
  }>("/api/network/check");
  return data;
}
