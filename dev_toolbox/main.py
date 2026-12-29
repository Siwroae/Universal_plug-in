"""码工箱桌面入口：本地静态服务 + pywebview 窗口。"""

from __future__ import annotations

import base64
import functools
import http.server
import io
import json
import mimetypes
import os
import re
import socket
import sys
import threading
from pathlib import Path


APP_NAME = "DevToolbox"
APP_VERSION = "1.0.0"
WINDOW_TITLE = f"码工箱 · 在线开发工具 v{APP_VERSION}"


def resource_path(*parts: str) -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    else:
        base = Path(__file__).resolve().parent
    return base.joinpath(*parts)


def find_free_port(start: int = 18770) -> int:
    for port in range(start, start + 80):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return start


def acquire_single_instance(name: str = APP_NAME) -> bool:
    if sys.platform != "win32":
        return True
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPCVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel32.CreateMutexW(None, True, f"Global\\{name}_SingleInstance")
    if not handle:
        return True
    if kernel32.GetLastError() == 183:
        try:
            ctypes.windll.user32.MessageBoxW(0, "码工箱已经在运行。", "提示", 0x40)
        except Exception:
            print("码工箱已经在运行。")
        return False
    return True


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript",
        ".mjs": "application/javascript",
        ".json": "application/json",
        ".css": "text/css",
        ".svg": "image/svg+xml",
        ".woff": "font/woff",
        ".woff2": "font/woff2",
    }

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


def show_error(message: str) -> None:
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, message, WINDOW_TITLE, 0x10)
    except Exception:
        print(message)


def _writable_dir(folder: Path) -> Path | None:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return folder
    except OSError:
        return None


def app_data_dir() -> Path:
    roaming = os.environ.get("APPDATA")
    base = Path(roaming) if roaming else Path.home() / "AppData" / "Roaming"
    candidates = [base / APP_NAME]
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "app-data")
    else:
        candidates.append(Path(__file__).resolve().parent / ".app-data")
    for folder in candidates:
        ready = _writable_dir(folder)
        if ready is not None:
            return ready
    path = candidates[0]
    path.mkdir(parents=True, exist_ok=True)
    return path


_CLR_CONFIG = """<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <runtime>
    <loadFromRemoteSources enabled="true"/>
  </runtime>
</configuration>
"""


def _ensure_clr_config() -> None:
    """非系统盘上的单文件会把 DLL 解压到盘内，.NET 默认拒绝加载。先写好 exe.config。"""
    if not getattr(sys, "frozen", False):
        return
    try:
        cfg = Path(str(Path(sys.executable).resolve()) + ".config")
        if not cfg.exists():
            cfg.write_text(_CLR_CONFIG, encoding="utf-8")
    except OSError:
        pass


def _webview_storage() -> Path | None:
    """WebView2 在 AppData 下建配置会失败，窗口只剩白底。打包后放在程序目录旁。"""
    if getattr(sys, "frozen", False):
        candidates = [Path(sys.executable).resolve().parent / "webview-data"]
    else:
        candidates = [Path(__file__).resolve().parent / ".webview"]
    candidates.append(app_data_dir() / "webview")
    for folder in candidates:
        ready = _writable_dir(folder)
        if ready is not None:
            return ready
    return None


_kv_lock = threading.Lock()


def kv_file() -> Path:
    return app_data_dir() / "kv.json"


def read_kv() -> dict:
    path = kv_file()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_kv(data: dict) -> None:
    path = kv_file()
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".ico", ".tif", ".tiff", ".avif"}
MAX_PICK_FILES = 200
MAX_PICK_BYTES = 40 * 1024 * 1024


def _encode_image_files(paths: list[Path]) -> dict:
    files: list[dict] = []
    skipped = 0
    for path in paths:
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTS:
            skipped += 1
            continue
        try:
            if path.stat().st_size > MAX_PICK_BYTES:
                skipped += 1
                continue
            raw = path.read_bytes()
        except Exception:
            skipped += 1
            continue
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        files.append(
            {
                "filename": path.name,
                "mime": mime,
                "dataBase64": base64.b64encode(raw).decode("ascii"),
            }
        )
        if len(files) >= MAX_PICK_FILES:
            break
    return {"ok": True, "files": files, "skipped": skipped}


def downloads_dir() -> Path:
    """保存目录：优先用户的下载文件夹；受系统保护拦截写入时，退到程序旁边。"""
    home = Path.home()
    candidates = [home / "Downloads", home / "下载"]
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "downloads")
    else:
        candidates.append(Path(__file__).resolve().parent / ".downloads")
    for folder in candidates:
        ready = _writable_dir(folder)
        if ready is not None:
            return ready
    return candidates[-1]


def safe_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return cleaned or "download.bin"


class DesktopApi:
    """供前端调用的本机保存接口（WebView 内 <a download> 常无效）。"""

    def save_file(self, filename: str, data_base64: str, subdir: str = "") -> dict:
        try:
            raw = base64.b64decode(data_base64)
            root = downloads_dir()
            if subdir:
                root = root / safe_filename(subdir)
                root.mkdir(parents=True, exist_ok=True)
            path = root / safe_filename(filename)
            # 避免覆盖：同名则追加 (1)(2)...
            if path.exists():
                stem, suffix = path.stem, path.suffix
                i = 1
                while True:
                    cand = path.with_name(f"{stem} ({i}){suffix}")
                    if not cand.exists():
                        path = cand
                        break
                    i += 1
            path.write_bytes(raw)
            return {"ok": True, "path": str(path)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def save_files(self, files: list, subdir: str = "") -> dict:
        """files: [{filename, dataBase64}, ...]"""
        saved: list[str] = []
        try:
            for item in files:
                name = item.get("filename") or item.get("name") or "file.bin"
                data = item.get("dataBase64") or item.get("data") or ""
                res = self.save_file(name, data, subdir)
                if not res.get("ok"):
                    return {"ok": False, "error": res.get("error", "保存失败"), "saved": saved}
                saved.append(str(res["path"]))
            folder = str((downloads_dir() / safe_filename(subdir)) if subdir else downloads_dir())
            return {"ok": True, "saved": saved, "folder": folder}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "saved": saved}

    def kv_get_all(self) -> dict:
        with _kv_lock:
            raw = read_kv()
        data = {str(k): v if isinstance(v, str) else json.dumps(v, ensure_ascii=False) for k, v in raw.items()}
        return {"ok": True, "data": data}

    def kv_get(self, key: str) -> dict:
        with _kv_lock:
            data = read_kv()
        value = data.get(key)
        if value is not None and not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False)
        return {"ok": True, "value": value}

    def kv_set(self, key: str, value: str) -> dict:
        try:
            with _kv_lock:
                data = read_kv()
                data[str(key)] = "" if value is None else str(value)
                write_kv(data)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def pick_images(self) -> dict:
        try:
            import webview
            from webview import FileDialog

            if not webview.windows:
                return {"ok": False, "error": "窗口未就绪"}
            result = webview.windows[0].create_file_dialog(
                FileDialog.OPEN,
                allow_multiple=True,
                file_types=(
                    "图片 (*.png;*.jpg;*.jpeg;*.webp;*.gif;*.bmp;*.ico;*.tif;*.tiff)",
                    "所有文件 (*.*)",
                ),
            )
            if not result:
                return {"ok": True, "files": [], "cancelled": True}
            return _encode_image_files([Path(p) for p in result])
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def pick_image_folder(self) -> dict:
        try:
            import webview
            from webview import FileDialog

            if not webview.windows:
                return {"ok": False, "error": "窗口未就绪"}
            result = webview.windows[0].create_file_dialog(FileDialog.FOLDER)
            if not result:
                return {"ok": True, "files": [], "cancelled": True}
            folder = Path(result[0])
            paths: list[Path] = []
            for path in folder.rglob("*"):
                if path.is_file() and path.suffix.lower() in IMAGE_EXTS:
                    paths.append(path)
                    if len(paths) >= MAX_PICK_FILES:
                        break
            return _encode_image_files(paths)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def parse_share(self, text: str) -> dict:
        from media_parse import parse_share

        try:
            return parse_share(text)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def download_share(self, text: str, kind: str = "video") -> dict:
        from media_parse import download_share

        try:
            return download_share(text, kind or "video", downloads_dir() / "码工箱解析")
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_folder(self, path: str = "") -> dict:
        try:
            target = Path(path) if path else downloads_dir()
            if target.is_file():
                target = target.parent
            if sys.platform == "win32":
                os.startfile(str(target))  # type: ignore[attr-defined]
            return {"ok": True, "path": str(target)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}


def main() -> None:
    if sys.stdout is None:
        sys.stdout = io.TextIOWrapper(open(os.devnull, "wb"), encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = io.TextIOWrapper(open(os.devnull, "wb"), encoding="utf-8")

    if not acquire_single_instance():
        return

    dist = resource_path("web")
    index = dist / "index.html"
    if not index.is_file():
        show_error(f"未找到前端资源：{index}\n请先执行 npm run build，或使用 scripts\\build.bat 打包。")
        return

    port = find_free_port()
    handler = functools.partial(QuietHandler, directory=str(dist))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}/"
    api = DesktopApi()

    _ensure_clr_config()
    try:
        import webview

        webview.create_window(
            WINDOW_TITLE,
            url,
            width=1280,
            height=840,
            min_size=(960, 640),
            js_api=api,
        )
        storage = _webview_storage()
        if storage:
            webview.start(private_mode=False, storage_path=str(storage))
        else:
            webview.start(private_mode=False)
    except Exception as exc:
        import webbrowser

        webbrowser.open(url)
        show_error(f"桌面窗口启动失败，已改用浏览器打开。\n{exc}")
        threading.Event().wait()
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
