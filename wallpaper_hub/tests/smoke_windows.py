"""在临时用户目录中验证已打包 EXE 的静态资源、配置、分类与本地 API，不启动桌面。"""

import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx


def smoke(executable: Path) -> None:
    with tempfile.TemporaryDirectory(dir=executable.parent) as work:
        env = {**os.environ, "LOCALAPPDATA": work, "USERPROFILE": work}
        with httpx.Client(base_url="http://127.0.0.1:8790", trust_env=False, timeout=2) as http:
            with socket.socket() as check:
                check.bind(("127.0.0.1", 8790))
            proc = subprocess.Popen([str(executable), "--server"], cwd=work, env=env)
            try:
                limit = time.monotonic() + 30
                while proc.poll() is None and time.monotonic() < limit:
                    try:
                        response = http.get("/")
                    except (httpx.ConnectError, httpx.ConnectTimeout):
                        continue
                    response.raise_for_status()
                    assets = re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"', response.text)
                    assert assets
                    for asset in assets:
                        assert asset.startswith(("./", "/")) and not asset.startswith("//")
                        assert http.get(asset).raise_for_status().content
                    cfg = http.get("/api/config").raise_for_status().json()
                    assert Path(work) in Path(cfg["download_dir"]).parents
                    assert cfg["sources"] == ["wallhaven", "360", "beauty"]
                    categories = http.get("/api/categories").raise_for_status().json()["categories"]
                    assert any(item["id"] == "beauty" for item in categories)
                    assert any(item["adult"] for item in categories)
                    assert http.get("/api/library").raise_for_status().json()["items"] == []
                    assert not http.get("/api/rotation").raise_for_status().json()["enabled"]
                    print(f"OK: {len(assets)} assets, {len(categories)} categories, isolated library and rotation")
                    return
                raise RuntimeError(f"EXE 未能启动，退出码 {proc.poll()}")
            finally:
                if proc.poll() is None:
                    # 只结束本次启动的服务子进程，让 bootloader 清理解压目录并退出。
                    command = (
                        f"Get-CimInstance Win32_Process -Filter 'ParentProcessId = {proc.pid}' | "
                        "ForEach-Object { $p = Get-Process -Id $_.ProcessId; "
                        "if ($p.Name -eq 'WallpaperHub') { $p.Kill(); $p.WaitForExit() } }"
                    )
                    try:
                        subprocess.run(["powershell.exe", "-NoProfile", "-Command", command], check=True, timeout=15)
                        proc.wait(timeout=10)
                    finally:
                        if proc.poll() is None:
                            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], check=True)
                            proc.wait(timeout=10)


if __name__ == "__main__":
    smoke(Path(sys.argv[1]).resolve(strict=True))
