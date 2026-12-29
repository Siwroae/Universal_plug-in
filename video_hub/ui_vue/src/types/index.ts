export interface Category {
  id: string;
  name: string;
  group: string;
  pinned?: boolean;
  show_all?: boolean;
  adult?: boolean;
}

export interface VideoItem {
  id: string;
  source: string;
  title: string;
  author: string;
  thumb: string;
  page_url: string;
  embed_url: string;
  media_url?: string;
  duration: number;
  tags: string[];
  category: string;
  region: string;
  hint?: string;
}

export interface AppConfig {
  sources: string[];
  http_proxy: string;
  proxy_foreign_only: boolean;
  youtube_api_key: string;
  instagram_access_token: string;
  pexels_api_key: string;
  pixabay_api_key: string;
  region: string;
  purity: string;
  /** 推荐流时长上限（秒）：60 / 180 / 600，0 表示不限。非法值按 60 处理。 */
  max_duration?: number;
  all_sources: string[];
  browse_sources?: string[];
  foreign_sources: string[];
  suggested_proxy?: string;
  youtube_mode?: "search" | "channel";
}

export interface LibraryItem {
  id: string;
  source: string;
  title: string;
  author: string;
  thumb: string;
  page_url: string;
  embed_url: string;
  media_url?: string;
  duration: number;
  category: string;
  region: string;
  saved_at: number;
}
