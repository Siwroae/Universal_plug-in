/** 本地持久化：浏览器用 localStorage；桌面 exe 同时写入 %APPDATA%/DevToolbox/kv.json。 */

type KvApi = {
  kv_get_all?: () => Promise<{ ok?: boolean; data?: Record<string, string> }>;
  kv_set?: (key: string, value: string) => Promise<{ ok?: boolean }>;
};

function desktopApi(): KvApi | null {
  return window.pywebview?.api || null;
}

function isWebView2(): boolean {
  return Boolean((window as unknown as { chrome?: { webview?: unknown } }).chrome?.webview);
}

function waitDesktopApi(timeoutMs: number): Promise<KvApi | null> {
  const existing = desktopApi();
  if (existing?.kv_get_all || existing?.kv_set) return Promise.resolve(existing);

  return new Promise((resolve) => {
    const finish = () => resolve(desktopApi());
    const timer = window.setTimeout(finish, timeoutMs);
    window.addEventListener(
      "pywebviewready",
      () => {
        window.clearTimeout(timer);
        finish();
      },
      { once: true },
    );
  });
}

/** 启动时把桌面端磁盘数据灌回 localStorage，必须在创建 Pinia / 挂载前调用。 */
export async function hydratePersist(): Promise<void> {
  const timeout = isWebView2() || "pywebview" in window ? 8000 : 80;
  const api = await waitDesktopApi(timeout);
  if (!api?.kv_get_all) return;
  try {
    const res = await api.kv_get_all();
    const data = res?.ok !== false ? res?.data : null;
    if (!data || typeof data !== "object") return;
    for (const [key, value] of Object.entries(data)) {
      if (typeof value === "string") localStorage.setItem(key, value);
    }
  } catch {
    /* ignore */
  }
}

export function persistGet(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function persistSet(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* ignore */
  }
  const api = desktopApi();
  if (api?.kv_set) {
    void api.kv_set(key, value);
    return;
  }
  void waitDesktopApi(5000).then((ready) => {
    void ready?.kv_set?.(key, value);
  });
}
