import type { MessageApiInjection } from "naive-ui/es/message/src/MessageProvider";

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const el = document.createElement("textarea");
      el.value = text;
      el.style.position = "fixed";
      el.style.left = "-9999px";
      document.body.appendChild(el);
      el.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(el);
      return ok;
    } catch {
      return false;
    }
  }
}

/** 复制并 toast，供各工具复用。 */
export async function copyWithToast(
  text: string,
  message: MessageApiInjection,
  okText = "已复制",
): Promise<boolean> {
  if (!text) {
    message.warning("没有可复制的内容");
    return false;
  }
  const ok = await copyText(text);
  message[ok ? "success" : "error"](ok ? okText : "复制失败");
  return ok;
}

type SaveResult = { ok: boolean; path?: string; folder?: string; error?: string; saved?: string[] };

type PickResult = {
  ok?: boolean;
  files?: { filename?: string; name?: string; mime?: string; dataBase64?: string }[];
  cancelled?: boolean;
  skipped?: number;
  error?: string;
};

declare global {
  interface Window {
    pywebview?: {
      api?: {
        save_file?: (filename: string, dataBase64: string, subdir?: string) => Promise<SaveResult>;
        save_files?: (files: { filename: string; dataBase64: string }[], subdir?: string) => Promise<SaveResult>;
        open_folder?: (path?: string) => Promise<SaveResult>;
        kv_get_all?: () => Promise<{ ok?: boolean; data?: Record<string, string> }>;
        kv_set?: (key: string, value: string) => Promise<{ ok?: boolean; error?: string }>;
        kv_get?: (key: string) => Promise<{ ok?: boolean; value?: string | null }>;
        pick_images?: () => Promise<PickResult>;
        pick_image_folder?: () => Promise<PickResult>;
        parse_share?: (text: string) => Promise<{ ok: boolean; error?: string; [key: string]: unknown }>;
        download_share?: (text: string, kind: string) => Promise<{ ok: boolean; error?: string; folder?: string; saved?: string[] }>;
      };
    };
  }
}

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || "");
      const i = result.indexOf(",");
      resolve(i >= 0 ? result.slice(i + 1) : result);
    };
    reader.onerror = () => reject(reader.error || new Error("读取失败"));
    reader.readAsDataURL(blob);
  });
}

function waitDesktopApi(timeoutMs = 5000): Promise<NonNullable<NonNullable<Window["pywebview"]>["api"]> | null> {
  if (window.pywebview?.api) return Promise.resolve(window.pywebview.api);
  return new Promise((resolve) => {
    const timer = window.setTimeout(() => resolve(window.pywebview?.api || null), timeoutMs);
    window.addEventListener(
      "pywebviewready",
      () => {
        window.clearTimeout(timer);
        resolve(window.pywebview?.api || null);
      },
      { once: true },
    );
  });
}

function triggerAnchorDownload(filename: string, url: string) {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.rel = "noopener";
  a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

export function hasDesktopSave(): boolean {
  return typeof window.pywebview?.api?.save_file === "function";
}

export type DownloadResult = { ok: boolean; path?: string; folder?: string; paths?: string[]; error?: string; via?: "desktop" | "browser" };

/** 保存单个文件。桌面壳写入「下载」目录；浏览器走 a[download]。 */
export async function downloadBlob(
  filename: string,
  blob: Blob,
  options?: { subdir?: string },
): Promise<DownloadResult> {
  const api = await waitDesktopApi();
  if (api?.save_file) {
    try {
      const dataBase64 = await blobToBase64(blob);
      const res = await api.save_file(filename, dataBase64, options?.subdir || "");
      if (!res?.ok) return { ok: false, error: res?.error || "保存失败", via: "desktop" };
      return { ok: true, path: res.path, via: "desktop" };
    } catch (e) {
      return { ok: false, error: e instanceof Error ? e.message : String(e), via: "desktop" };
    }
  }

  // 若处于 pywebview 但 API 未就绪，不要谎称成功
  if (typeof (window as Window & { chrome?: unknown }).chrome !== "undefined" && /webview/i.test(navigator.userAgent)) {
    // fall through to browser download as last resort
  }

  const url = URL.createObjectURL(blob);
  try {
    triggerAnchorDownload(filename, url);
    return { ok: true, via: "browser" };
  } finally {
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  }
}

/** 批量保存（桌面壳一次写入多文件）。 */
export async function downloadBlobs(
  files: { filename: string; blob: Blob }[],
  options?: { subdir?: string },
): Promise<DownloadResult> {
  if (!files.length) return { ok: false, error: "没有可保存的文件" };

  const api = await waitDesktopApi();
  if (api?.save_files) {
    try {
      const payload = [];
      for (const f of files) {
        payload.push({ filename: f.filename, dataBase64: await blobToBase64(f.blob) });
      }
      const res = await api.save_files(payload, options?.subdir || "");
      if (!res?.ok) return { ok: false, error: res?.error || "保存失败", via: "desktop" };
      return { ok: true, folder: res.folder, paths: res.saved, via: "desktop" };
    } catch (e) {
      return { ok: false, error: e instanceof Error ? e.message : String(e), via: "desktop" };
    }
  }

  for (const [i, f] of files.entries()) {
    if (i) await new Promise((r) => setTimeout(r, 250));
    const r = await downloadBlob(f.filename, f.blob);
    if (!r.ok) return { ok: false, error: r.error, via: r.via };
  }
  return { ok: true, via: "browser" };
}

export async function openDownloadsFolder(path?: string): Promise<void> {
  const api = await waitDesktopApi();
  await api?.open_folder?.(path || "");
}

export async function downloadText(filename: string, content: string, mime = "text/plain") {
  const blob = new Blob([content], { type: `${mime};charset=utf-8` });
  return downloadBlob(filename, blob);
}

export async function downloadDataUrl(filename: string, dataUrl: string) {
  const res = await fetch(dataUrl);
  const blob = await res.blob();
  return downloadBlob(filename, blob);
}

/** 下载并 toast，含路径或失败原因。 */
export async function downloadWithToast(
  message: MessageApiInjection,
  run: () => Promise<DownloadResult>,
  options?: { openFolder?: boolean },
): Promise<DownloadResult> {
  const res = await run();
  if (!res.ok) {
    message.error(res.error || "下载失败");
    return res;
  }
  if (res.path) {
    message.success(`已保存到 ${res.path}`);
    if (options?.openFolder) await openDownloadsFolder(res.path);
  } else if (res.folder) {
    message.success(`已保存 ${res.paths?.length || ""} 个文件到 ${res.folder}`);
    if (options?.openFolder) await openDownloadsFolder(res.folder);
  } else if (res.via === "browser") {
    message.success("已触发浏览器下载");
  } else {
    message.success("下载完成");
  }
  return res;
}
