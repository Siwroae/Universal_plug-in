"""
LoRA 训练工具 - 主入口
"""
from __future__ import annotations

import os
import sys
import math
import time
import logging
import threading
import argparse
from pathlib import Path
from typing import Dict, List, Tuple

import yaml
import gradio as gr

# 确保项目根目录在 sys.path 中
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from engine.dataset import scan_dataset_dir
from engine.captioning import caption_images
from engine.trainer import LoraTrainer
from ui.layout import create_ui

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("lora_trainer")

# 全局训练器实例
_trainer: LoraTrainer = None
_training_thread: threading.Thread = None
_log_buffer: List[str] = []
_log_lock = threading.Lock()
_training_stats: Dict = {
    "step": 0,
    "total": 0,
    "loss": 0.0,
    "lr": 0.0,
    "epoch": 0,
}
_training_start_time: float = 0.0


def _format_eta(seconds: float) -> str:
    """将秒数格式化为可读 ETA"""
    if seconds <= 0 or not math.isfinite(seconds):
        return "--"
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours} 小时 {minutes} 分"
    if minutes:
        return f"{minutes} 分 {secs} 秒"
    return f"{secs} 秒"


def build_config_summary_html(
    model_name: str,
    resolution: int,
    batch_size: int,
    grad_accum: int,
    output_dir: str,
) -> str:
    """顶部当前配置摘要栏"""
    model = model_name or "未选择"
    eff_batch = int(batch_size or 1) * int(grad_accum or 1)
    out_dir = output_dir or "—"
    return f"""
    <div class="config-summary-bar">
        <div class="config-summary-title">当前配置摘要</div>
        <div class="config-summary-grid">
            <div class="config-summary-item">
                <span class="config-label">底模</span>
                <span class="config-value">{model}</span>
            </div>
            <div class="config-summary-item">
                <span class="config-label">分辨率</span>
                <span class="config-value">{int(resolution or 512)} px</span>
            </div>
            <div class="config-summary-item">
                <span class="config-label">批次</span>
                <span class="config-value">{int(batch_size or 1)} × {int(grad_accum or 1)}（等效 {eff_batch}）</span>
            </div>
            <div class="config-summary-item">
                <span class="config-label">输出目录</span>
                <span class="config-value config-value-mono">{out_dir}</span>
            </div>
        </div>
    </div>
    """


def build_readiness_html(
    data_ready: bool,
    params_ready: bool,
    can_start: bool,
    reasons: List[str],
) -> str:
    """步骤检查清单"""
    def _item(label: str, done: bool) -> str:
        state = "done" if done else "pending"
        mark = "✓" if done else "○"
        return f'<div class="checklist-item {state}"><span class="checklist-mark">{mark}</span>{label}</div>'

    start_state = "done" if can_start else "blocked"
    start_mark = "✓" if can_start else "!"
    start_label = "可以开始训练" if can_start else "暂不可开始"
    reason_html = ""
    if reasons:
        reason_html = (
            '<div class="checklist-reasons">'
            + "".join(f"<span>{r}</span>" for r in reasons)
            + "</div>"
        )

    return f"""
    <div class="readiness-checklist">
        <div class="readiness-title">训练前检查</div>
        <div class="checklist-items">
            {_item("数据就绪（目录存在、有图片且已标注）", data_ready)}
            {_item("参数已填写（底模与输出目录）", params_ready)}
            <div class="checklist-item {start_state}">
                <span class="checklist-mark">{start_mark}</span>{start_label}
            </div>
        </div>
        {reason_html}
    </div>
    """


def build_progress_html(
    step: int,
    total: int,
    loss: float,
    lr: float,
    epoch: int,
    eta_seconds: float,
    phase: str = "training",
) -> str:
    """训练进度面板（HTML 周期性刷新）"""
    pct = min(100, int(step / max(1, total) * 100)) if phase != "done" else 100
    eta_text = _format_eta(eta_seconds)
    status_color = "#3fb950" if phase == "done" else "#58a6ff" if phase == "initializing" else "#c9d1d9"
    status_text = {
        "initializing": "正在初始化…",
        "training": "训练进行中",
        "done": "训练完成",
        "error": "训练失败",
    }.get(phase, "训练进行中")

    return f"""
    <div class="progress-card">
        <div class="progress-header">
            <span class="progress-status" style="color:{status_color};">{status_text}</span>
            <span class="progress-pct">{pct}%</span>
        </div>
        <div class="progress-track">
            <div class="progress-fill" style="width:{pct}%;"></div>
        </div>
        <div class="progress-metrics">
            <div class="metric"><span class="metric-label">步数</span><span class="metric-value">{step} / {total}</span></div>
            <div class="metric"><span class="metric-label">Loss</span><span class="metric-value">{loss:.4f}</span></div>
            <div class="metric"><span class="metric-label">学习率</span><span class="metric-value">{lr:.2e}</span></div>
            <div class="metric"><span class="metric-label">Epoch</span><span class="metric-value">{epoch}</span></div>
            <div class="metric"><span class="metric-label">预计剩余</span><span class="metric-value">{eta_text}</span></div>
        </div>
    </div>
    """


def build_error_summary_html(message: str) -> str:
    """训练失败时的固定错误摘要（显示在日志上方）"""
    if not message:
        return ""
    safe_msg = message.replace("<", "&lt;").replace(">", "&gt;")
    return f"""
    <div class="error-summary">
        <div class="error-summary-title">训练失败</div>
        <div class="error-summary-body">{safe_msg}</div>
    </div>
    """


def on_refresh_ui_state(
    dataset_dir_val: str,
    model_name_val: str,
    resolution_val: int,
    batch_size_val: int,
    grad_accum_val: int,
    output_dir_val: str,
    training_state_val: str = "idle",
) -> Tuple[str, str, gr.update]:
    """刷新配置摘要与训练就绪状态"""
    info = scan_dataset_dir(dataset_dir_val or "")
    reasons: List[str] = []

    data_ready = (
        info.get("exists", False)
        and info.get("total_images", 0) > 0
        and info.get("uncaptioned", 0) == 0
    )
    if not info.get("exists"):
        reasons.append("数据集目录不存在")
    elif info.get("total_images", 0) == 0:
        reasons.append("数据集中没有训练图片")
    elif info.get("uncaptioned", 0) > 0:
        reasons.append(f"还有 {info['uncaptioned']} 张图片未标注")

    params_ready = bool(model_name_val) and bool((output_dir_val or "").strip())
    if not model_name_val:
        reasons.append("请选择底模")
    if not (output_dir_val or "").strip():
        reasons.append("请填写输出目录")

    can_start = data_ready and params_ready and training_state_val != "running"
    if training_state_val == "running":
        reasons = ["训练进行中，请等待完成或点击停止"]
    summary = build_config_summary_html(
        model_name_val,
        resolution_val,
        batch_size_val,
        grad_accum_val,
        output_dir_val,
    )
    checklist = build_readiness_html(data_ready, params_ready, can_start, reasons)
    return summary, checklist, gr.update(interactive=can_start)


def load_config(config_path: str = "config.yaml") -> Dict:
    """加载配置文件"""
    path = Path(config_path)
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


# ============================================================
# 事件处理：数据集
# ============================================================

def on_scan_dataset(image_dir: str) -> str:
    """扫描数据集目录"""
    info = scan_dataset_dir(image_dir)
    if not info["exists"]:
        return "⚠️ 目录不存在"
    return (
        f"📊 共 **{info['total_images']}** 张图片 | "
        f"🏷️ 已标注: **{info['captioned']}** 张 | "
        f"❌ 未标注: **{info['uncaptioned']}** 张"
    )


def on_caption_images(
    image_dir: str,
    prefix: str,
    undesired: str,
    threshold: float,
) -> tuple:
    """执行自动打标"""
    if not image_dir or not Path(image_dir).exists():
        return (
            '<div style="color:#f85149;">❌ 图片目录不存在</div>',
            "❌ 打标失败：目录不存在",
        )

    config = load_config()
    cap_config = config.get("captioning", {})

    data = caption_images(
        image_dir=image_dir,
        method="wd14",
        wd14_model=cap_config.get("wd14_model", "SmilingWolf/wd-swinv2-tagger-v3"),
        wd14_threshold=threshold,
        wd14_character_threshold=cap_config.get("wd14_character_threshold", 0.85),
        prefix=prefix,
        suffix="",
        undesired_tags=undesired,
        caption_ext=".txt",
    )
    if data and data.get("success"):
        progress_html = (
            '<div style="color:#3fb950; text-align:center; padding:10px;">'
            f'✅ {data["message"]}</div>'
        )
        result_md = (
            f"✅ **打标完成！**\n\n"
            f"- 处理图片: {data['total']} 张\n"
            f"- 成功标注: {data['captioned']} 张\n"
            f"- 标注文件已保存为同名的 .txt 文件\n"
            f"- 💡 建议抽查几个 .txt 确认标签质量"
        )
        return progress_html, result_md
    else:
        msg = data.get("message", "未知错误") if data else "处理超时"
        return (
            f'<div style="color:#f85149;">❌ {msg}</div>',
            f"❌ 打标失败: {msg}",
        )


# ============================================================
# 事件处理：模型扫描
# ============================================================

def on_scan_models(model_dir: str) -> tuple:
    """扫描底模目录"""
    cp_path = Path(model_dir)
    if not cp_path.exists():
        return (
            gr.update(choices=[], value=None),
            "⚠️ 模型目录不存在，请先放入 .safetensors 文件",
        )

    choices = []
    info_lines = ["**发现的模型：**\n"]

    # 单文件模型
    for ext in ("*.safetensors", "*.ckpt"):
        for f in sorted(cp_path.glob(ext)):
            name = f.stem
            choices.append(name)
            fsize = f.stat().st_size / (1024 ** 3)
            info_lines.append(f"- 📄 **{name}** ({fsize:.1f} GB)")

    # Diffusers 格式
    for item in sorted(cp_path.iterdir()):
        if item.is_dir() and (item / "model_index.json").exists():
            name = item.name
            if name not in choices:
                choices.append(name)
            info_lines.append(f"- 📁 **{name}** (Diffusers)")

    if not choices:
        return (
            gr.update(choices=[], value=None),
            "⚠️ 未发现模型。请将 .safetensors 文件放入模型目录",
        )

    return (
        gr.update(choices=choices, value=choices[0] if choices else None),
        "\n".join(info_lines),
    )


# ============================================================
# 事件处理：训练
# ============================================================

def _add_log(msg: str):
    """添加训练日志（线程安全）"""
    global _log_buffer, _log_lock
    with _log_lock:
        _log_buffer.append(msg)
        if len(_log_buffer) > 100:
            _log_buffer = _log_buffer[-100:]


def _training_progress_callback(step: int, total: int, loss: float, lr: float, epoch: int):
    """训练进度回调（在训练线程中调用）"""
    global _training_stats
    _training_stats.update(
        {"step": step, "total": total, "loss": loss, "lr": lr, "epoch": epoch}
    )
    _add_log(f"[Step {step}/{total}] Loss: {loss:.4f} | LR: {lr:.2e} | Epoch: {epoch}")


def on_start_training(
    # 数据集参数
    dataset_dir_val: str,
    image_size_val: int,
    center_crop_val: bool,
    flip_aug_val: bool,
    # 模型参数
    model_dir_val: str,
    model_name_val: str,
    model_type_val: str,
    # LoRA 参数
    lora_rank_val: int,
    lora_alpha_val: int,
    lora_dropout_val: float,
    train_text_encoder_val: bool,
    # 超参数
    learning_rate_val: float,
    lr_scheduler_val: str,
    lr_warmup_val: int,
    batch_size_val: int,
    grad_accum_val: int,
    max_steps_val: int,
    num_epochs_val: int,
    mixed_precision_val: str,
    optimizer_type_val: str,
    gradient_checkpoint_val: bool,
    # 保存
    output_dir_val: str,
    output_name_val: str,
    save_steps_val: int,
    save_limit_val: int,
    val_prompt_val: str,
    val_steps_val: int,
    progress=gr.Progress(),
):
    """开始训练"""
    global _trainer, _training_thread, _log_buffer, _training_stats, _training_start_time

    # 验证
    if not Path(dataset_dir_val).exists():
        yield from _training_error("训练图片目录不存在")
        return

    if not model_name_val:
        yield from _training_error("请先选择底模")
        return

    dataset_info = scan_dataset_dir(dataset_dir_val)
    if dataset_info.get("total_images", 0) == 0:
        yield from _training_error("数据集中没有训练图片")
        return
    if dataset_info.get("uncaptioned", 0) > 0:
        yield from _training_error(
            f"还有 {dataset_info['uncaptioned']} 张图片未标注，请先完成打标"
        )
        return

    # 构建配置
    config = {
        "models": {"checkpoint_dir": model_dir_val, "model_type": model_type_val},
        "dataset": {
            "image_dir": dataset_dir_val,
            "image_size": image_size_val,
            "center_crop": center_crop_val,
            "flip_aug": flip_aug_val,
            "caption_ext": ".txt",
        },
        "training": {
            "output_dir": output_dir_val,
            "output_name": output_name_val,
            "resolution": image_size_val,
            "learning_rate": learning_rate_val,
            "lr_scheduler": lr_scheduler_val,
            "lr_warmup_steps": lr_warmup_val,
            "optimizer": optimizer_type_val,
            "train_batch_size": batch_size_val,
            "gradient_accumulation_steps": grad_accum_val,
            "max_train_steps": max_steps_val,
            "num_epochs": num_epochs_val,
            "lora_rank": lora_rank_val,
            "lora_alpha": lora_alpha_val,
            "lora_dropout": lora_dropout_val,
            "train_text_encoder": train_text_encoder_val,
            "mixed_precision": mixed_precision_val,
            "use_8bit_adam": optimizer_type_val == "adamw8bit",
            "gradient_checkpointing": gradient_checkpoint_val,
            "save_steps": save_steps_val,
            "save_total_limit": save_limit_val,
            "validation_prompt": val_prompt_val,
            "validation_steps": val_steps_val,
            "validation_negative": "lowres, bad anatomy",
        },
        "performance": {
            "dataloader_num_workers": 2,
            "max_grad_norm": 1.0,
            "seed": 42,
        },
    }

    _log_buffer = []
    _training_stats = {"step": 0, "total": 0, "loss": 0.0, "lr": 0.0, "epoch": 0}
    _training_start_time = time.time()
    total_steps_target = max(
        1,
        int(max_steps_val) if max_steps_val and max_steps_val > 0 else int(num_epochs_val) * 10,
    )
    _training_stats["total"] = total_steps_target
    _add_log("开始初始化训练...")

    yield from _training_update("initializing", total_steps_target)

    # 创建训练器
    _trainer = LoraTrainer(
        config=config,
        progress_callback=_training_progress_callback,
    )

    # 设置底模路径 - 智能处理扩展名
    model_path = str(Path(model_dir_val) / f"{model_name_val}")
    if not Path(model_path).exists():
        # 如果用户选择的名称已经包含扩展名，不再添加
        if model_name_val.lower().endswith(('.safetensors', '.ckpt')):
            model_path = str(Path(model_dir_val) / model_name_val)
        else:
            model_path = str(Path(model_dir_val) / f"{model_name_val}.safetensors")
    if not Path(model_path).exists():
        yield from _training_error(f"找不到模型文件: {model_name_val}")
        return

    # 覆盖底模目录，让 trainer 直接找到
    config["models"]["checkpoint_dir"] = model_dir_val
    config["dataset"]["image_dir"] = dataset_dir_val

    _add_log(f"📦 底模: {model_name_val}")
    _add_log(f"📁 数据集: {dataset_dir_val}")
    _add_log(f"🔧 LoRA Rank: {lora_rank_val}, Alpha: {lora_alpha_val}")
    _add_log(f"📐 分辨率: {image_size_val}, 批次: {batch_size_val}×{grad_accum_val}")
    _add_log(f"📚 学习率: {learning_rate_val}, 调度器: {lr_scheduler_val}")

    # 在后台线程中运行训练
    result_container = {"result": None, "done": False}

    def _train_thread():
        try:
            result = _trainer.train()
            result_container["result"] = result
        except Exception as e:
            logger.error(f"训练异常: {e}", exc_info=True)
            result_container["result"] = {"success": False, "error": str(e)}
        result_container["done"] = True

    _training_thread = threading.Thread(target=_train_thread, daemon=True)
    _training_thread.start()

    # 轮询进度（HTML 周期性刷新，配合 Gradio Progress）
    last_log_len = 0

    while not result_container["done"]:
        time.sleep(1)

        log_text = "\n".join(_log_buffer[-20:])
        stats = _training_stats.copy()
        step = stats.get("step", 0)
        if _trainer and _trainer.current_step > step:
            step = _trainer.current_step
        total_for_progress = max(1, stats.get("total") or total_steps_target)
        loss = float(stats.get("loss", 0.0))
        lr = float(stats.get("lr", 0.0))
        epoch = int(stats.get("epoch", 0))
        elapsed = max(0.0, time.time() - _training_start_time)
        eta_seconds = (elapsed / step) * (total_for_progress - step) if step > 0 else 0.0

        if progress:
            progress(
                (step, total_for_progress),
                desc=f"Loss {loss:.4f} | ETA {_format_eta(eta_seconds)}",
            )

        progress_html = build_progress_html(
            step=step,
            total=total_for_progress,
            loss=loss,
            lr=lr,
            epoch=epoch,
            eta_seconds=eta_seconds,
            phase="training",
        )

        if len(_log_buffer) > last_log_len:
            last_log_len = len(_log_buffer)
            yield (
                progress_html,
                "",
                log_text,
                gr.update(),
                "",
                gr.update(value="running"),
            )
        else:
            yield (
                progress_html,
                "",
                log_text,
                gr.update(),
                "",
                gr.update(),
            )

    # 训练完成
    result = result_container["result"]
    if result and result.get("success"):
        final_loss = result.get("final_loss", 0)
        total_steps = result.get("total_steps", 0)
        total_time = result.get("total_time", 0)
        output_dir = result.get("output_dir", "")

        _add_log(f"✅ 训练完成! 步数: {total_steps}, 最终Loss: {final_loss:.4f}")

        log_text = "\n".join(_log_buffer[-20:])
        progress_html = build_progress_html(
            step=total_steps,
            total=max(total_steps, 1),
            loss=final_loss,
            lr=float(_training_stats.get("lr", 0.0)),
            epoch=int(_training_stats.get("epoch", 0)),
            eta_seconds=0.0,
            phase="done",
        )

        result_md = (
            f"## 训练成功完成\n\n"
            f"- 总训练步数: **{total_steps}**\n"
            f"- 最终 Loss: **{final_loss:.4f}**\n"
            f"- 总耗时: **{total_time/60:.0f} 分钟**\n"
            f"- 模型保存至: `{output_dir}`\n\n"
            f"**下一步：** 将 `{output_dir}` 中的 .safetensors 文件\n"
            f"复制到图片生成工具的 `models/loras/` 目录即可使用"
        )

        yield (progress_html, "", log_text, gr.update(), result_md, gr.update(value="idle"))
    else:
        error_msg = result.get("error", "未知错误") if result else "训练被中断"
        yield from _training_error(error_msg)


def _training_update(phase: str, total_steps: int):
    """生成训练状态更新"""
    progress_html = build_progress_html(
        step=0,
        total=total_steps,
        loss=0.0,
        lr=0.0,
        epoch=0,
        eta_seconds=0.0,
        phase="initializing",
    )
    yield (progress_html, "", "", gr.update(), "", gr.update(value="running"))


def _training_error(msg: str):
    """生成训练错误状态"""
    total = max(1, int(_training_stats.get("total") or 1))
    step = int(_training_stats.get("step") or 0)
    progress_html = build_progress_html(
        step=step,
        total=total,
        loss=float(_training_stats.get("loss", 0.0)),
        lr=float(_training_stats.get("lr", 0.0)),
        epoch=int(_training_stats.get("epoch", 0)),
        eta_seconds=0.0,
        phase="error",
    )
    _add_log(f"错误: {msg}")
    log_text = "\n".join(_log_buffer[-20:]) if _log_buffer else msg
    error_html = build_error_summary_html(msg)
    yield (
        progress_html,
        error_html,
        log_text,
        gr.update(),
        f"训练失败: {msg}",
        gr.update(value="idle"),
    )


def on_stop_training():
    """停止训练"""
    global _trainer
    if _trainer:
        _trainer.request_stop()
        _add_log("⚠️ 收到停止请求，训练将在当前步完成后停止...")
        log_text = "\n".join(_log_buffer[-20:]) if _log_buffer else "停止中..."
        return (
            '<div style="color:#d29922; text-align:center; padding:10px;">⚠️ 正在停止训练...</div>',
            log_text,
        )
    return (
        '<div style="color:#8b949e; text-align:center; padding:10px;">没有正在运行的训练</div>',
        "",
    )


# ============================================================
# 主函数
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="LoRA 训练工具 - 基于 Diffusers + PEFT")
    parser.add_argument("--config", "-c", type=str, default="config.yaml", help="配置文件路径")
    parser.add_argument("--port", "-p", type=int, default=7861, help="服务端口")
    parser.add_argument("--share", action="store_true", help="生成公开链接")
    parser.add_argument("--server-name", type=str, default="127.0.0.1", help="服务器地址")
    args = parser.parse_args()

    logger.info("LoRA 训练工具启动中...")
    logger.info(f"端口: {args.port}")

    # 确保必要目录存在
    for d in ["datasets/images", "outputs/lora", "models/checkpoints"]:
        Path(d).mkdir(parents=True, exist_ok=True)

    # 创建 UI（传入事件处理函数，在 Blocks 上下文内绑定事件）
    handlers = {
        "on_scan_dataset": on_scan_dataset,
        "on_caption_images": on_caption_images,
        "on_scan_models": on_scan_models,
        "on_refresh_ui_state": on_refresh_ui_state,
        "on_start_training": on_start_training,
        "on_stop_training": on_stop_training,
    }
    ui = create_ui(handlers=handlers)

    logger.info(f"启动地址: http://{args.server_name}:{args.port}")
    ui.launch(
        css=ui._css,
        theme=gr.themes.Soft(),
        server_name=args.server_name,
        server_port=args.port,
        share=args.share,
        inbrowser=True,
    )


if __name__ == "__main__":
    main()
