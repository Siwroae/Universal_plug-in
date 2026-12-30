export interface Category {
  id: string;
  name: string;
  group: string;
  adult?: boolean;
  pinned?: boolean;
  show_all?: boolean;
}

interface Rights {
  author?: string;
  origin?: string;
  license?: string;
  license_url?: string;
  attribution?: string;
}

export interface WallpaperItem extends Rights {
  id: string;
  source: string;
  title: string;
  thumb: string;
  url: string;
  page_url: string;
  width: number;
  height: number;
  tags: string[];
  category: string;
  nsfw?: boolean;
  path?: string;
}

export interface AppConfig {
  download_dir: string;
  sources: string[];
  purity: string;
  size: string;
  http_proxy?: string;
  wallhaven_api_key?: string;
  run_in_background?: boolean;
  suggested_proxy?: string;
  source_labels: Record<string, string>;
}

export interface DownloadStatus {
  busy: boolean;
  queued: number;
  total: number;
  done: number;
  failed: number;
  current: string;
  finish_id: number;
  errors: string[];
}

export interface LibraryItem extends Rights {
  favorite?: boolean;
  managed?: boolean;
  id: string;
  source: string;
  title: string;
  category: string;
  path: string;
  url: string;
  page_url?: string;
  width: number;
  height: number;
  saved_at: number;
}

export interface SearchResult {
  items: WallpaperItem[];
  page: number;
  last_page: number;
  errors: string[];
  raw_count?: number;
  size_dropped?: number;
  size_unknown?: number;
  source_names?: string[];
}

export interface SourceHealth {
  source: string;
  stage: string;
  count: number;
  success: number;
  avg_ms: number;
  error: string;
}
