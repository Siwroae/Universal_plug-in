"""HTTP API routes for image upscale tool."""

from __future__ import annotations

import asyncio
import base64
import json
import threading
import time
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from src.api.server import FileJobItem, JobState
from src.core.errors import CancelledError
from src.core.model_download import ensure_upscale_models
from src.core.models import (
    DEFAULT_FACE_RESTORER,
    DEFAULT_MODEL_ID,
    face_models_status,
    get_spec,
    list_models,
)
from src.core.processor import (
    ProcessOptions as UpscaleProcessOptions,
    process_batch as process_upscale_batch,
    render_upscale_preview,
)
from src.core.upscale import warmup
from src.modules.batch.effects import EffectOptions, list_filters
from src.modules.batch.processor import (
    CropRect,
    ProcessOptions as BatchProcessOptions,
    get_image_info,
    image_to_jpeg_bytes,
    list_images,
    make_preview_bytes,
    process_batch as process_basic_batch,
    render_preview_image,
)

router = APIRouter()


class ScanRequest(BaseModel):
    directory: str
    recursive: bool = False


class EffectParams(BaseModel):
    brightness: int = 100
    contrast: int = 100
    saturation: int = 100
    sharpen: int = 0
    filter_id: str = "none"
    filter_strength: int = 100
    auto_contrast: bool = False


class ProcessRequest(BaseModel):
    files: list[str]
    output_dir: str
    task_type: str = "upscale"  # upscale | batch
    # AI upscale
    model_id: str = DEFAULT_MODEL_ID
    scale: int = 4
    output_format: str = "png"
    quality: int = 95
    tile_size: int = 0
    overlap: int = 24
    tile_workers: int = 0
    face_restore: bool = False
    face_restorer: str = DEFAULT_FACE_RESTORER
    face_strength: float = 0.25
    face_fidelity: float = 0.9
    face_eye_protect: float = 0.98
    realism_enable: bool = False
    realism_strength: float = 0.22
    realism_texture: float = 0.18
    realism_grain: float = 0.1
    # Basic batch processing
    resize_mode: str = "none"
    width: int = 0
    height: int = 0
    resize_scale: float = 1.0
    max_side: int = 0
    crop_mode: str = "none"
    crop: dict[str, float] | None = None
    crop_ratio: str = ""
    per_image_crops: dict[str, dict[str, float]] = Field(default_factory=dict)
    keep_exif: bool = False
    effects: EffectParams = Field(default_factory=EffectParams)
    overwrite: bool = False
    name_suffix: str = "_x4"


class UpscalePreviewRequest(BaseModel):
    path: str
    model_id: str = DEFAULT_MODEL_ID
    scale: int = 4
    max_side: int = 240
    face_restore: bool = False
    face_restorer: str = DEFAULT_FACE_RESTORER
    face_strength: float = 0.25
    face_fidelity: float = 0.9
    face_eye_protect: float = 0.98
    realism_enable: bool = False
    realism_strength: float = 0.22
    realism_texture: float = 0.18
    realism_grain: float = 0.1


class EffectPreviewRequest(BaseModel):
    path: str
    max_side: int = 900
    apply_crop: bool = True
    crop_mode: str = "none"
    crop: dict[str, float] | None = None
    crop_ratio: str = ""
    effects: EffectParams = Field(default_factory=EffectParams)


def _to_crop(d: dict[str, float] | None) -> CropRect | None:
    if not d:
        return None
    return CropRect(
        float(d.get("x", 0)),
        float(d.get("y", 0)),
        float(d.get("w", 1)),
        float(d.get("h", 1)),
    )


def _to_effects(e: EffectParams | None) -> EffectOptions:
    if not e:
        return EffectOptions()
    return EffectOptions(
        brightness=e.brightness,
        contrast=e.contrast,
        saturation=e.saturation,
        sharpen=e.sharpen,
        filter_id=e.filter_id,
        filter_strength=e.filter_strength,
        auto_contrast=e.auto_contrast,
    )


def _build_batch_options(req: ProcessRequest) -> BatchProcessOptions:
    per_crops = {
        k: CropRect(float(v["x"]), float(v["y"]), float(v["w"]), float(v["h"]))
        for k, v in req.per_image_crops.items()
        if v
    }
    return BatchProcessOptions(
        output_format=req.output_format,
        quality=req.quality,
        resize_mode=req.resize_mode,
        width=req.width,
        height=req.height,
        scale=req.resize_scale,
        max_side=req.max_side,
        crop_mode=req.crop_mode,
        crop=_to_crop(req.crop),
        crop_ratio=req.crop_ratio,
        per_image_crops=per_crops,
        keep_exif=req.keep_exif,
        overwrite=req.overwrite,
        name_suffix=req.name_suffix,
        effects=_to_effects(req.effects),
    )


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/models")
def models() -> dict[str, Any]:
    return {
        "models": list_models(),
        "default": DEFAULT_MODEL_ID,
        "face_restore": face_models_status(),
    }


@router.post("/models/warmup")
def models_warmup(model_id: str = DEFAULT_MODEL_ID) -> dict[str, Any]:
    try:
        return warmup(model_id)
    except Exception as e:
        raise HTTPException(400, str(e)) from e


@router.post("/dialog/folder")
def dialog_folder() -> dict[str, str | None]:
    from src.api.webview import open_folder_dialog

    return {"path": open_folder_dialog()}


@router.post("/dialog/files")
def dialog_files() -> dict[str, list[str]]:
    from src.api.webview import open_files_dialog

    return {"files": open_files_dialog()}


@router.post("/scan")
def scan(req: ScanRequest) -> dict[str, Any]:
    directory = req.directory.strip()
    if not directory or not Path(directory).is_dir():
        raise HTTPException(400, "目录不存在")
    images = list_images(directory, recursive=req.recursive)
    return {
        "directory": str(Path(directory).resolve()),
        "count": len(images),
        "images": [img.__dict__ for img in images],
    }


@router.post("/inspect")
def inspect(files: list[str]) -> dict[str, Any]:
    images = []
    for f in files:
        info = get_image_info(f)
        if info:
            images.append(info.__dict__)
    return {"count": len(images), "images": images}


@router.get("/preview")
def preview(
    path: str = Query(...),
    max_side: int = Query(1200, ge=64, le=4096),
) -> Response:
    p = Path(path)
    if not p.is_file():
        raise HTTPException(404, "文件不存在")
    data = make_preview_bytes(str(p), max_side=max_side, fmt="JPEG")
    if not data:
        raise HTTPException(400, "无法读取图片")
    return Response(content=data, media_type="image/jpeg")


@router.get("/preview_b64")
def preview_b64(
    path: str = Query(...),
    max_side: int = Query(800, ge=64, le=2048),
) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        raise HTTPException(404, "文件不存在")
    info = get_image_info(str(p))
    data = make_preview_bytes(str(p), max_side=max_side, fmt="JPEG")
    if not data or not info:
        raise HTTPException(400, "无法读取图片")
    return {
        "info": info.__dict__,
        "data_url": "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii"),
    }


@router.get("/effects/filters")
def effects_filters() -> dict[str, Any]:
    return {"filters": list_filters()}


@router.post("/effects/preview")
def effects_preview(req: EffectPreviewRequest) -> dict[str, Any]:
    p = Path(req.path)
    if not p.is_file():
        raise HTTPException(404, "文件不存在")

    per_crops: dict[str, CropRect] = {}
    crop = _to_crop(req.crop)
    if req.crop_mode == "per_image" and crop:
        per_crops[str(p.resolve())] = crop

    options = BatchProcessOptions(
        crop_mode=req.crop_mode if req.apply_crop else "none",
        crop=crop if req.crop_mode == "rect" else None,
        crop_ratio=req.crop_ratio,
        per_image_crops=per_crops,
        effects=_to_effects(req.effects),
    )

    original = render_preview_image(
        str(p),
        options=BatchProcessOptions(
            crop_mode=options.crop_mode,
            crop=options.crop,
            crop_ratio=options.crop_ratio,
            per_image_crops=options.per_image_crops,
        ),
        max_side=req.max_side,
        apply_geometry=True,
    )
    effected = render_preview_image(
        str(p),
        options=options,
        max_side=req.max_side,
        apply_geometry=True,
    )
    if not original or not effected:
        raise HTTPException(400, "无法生成预览")

    return {
        "original": "data:image/jpeg;base64,"
        + base64.b64encode(image_to_jpeg_bytes(original)).decode("ascii"),
        "effected": "data:image/jpeg;base64,"
        + base64.b64encode(image_to_jpeg_bytes(effected)).decode("ascii"),
        "has_effects": options.effects.has_any(),
    }


@router.post("/upscale/preview")
def upscale_preview(req: UpscalePreviewRequest) -> dict[str, Any]:
    p = Path(req.path)
    if not p.is_file():
        raise HTTPException(404, "文件不存在")
    pair = render_upscale_preview(
        str(p),
        model_id=req.model_id,
        scale=req.scale,
        max_side=req.max_side,
        face_restore=req.face_restore,
        face_restorer=req.face_restorer,
        face_strength=req.face_strength,
        face_fidelity=req.face_fidelity,
        face_eye_protect=req.face_eye_protect,
        realism_enable=req.realism_enable,
        realism_strength=req.realism_strength,
        realism_texture=req.realism_texture,
        realism_grain=req.realism_grain,
    )
    if not pair:
        raise HTTPException(400, "无法生成超分预览（请确认模型已下载）")
    original, up, meta = pair
    return {
        "original": "data:image/jpeg;base64,"
        + base64.b64encode(image_to_jpeg_bytes(original)).decode("ascii"),
        "upscaled": "data:image/jpeg;base64,"
        + base64.b64encode(image_to_jpeg_bytes(up)).decode("ascii"),
        "scale": req.scale,
        "face_restore": req.face_restore,
        "face_restorer": req.face_restorer,
        "realism_enable": req.realism_enable,
        "faces_restored": meta.get("faces_restored", 0),
        "face_mode": meta.get("face_mode", "none"),
        "note": meta.get("note", ""),
    }


@router.get("/job")
def job_status(request: Request) -> dict[str, Any]:
    return request.app.state.state.job.snapshot()


@router.get("/job/stream")
async def job_stream(request: Request) -> EventSourceResponse:
    state = request.app.state.state

    async def event_generator() -> AsyncIterator[dict[str, str]]:
        last_seq = -1
        while True:
            if await request.is_disconnected():
                break
            snap = state.job.snapshot()
            if snap["seq"] != last_seq:
                last_seq = snap["seq"]
                yield {"event": "progress", "data": json.dumps(snap, ensure_ascii=False)}
            else:
                yield {"event": "ping", "data": "{}"}
            await asyncio.to_thread(state._progress_event.wait, 0.35)
            state._progress_event.clear()

    return EventSourceResponse(event_generator())


@router.post("/job/cancel")
def job_cancel(request: Request) -> dict[str, bool]:
    state = request.app.state.state
    if not state.job.running:
        return {"ok": True, "running": False}
    state.job.cancel = True
    state.job.phase = "cancelling"
    state.job.detail = "正在取消，等待当前分块结束…"
    state.log("已请求取消…")
    state.notify_progress()
    return {"ok": True, "running": True}


@router.post("/process")
def start_process(req: ProcessRequest, request: Request) -> dict[str, Any]:
    state = request.app.state.state
    with state._job_lock:
        if state.job.running:
            raise HTTPException(409, "已有任务在运行")

        if not req.files:
            raise HTTPException(400, "未选择图片")
        if not req.output_dir.strip():
            raise HTTPException(400, "请指定输出目录")
        if req.task_type not in ("batch", "upscale"):
            raise HTTPException(400, "未知任务类型")
        if req.task_type == "upscale" and req.scale not in (2, 4):
            raise HTTPException(400, "倍率仅支持 2 或 4")

        out = Path(req.output_dir.strip())
        try:
            out.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            raise HTTPException(400, f"无法创建输出目录: {e}") from e

        suffix = req.name_suffix
        if req.task_type == "batch":
            if not suffix:
                suffix = "_out"
            req.name_suffix = suffix
            options = _build_batch_options(req)
        else:
            try:
                model_scale = get_spec(req.model_id).scale
            except Exception:
                model_scale = req.scale
            out_scale = min(req.scale, model_scale)
            if not suffix:
                suffix = f"_x{out_scale}"
            options = UpscaleProcessOptions(
                model_id=req.model_id,
                scale=out_scale,
                output_format=req.output_format,
                quality=req.quality,
                tile_size=req.tile_size,
                overlap=req.overlap,
                tile_workers=max(0, min(4, req.tile_workers)),
                face_restore=req.face_restore,
                face_restorer=req.face_restorer or DEFAULT_FACE_RESTORER,
                face_strength=max(0.0, min(1.0, req.face_strength)),
                face_fidelity=max(0.0, min(1.0, req.face_fidelity)),
                face_eye_protect=max(0.0, min(0.98, req.face_eye_protect)),
                realism_enable=req.realism_enable,
                realism_strength=max(0.0, min(1.0, req.realism_strength)),
                realism_texture=max(0.0, min(1.0, req.realism_texture)),
                realism_grain=max(0.0, min(1.0, req.realism_grain)),
                overwrite=req.overwrite,
                name_suffix=suffix,
            )

        files = list(req.files)
        items = {
            path: FileJobItem(path=path, name=Path(path).name, status="pending")
            for path in files
        }

        state.job = JobState(
            running=True,
            current=0,
            total=len(files),
            success=0,
            failed_count=0,
            current_file="",
            current_name="",
            phase="idle",
            detail="",
            tile_current=0,
            tile_total=0,
            percent=0.0,
            last_error=None,
            result=None,
            cancel=False,
            logs=[],
            items=items,
            seq=0,
        )
        if req.task_type == "batch":
            state.log(f"开始基础处理 {len(files)} 张 ({req.output_format}) → {out}")
        else:
            mode = f" + 人脸修复/{req.face_restorer}" if req.face_restore else ""
            mode += " + 真实感增强" if req.realism_enable else ""
            state.log(f"开始 AI 增强 {len(files)} 张 ({req.scale}x / {req.model_id}{mode}) → {out}")
        state.job.recompute_percent()
        state.notify_progress()

        output_dir = str(out)
        last_tile_notify = 0.0

        def _run() -> None:
            nonlocal last_tile_notify

            def on_progress(
                cur: int,
                total: int,
                path: str,
                err: str | None,
                phase: str,
                output: str | None,
                tile_current: int = 0,
                tile_total: int = 0,
                detail: str = "",
            ) -> None:
                nonlocal last_tile_notify
                item = state.job.items.get(path)
                state.job.current = cur
                state.job.total = total
                state.job.current_file = path
                state.job.current_name = Path(path).name
                state.job.phase = phase
                state.job.detail = detail
                state.job.tile_current = tile_current
                state.job.tile_total = tile_total
                state.job.last_error = err
                name = Path(path).name

                if phase == "start":
                    if item:
                        item.status = "running"
                        item.error = None
                        item.output = None
                    action = "基础处理中" if req.task_type == "batch" else "AI 增强中"
                    state.log(f"[{cur}/{total}] {action} {name}")
                    state.job.recompute_percent()
                    state.notify_progress()
                    return

                if phase in ("tile", "face", "realism"):
                    # Keep showing cancel intent while waiting for the current tile.
                    if state.job.cancel:
                        state.job.phase = "cancelling"
                        state.job.detail = "正在取消，等待当前分块结束…"
                    now = time.monotonic()
                    # Throttle UI updates during dense tile loops.
                    if (
                        phase in ("face", "realism")
                        or tile_current == tile_total
                        or state.job.cancel
                        or now - last_tile_notify >= 0.2
                    ):
                        last_tile_notify = now
                        state.job.recompute_percent()
                        state.notify_progress()
                    return

                if phase == "cancelled":
                    if item:
                        item.status = "skipped"
                        item.error = None
                    state.job.tile_current = 0
                    state.job.tile_total = 0
                    state.job.detail = "已取消"
                    state.log(f"[{cur}/{total}] 已取消 {name}")
                    state.job.recompute_percent()
                    state.notify_progress()
                    return

                if err:
                    if item:
                        item.status = "error"
                        item.error = err
                    state.job.failed_count += 1
                    state.job.tile_current = 0
                    state.job.tile_total = 0
                    state.log(f"[{cur}/{total}] 失败 {name}: {err}")
                else:
                    if item:
                        item.status = "done"
                        item.output = output
                    state.job.success += 1
                    state.job.tile_current = 0
                    state.job.tile_total = 0
                    state.log(f"[{cur}/{total}] 完成 {name}")
                state.job.recompute_percent()
                state.notify_progress()

            try:
                if req.task_type == "batch":
                    result = process_basic_batch(
                        files,
                        output_dir,
                        options,
                        on_progress=lambda cur, total, path, err, phase, output: on_progress(
                            cur,
                            total,
                            path,
                            err,
                            phase,
                            output,
                            0,
                            0,
                            "基础处理中…" if phase == "start" else "",
                        ),
                        should_stop=lambda: state.job.cancel,
                    )
                else:
                    def on_model_status(message: str) -> None:
                        state.job.phase = "download"
                        state.job.current = 1 if files else 0
                        state.job.current_name = "准备 AI 模型"
                        state.job.detail = message
                        state.log(message)
                        state.job.recompute_percent()
                        state.notify_progress()

                    ensure_upscale_models(
                        req.model_id,
                        face_restore=req.face_restore,
                        face_restorer=req.face_restorer or DEFAULT_FACE_RESTORER,
                        on_status=on_model_status,
                        should_stop=lambda: state.job.cancel,
                    )
                    result = process_upscale_batch(
                        files,
                        output_dir,
                        options,
                        on_progress=on_progress,
                        should_stop=lambda: state.job.cancel,
                    )
                if result.get("cancelled") or state.job.cancel:
                    for item in state.job.items.values():
                        if item.status in ("pending", "running"):
                            item.status = "skipped"
                state.job.result = result
                state.job.phase = "idle"
                state.job.detail = "已取消" if result.get("cancelled") else ""
                state.log(
                    f"完成: 成功 {result['success']}/{result['total']}"
                    + (f", 失败 {len(result['failed'])}" if result["failed"] else "")
                    + (" (已取消)" if result.get("cancelled") else "")
                )
            except CancelledError:
                state.job.result = {"cancelled": True}
                state.job.phase = "idle"
                state.job.detail = "已取消"
                state.log("任务已取消")
            except Exception as e:
                state.job.result = {"error": str(e)}
                state.job.phase = "idle"
                state.job.detail = ""
                state.log(f"任务异常: {e}")
            finally:
                state.job.running = False
                if state.job.cancel or (state.job.result or {}).get("cancelled"):
                    # Keep last known percent; don't jump to 100 on cancel.
                    pass
                elif state.job.success + state.job.failed_count:
                    state.job.percent = 100.0
                state.notify_progress()

        threading.Thread(target=_run, daemon=True).start()
        return {"ok": True, "total": len(files)}
