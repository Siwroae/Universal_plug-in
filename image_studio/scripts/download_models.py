"""Download Real-ESRGAN, YuNet, CodeFormer and GFPGAN ONNX models."""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.core.models import (  # noqa: E402
    DETECTOR_FILENAME,
    DETECTOR_URLS,
    FACE_RESTORERS,
    MODELS,
    writable_models_dir,
)


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"  GET {url}")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "ImageStudio/1.0"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as f:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                pct = done * 100 // total
                print(f"\r  {pct}% ({done // 1024 // 1024} MB)", end="", flush=True)
    print()
    tmp.replace(dest)


def main() -> int:
    out_dir = writable_models_dir()
    print(f"模型目录: {out_dir}")
    assets = [
        (spec.id, spec.name, spec.filename, spec.urls, 1_000_000)
        for spec in MODELS.values()
    ]
    assets.append(("yunet", "YuNet 人脸检测", DETECTOR_FILENAME, DETECTOR_URLS, 100_000))
    # CodeFormer is the recommended default; GFPGAN remains optional fallback.
    assets.append(
        (
            "codeformer",
            FACE_RESTORERS["codeformer"].name,
            FACE_RESTORERS["codeformer"].filename,
            FACE_RESTORERS["codeformer"].urls,
            1_000_000,
        )
    )
    assets.append(
        (
            "gfpgan",
            FACE_RESTORERS["gfpgan"].name,
            FACE_RESTORERS["gfpgan"].filename,
            FACE_RESTORERS["gfpgan"].urls,
            1_000_000,
        )
    )

    ok = 0
    required_ok = 0
    required_ids = {"realesrgan-x4plus", "yunet", "codeformer"}
    required_total = len(required_ids)
    for model_id, name, filename, urls, min_size in assets:
        dest = out_dir / filename
        required = model_id in required_ids
        if dest.is_file() and dest.stat().st_size > min_size:
            print(f"[skip] {model_id} 已存在 ({dest.stat().st_size // 1024 // 1024} MB)")
            ok += 1
            if required:
                required_ok += 1
            continue
        print(f"[download] {model_id} — {name}")
        last_err: Exception | None = None
        for url in urls:
            try:
                _download(url, dest)
                if dest.is_file() and dest.stat().st_size > min_size:
                    print(f"  OK → {dest} ({dest.stat().st_size // 1024 // 1024} MB)")
                    ok += 1
                    if required:
                        required_ok += 1
                    last_err = None
                    break
            except Exception as e:
                last_err = e
                print(f"  失败: {e}")
        if last_err is not None and not (dest.is_file() and dest.stat().st_size > min_size):
            level = "ERROR" if required else "WARNING"
            print(f"  {level}: 无法下载 {model_id}")
    print(f"\n完成: {ok}/{len(assets)}（必要模型 {required_ok}/{required_total}）")
    return 0 if required_ok == required_total else 1


if __name__ == "__main__":
    raise SystemExit(main())
