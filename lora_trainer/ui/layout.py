"""
LoRA 训练工具 - Gradio UI 布局
"""
from __future__ import annotations

from typing import Optional, Dict
import gradio as gr


def create_ui(handlers: Optional[Dict] = None) -> gr.Blocks:
    """构建训练界面"""
    css = """
    body, .gradio-container {
        background: #0d1117 !important;
        color: #c9d1d9 !important;
    }
    .gradio-container {
        max-width: 1200px !important;
        margin: 0 auto !important;
        padding: 16px 20px 24px !important;
    }
    .panel-box, .card-panel {
        background: #161b22 !important;
        border: 1px solid #30363d !important;
        border-radius: 10px !important;
        padding: 18px !important;
        margin-bottom: 16px !important;
        box-shadow: 0 1px 2px rgba(0, 0, 0, 0.25) !important;
    }
    .config-summary-bar {
        background: #161b22 !important;
        border: 1px solid #30363d !important;
        border-radius: 10px !important;
        padding: 14px 18px !important;
        margin: 0 0 16px 0 !important;
    }
    .config-summary-title {
        font-size: 12px !important;
        font-weight: 600 !important;
        color: #8b949e !important;
        text-transform: uppercase !important;
        letter-spacing: 0.06em !important;
        margin-bottom: 10px !important;
    }
    .config-summary-grid {
        display: grid !important;
        grid-template-columns: repeat(4, minmax(0, 1fr)) !important;
        gap: 12px 16px !important;
    }
    @media (max-width: 900px) {
        .config-summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
    }
    .config-summary-item {
        display: flex !important;
        flex-direction: column !important;
        gap: 4px !important;
        min-width: 0 !important;
    }
    .config-label {
        font-size: 11px !important;
        color: #8b949e !important;
    }
    .config-value {
        font-size: 13px !important;
        color: #e6edf3 !important;
        font-weight: 600 !important;
        word-break: break-all !important;
    }
    .config-value-mono {
        font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace !important;
        font-weight: 500 !important;
    }
    .readiness-checklist {
        background: #161b22 !important;
        border: 1px solid #30363d !important;
        border-radius: 10px !important;
        padding: 16px 18px !important;
        margin-bottom: 16px !important;
    }
    .readiness-title {
        font-size: 12px !important;
        font-weight: 600 !important;
        color: #8b949e !important;
        text-transform: uppercase !important;
        letter-spacing: 0.06em !important;
        margin-bottom: 10px !important;
    }
    .checklist-items { display: flex !important; flex-direction: column !important; gap: 8px !important; }
    .checklist-item {
        display: flex !important;
        align-items: center !important;
        gap: 8px !important;
        font-size: 13px !important;
        color: #8b949e !important;
    }
    .checklist-item.done { color: #3fb950 !important; }
    .checklist-item.blocked { color: #f85149 !important; }
    .checklist-mark {
        display: inline-flex !important;
        width: 18px !important;
        justify-content: center !important;
        font-weight: 700 !important;
    }
    .checklist-reasons {
        margin-top: 10px !important;
        padding-top: 10px !important;
        border-top: 1px solid #30363d !important;
        display: flex !important;
        flex-direction: column !important;
        gap: 4px !important;
        font-size: 12px !important;
        color: #f85149 !important;
    }
    .error-summary {
        background: #2a1515 !important;
        border: 1px solid #f8514966 !important;
        border-left: 4px solid #f85149 !important;
        border-radius: 8px !important;
        padding: 12px 14px !important;
        margin-bottom: 12px !important;
    }
    .error-summary-title {
        font-size: 13px !important;
        font-weight: 700 !important;
        color: #f85149 !important;
        margin-bottom: 6px !important;
    }
    .error-summary-body {
        font-size: 13px !important;
        color: #ffa198 !important;
        line-height: 1.5 !important;
        word-break: break-word !important;
    }
    .progress-card {
        background: #0d1117 !important;
        border: 1px solid #30363d !important;
        border-radius: 8px !important;
        padding: 14px !important;
    }
    .progress-header {
        display: flex !important;
        justify-content: space-between !important;
        align-items: center !important;
        margin-bottom: 10px !important;
        font-size: 13px !important;
    }
    .progress-pct { color: #58a6ff !important; font-weight: 700 !important; }
    .progress-track {
        background: #21262d !important;
        border-radius: 999px !important;
        height: 10px !important;
        overflow: hidden !important;
        margin-bottom: 12px !important;
    }
    .progress-fill {
        background: linear-gradient(90deg, #238636, #3fb950) !important;
        height: 100% !important;
        border-radius: 999px !important;
        transition: width 0.4s ease !important;
    }
    .progress-metrics {
        display: grid !important;
        grid-template-columns: repeat(5, minmax(0, 1fr)) !important;
        gap: 8px !important;
    }
    @media (max-width: 900px) {
        .progress-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
    }
    .metric {
        background: #161b22 !important;
        border: 1px solid #30363d !important;
        border-radius: 6px !important;
        padding: 8px 10px !important;
    }
    .metric-label {
        display: block !important;
        font-size: 11px !important;
        color: #8b949e !important;
        margin-bottom: 2px !important;
    }
    .metric-value {
        font-size: 13px !important;
        color: #e6edf3 !important;
        font-weight: 600 !important;
        font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace !important;
    }
    .section-title {
        font-size: 14px !important;
        font-weight: bold !important;
        color: #58a6ff !important;
        margin-bottom: 10px !important;
        text-transform: uppercase !important;
        letter-spacing: 1px !important;
        border-bottom: 1px solid #30363d !important;
        padding-bottom: 6px !important;
    }
    .tip-box {
        background: #1c2128 !important;
        border-left: 3px solid #58a6ff !important;
        border-radius: 4px !important;
        padding: 8px 12px !important;
        margin: 8px 0 !important;
        font-size: 12px !important;
        color: #8b949e !important;
    }
    .warn-box {
        background: #2a1f1f !important;
        border-left: 3px solid #f85149 !important;
        border-radius: 4px !important;
        padding: 8px 12px !important;
        margin: 8px 0 !important;
        font-size: 12px !important;
    }
    .step-indicator {
        display: inline-block;
        background: #58a6ff !important;
        color: white !important;
        border-radius: 50% !important;
        width: 24px !important;
        height: 24px !important;
        text-align: center !important;
        line-height: 24px !important;
        font-weight: bold !important;
        font-size: 13px !important;
        margin-right: 8px !important;
    }
    input, textarea, select {
        background: #0d1117 !important;
        color: #c9d1d9 !important;
        border: 1px solid #30363d !important;
    }
    input:focus, textarea:focus, select:focus {
        border-color: #58a6ff !important;
        box-shadow: 0 0 4px #58a6ff44 !important;
    }
    input[type="range"] { accent-color: #58a6ff !important; }
    
    .primary-btn {
        background: linear-gradient(135deg, #238636, #2ea043) !important;
        color: white !important;
        border: none !important;
        border-radius: 6px !important;
        font-weight: bold !important;
        padding: 10px 24px !important;
    }
    .primary-btn:hover {
        background: linear-gradient(135deg, #2ea043, #3fb950) !important;
        transform: translateY(-1px) !important;
    }
    .stop-btn {
        background: linear-gradient(135deg, #da3633, #f85149) !important;
        color: white !important;
        border: none !important;
        border-radius: 6px !important;
        font-weight: bold !important;
    }
    .tabs > .tab-nav {
        gap: 6px !important;
        margin-bottom: 16px !important;
    }
    .tabs > .tab-nav > button {
        background: #161b22 !important;
        color: #8b949e !important;
        border: 1px solid #30363d !important;
        border-radius: 8px 8px 0 0 !important;
        padding: 10px 20px !important;
        font-size: 14px !important;
        font-weight: 500 !important;
    }
    .tabs > .tab-nav > button.selected {
        background: #0d1117 !important;
        color: #58a6ff !important;
        font-weight: 700 !important;
        border-bottom-color: #0d1117 !important;
    }
    .tabitem, .tabs > div > div {
        padding-top: 4px !important;
    }
    ::-webkit-scrollbar { width: 6px; }
    ::-webkit-scrollbar-track { background: #161b22; }
    ::-webkit-scrollbar-thumb { background: #30363d; border-radius: 3px; }
    """

    with gr.Blocks(title="LoRA 训练工具") as app:
        # 状态
        training_state = gr.State("idle")  # idle / running / stopped

        gr.HTML("""
        <div style='text-align:center; padding:12px 0 8px;'>
            <h1 style='font-size:26px; background:linear-gradient(135deg,#58a6ff,#3fb950); -webkit-background-clip:text; -webkit-text-fill-color:transparent; margin:0;'>
                LoRA 模型训练工具
            </h1>
            <p style='color:#8b949e; font-size:13px; margin-top:6px;'>基于 Diffusers + PEFT | 支持 SD1.5 / SDXL</p>
        </div>
        """)

        config_summary_html = gr.HTML(
            value="""
            <div class="config-summary-bar">
                <div class="config-summary-title">当前配置摘要</div>
                <div class="config-summary-grid">
                    <div class="config-summary-item"><span class="config-label">底模</span><span class="config-value">未选择</span></div>
                    <div class="config-summary-item"><span class="config-label">分辨率</span><span class="config-value">512 px</span></div>
                    <div class="config-summary-item"><span class="config-label">批次</span><span class="config-value">1 × 4（等效 4）</span></div>
                    <div class="config-summary-item"><span class="config-label">输出目录</span><span class="config-value config-value-mono">outputs/lora</span></div>
                </div>
            </div>
            """
        )

        with gr.Tabs():
            # ============================================================
            # 标签页 1：数据集准备
            # ============================================================
            with gr.TabItem("数据"):
                gr.HTML('<div class="section-title">数据集准备</div>')

                gr.HTML("""
                <div class="tip-box">
                💡 <b>提示：</b>训练数据质量直接决定 LoRA 效果。<br>
                建议 10-50 张高质量图片，背景干净、主体清晰、角度多样。<br>
                图片会自动裁剪为正方形并缩放到训练分辨率。
                </div>
                """)

                with gr.Row():
                    with gr.Column(scale=2):
                        dataset_dir = gr.Textbox(
                            label="📂 训练图片目录",
                            value="datasets/images",
                            placeholder="将训练图片放入此目录",
                            info="支持 PNG / JPG / WebP / BMP 格式",
                        )
                    with gr.Column(scale=1):
                        scan_dataset_btn = gr.Button("🔍 扫描数据集", variant="secondary")
                        dataset_info = gr.Markdown("")

                # 自动打标
                with gr.Accordion("🏷️ 自动打标（WD14 Tagger）", open=True):
                    gr.HTML("""
                    <div class="tip-box">
                    💡 <b>关于打标：</b>WD14 会自动识别图片内容生成标签（如 "1girl, solo, long hair..."）。<br>
                    标签将保存为与图片同名的 .txt 文件。你也可以手动编辑这些标注文件。<br>
                    首次使用会自动下载约 2GB 的标签模型。
                    </div>
                    """)

                    with gr.Row():
                        caption_prefix = gr.Textbox(
                            label="标签前缀（触发词）",
                            placeholder="例如: my_character, ohwx",
                            value="",
                            info="所有标签前自动添加此内容，用作 LoRA 触发词",
                            scale=2,
                        )
                        caption_undesired = gr.Textbox(
                            label="排除标签",
                            placeholder="例如: monochrome, greyscale",
                            value="",
                            info="不希望出现的标签，逗号分隔",
                            scale=2,
                        )

                    with gr.Row():
                        caption_threshold = gr.Slider(
                            label="标签置信度阈值",
                            minimum=0.1,
                            maximum=0.9,
                            value=0.35,
                            step=0.05,
                            info="越低标签越多（可能不准确），越高标签越少（更精准）",
                        )
                        caption_btn = gr.Button("🏷️ 开始自动打标", variant="primary", elem_classes=["primary-btn"])

                    caption_progress = gr.HTML("")
                    caption_result = gr.Markdown("")

                # 数据集配置
                with gr.Accordion("⚙️ 数据集高级设置", open=False):
                    with gr.Row():
                        image_size_slider = gr.Slider(
                            label="训练分辨率",
                            minimum=256,
                            maximum=1024,
                            value=512,
                            step=64,
                            info="SD1.5 推荐 512，SDXL 推荐 1024",
                        )
                        center_crop_check = gr.Checkbox(
                            label="中心裁剪（推荐）",
                            value=True,
                            info="将图片裁剪为正方形再缩放",
                        )
                    flip_aug_check = gr.Checkbox(
                        label="水平翻转增强",
                        value=False,
                        info="50%概率水平翻转，增加数据多样性",
                    )

            # ============================================================
            # 标签页 2：训练配置
            # ============================================================
            with gr.TabItem("训练"):
                gr.HTML('<div class="section-title">训练参数配置</div>')

                # 模型选择
                with gr.Group(elem_classes=["panel-box"]):
                    gr.Markdown("### 🎯 底模选择")
                    gr.HTML("""
                    <div class="tip-box">
                    💡 <b>支持的模型类型：</b><br>
                    • <b>SD1.5/SD2.x：</b>UNet架构，4 latent通道，适合人物/风格训练<br>
                    • <b>SDXL：</b>双CLIP编码器，更高质量，需要更多显存<br>
                    • <b>Flux：</b>DiT架构，16 latent通道，支持512 token长文本<br>
                    • <b>SD3：</b>三编码器(Clip+OpenClip+T5)，最强文本理解<br>
                    • <b>Z-Image：</b>S3-DiT架构，国产大模型，自动检测配置<br>
                    • <b>Qwen：</b>基于Qwen2的图像生成模型<br>
                    <br>🔍 建议选择 "auto" 让系统自动检测模型类型和配置
                    </div>
                    """)
                    
                    with gr.Row():
                        model_dir_input = gr.Textbox(
                            label="底模目录",
                            value="models/checkpoints",
                            info="存放 .safetensors 或 Diffusers 格式模型的目录",
                            scale=3,
                        )
                        scan_models_btn = gr.Button("🔍 扫描模型", scale=1)

                    model_list_dropdown = gr.Dropdown(
                        label="选择底模",
                        choices=[],
                        value=None,
                        interactive=True,
                    )
                    model_type_dropdown = gr.Dropdown(
                        label="模型类型",
                        choices=["auto", "sd1", "sd2", "sdxl", "zimage", "qwen", "flux", "sd3"],
                        value="auto",
                        info="auto=从模型文件自动检测（推荐）| 手动指定用于特殊情况",
                        interactive=True,
                    )
                    model_info_text = gr.Markdown("")

                # LoRA 参数
                with gr.Group(elem_classes=["panel-box"]):
                    gr.Markdown("### 🧩 LoRA 参数")
                    gr.HTML("""
                    <div class="tip-box">
                    💡 <b>LoRA 参数详解：</b><br>
                    • <b>Rank (秩)</b>：控制LoRA的拟合能力。数值越大，学习能力越强，但文件也越大。<br>
                      &nbsp;&nbsp;- 人物角色：推荐 16-32<br>
                      &nbsp;&nbsp;- 画风风格：推荐 32-64<br>
                      &nbsp;&nbsp;- 物体/服装：推荐 8-16<br>
                      &nbsp;&nbsp;- 快速测试：推荐 4-8<br>
                    • <b>Alpha</b>：LoRA的缩放系数。通常等于Rank，越小LoRA影响越温和。<br>
                      &nbsp;&nbsp;- Alpha = Rank：标准配置<br>
                      &nbsp;&nbsp;- Alpha < Rank：更保守的训练<br>
                      &nbsp;&nbsp;- Alpha > Rank：更强的影响（不推荐）<br>
                    • <b>Dropout</b>：防止过拟合的正则化手段。数据量少时建议开启。<br>
                      &nbsp;&nbsp;- 0.0：无dropout（数据充足时）<br>
                      &nbsp;&nbsp;- 0.05-0.1：轻度dropout（推荐）<br>
                      &nbsp;&nbsp;- 0.1-0.2：中度dropout（数据很少时）<br>
                    • <b>文本编码器训练</b>：让LoRA也能学习提示词理解，提升效果但增加显存占用。
                    </div>
                    """)

                    with gr.Row():
                        lora_rank = gr.Slider(
                            label="LoRA Rank（秩）",
                            minimum=1,
                            maximum=128,
                            value=16,
                            step=1,
                            info="推荐值：人物16-32 | 风格32-64 | 物体8-16 | 测试4-8",
                        )
                        lora_alpha = gr.Slider(
                            label="LoRA Alpha",
                            minimum=1,
                            maximum=128,
                            value=16,
                            step=1,
                            info="通常等于Rank，越小影响越温和",
                        )
                        lora_dropout = gr.Slider(
                            label="LoRA Dropout",
                            minimum=0.0,
                            maximum=0.5,
                            value=0.0,
                            step=0.05,
                            info="防过拟合：0(无) | 0.05-0.1(轻度) | 0.1-0.2(中度)",
                        )
                    train_text_encoder_check = gr.Checkbox(
                        label="同时训练 Text Encoder（推荐开启）",
                        value=True,
                        info="让LoRA学习提示词理解，提升效果但增加约20%显存占用",
                    )

                # 训练超参数
                with gr.Group(elem_classes=["panel-box"]):
                    gr.Markdown("### 📊 训练超参数")
                    gr.HTML("""
                    <div class="tip-box">
                    💡 <b>训练参数调优指南：</b><br>
                    • <b>学习率</b>：控制训练速度。太高会不稳定，太低训练慢。<br>
                      &nbsp;&nbsp;- UNet (SD1.5/SDXL)：推荐 1e-4 ~ 5e-4<br>
                      &nbsp;&nbsp;- DiT (Flux/SD3)：推荐 5e-5 ~ 2e-4<br>
                    • <b>批次大小 × 梯度累积</b>：等效batch size。越大越稳定但需要更多显存。<br>
                      &nbsp;&nbsp;- 8GB显存：batch=1, accum=4 (等效4)<br>
                      &nbsp;&nbsp;- 12GB显存：batch=2, accum=4 (等效8)<br>
                      &nbsp;&nbsp;- 24GB显存：batch=4, accum=4 (等效16)<br>
                    • <b>训练步数</b>：决定训练时长。太少欠拟合，太多过拟合。<br>
                      &nbsp;&nbsp;- 快速测试：200-400步<br>
                      &nbsp;&nbsp;- 标准训练：800-1500步<br>
                      &nbsp;&nbsp;- 精细训练：2000-3000步<br>
                    • <b>混合精度</b>：fp16省显存且速度快，bf16更稳定但需要30系以上N卡。
                    </div>
                    """)

                    with gr.Row():
                        learning_rate = gr.Number(
                            label="学习率 (Learning Rate)",
                            value=0.0001,
                            precision=6,
                            info="UNet: 1e-4~5e-4 | DiT: 5e-5~2e-4",
                        )
                        lr_scheduler = gr.Dropdown(
                            label="学习率调度器 (LR Scheduler)",
                            choices=["cosine", "linear", "constant"],
                            value="cosine",
                            info="cosine=余弦退火(推荐) | linear=线性衰减 | constant=恒定",
                        )
                        lr_warmup = gr.Number(
                            label="预热步数 (Warmup Steps)",
                            value=0,
                            precision=0,
                            info="前N步逐步增大LR，防止初期不稳定。推荐总步数的5-10%",
                        )

                    with gr.Row():
                        batch_size = gr.Slider(
                            label="批次大小 (Batch Size)",
                            minimum=1,
                            maximum=8,
                            value=1,
                            step=1,
                            info="单次处理的图片数。显存不足时设为1",
                        )
                        grad_accum = gr.Slider(
                            label="梯度累积 (Gradient Accumulation)",
                            minimum=1,
                            maximum=16,
                            value=4,
                            step=1,
                            info="累积N次梯度再更新。等效batch = batch_size × accum",
                        )

                    with gr.Row():
                        max_steps = gr.Number(
                            label="最大训练步数 (Max Steps, 0=使用Epochs)",
                            value=1000,
                            precision=0,
                            info="测试200-400 | 标准800-1500 | 精细2000-3000",
                        )
                        num_epochs = gr.Slider(
                            label="训练轮数 (Epochs)",
                            minimum=1,
                            maximum=200,
                            value=10,
                            step=1,
                            info="每轮遍历全部数据。max_steps=0时生效",
                        )

                    with gr.Row():
                        mixed_precision = gr.Dropdown(
                            label="混合精度 (Mixed Precision)",
                            choices=["no", "fp16", "bf16"],
                            value="fp16",
                            info="fp16=通用(推荐) | bf16=更稳定(需30系+) | no=无(慢)",
                        )
                        optimizer_type = gr.Dropdown(
                            label="优化器 (Optimizer)",
                            choices=["adamw8bit", "adamw", "sgd"],
                            value="adamw8bit",
                            info="8bit=省显存(推荐) | adamw=标准 | sgd=简单",
                        )

                    gradient_checkpoint = gr.Checkbox(
                        label="梯度检查点 (Gradient Checkpointing)",
                        value=True,
                        info="用时间换显存，可节省约40%显存，训练速度略慢10-20%",
                    )

                # 保存与验证
                with gr.Group(elem_classes=["panel-box"]):
                    gr.Markdown("### 💾 保存与验证")
                    gr.HTML("""
                    <div class="tip-box">
                    💡 <b>保存策略说明：</b><br>
                    • <b>每N步保存</b>：定期保存检查点，方便中断后继续训练或选择最佳模型。<br>
                    • <b>最多保留检查点</b>：自动删除旧检查点，避免磁盘空间不足。<br>
                    • <b>验证提示词</b>：训练中定期生成图片，直观观察训练效果。<br>
                      &nbsp;&nbsp;- 建议填写包含触发词的提示词<br>
                      &nbsp;&nbsp;- 留空则不生成验证图片（节省时间）<br>
                    • <b>验证间隔</b>：每隔N步生成一次验证图片。太频繁会拖慢训练。
                    </div>
                    """)

                    with gr.Row():
                        output_dir_input = gr.Textbox(
                            label="输出目录 (Output Directory)",
                            value="outputs/lora",
                            info="LoRA模型保存位置，训练完成后可直接用于推理",
                            scale=2,
                        )
                        output_name_input = gr.Textbox(
                            label="LoRA 名称 (Model Name)",
                            value="my_lora",
                            info="输出文件前缀，最终保存为 {name}_step{N}/ 或 {name}/",
                            scale=1,
                        )

                    with gr.Row():
                        save_steps = gr.Number(
                            label="每N步保存 (Save Every N Steps)",
                            value=200,
                            precision=0,
                            info="推荐值为总步数的10-20%，如1000步设为100-200",
                        )
                        save_limit = gr.Number(
                            label="最多保留检查点 (Max Checkpoints)",
                            value=5,
                            precision=0,
                            info="超出后自动删除最旧的检查点，0=不限制",
                        )

                    with gr.Row():
                        val_prompt = gr.Textbox(
                            label="验证提示词 (Validation Prompt, 留空不验证)",
                            placeholder="例如: 1girl, your_trigger_word, smiling, high quality",
                            value="",
                            info="训练中定期用此提示词生成图片，直观查看效果",
                            scale=2,
                        )
                        val_steps = gr.Number(
                            label="验证间隔 (Validation Every N Steps)",
                            value=200,
                            precision=0,
                            info="与save_steps保持一致即可，太频繁会拖慢训练",
                            scale=1,
                        )

            # ============================================================
            # 标签页 3：训练控制
            # ============================================================
            with gr.TabItem("运行"):
                gr.HTML('<div class="section-title">训练控制台</div>')

                readiness_html = gr.HTML(
                    value="""
                    <div class="readiness-checklist">
                        <div class="readiness-title">训练前检查</div>
                        <div class="checklist-items">
                            <div class="checklist-item pending"><span class="checklist-mark">○</span>数据就绪（目录存在、有图片且已标注）</div>
                            <div class="checklist-item pending"><span class="checklist-mark">○</span>参数已填写（底模与输出目录）</div>
                            <div class="checklist-item blocked"><span class="checklist-mark">!</span>暂不可开始</div>
                        </div>
                    </div>
                    """
                )

                # 训练按钮
                with gr.Row():
                    start_train_btn = gr.Button(
                        "开始训练",
                        variant="primary",
                        scale=3,
                        elem_classes=["primary-btn"],
                        interactive=False,
                    )
                    stop_train_btn = gr.Button(
                        "停止训练",
                        variant="stop",
                        scale=1,
                        elem_classes=["stop-btn"],
                        visible=True,
                    )

                # 实时状态
                with gr.Group(elem_classes=["panel-box"]):
                    gr.Markdown("### 训练进度")
                    training_progress_html = gr.HTML(
                        '<div class="progress-card"><div class="progress-header"><span class="progress-status" style="color:#8b949e;">等待开始训练</span><span class="progress-pct">0%</span></div><div class="progress-track"><div class="progress-fill" style="width:0%;"></div></div></div>'
                    )
                    training_error_html = gr.HTML(value="")
                    training_log = gr.Textbox(
                        label="训练日志",
                        lines=12,
                        max_lines=20,
                        interactive=False,
                        autoscroll=True,
                    )

                # 训练结果
                with gr.Group(elem_classes=["panel-box"]):
                    gr.Markdown("### 📦 输出结果")
                    train_result = gr.Markdown("")

                    # 验证图预览
                    val_gallery = gr.Gallery(
                        label="验证图片",
                        columns=3,
                        height=200,
                        object_fit="contain",
                    )

            # ============================================================
            # 标签页 4：使用说明
            # ============================================================
            with gr.TabItem("说明"):
                gr.HTML("""
                <div style="padding:10px;">
                <div class="section-title">📖 LoRA 训练完整指南</div>

                <h3 style="color:#58a6ff;">🔄 训练流程</h3>
                <ol>
                    <li><b>准备数据：</b>收集 10-50 张高质量训练图片，放入 <code>datasets/images/</code> 目录</li>
                    <li><b>自动打标：</b>使用 WD14 Tagger 自动生成标签，也可手动编辑 .txt 标注文件</li>
                    <li><b>配置参数：</b>设置 LoRA Rank、学习率、训练步数等</li>
                    <li><b>开始训练：</b>点击开始训练，等待完成</li>
                    <li><b>使用 LoRA：</b>将输出的 .safetensors 文件放入图片生成工具的 loras/ 目录</li>
                </ol>

                <h3 style="color:#58a6ff;">💡 参数调优建议</h3>
                <table style="width:100%; border-collapse:collapse; font-size:13px;">
                    <tr style="background:#161b22;">
                        <th style="padding:8px; text-align:left; border:1px solid #30363d;">场景</th>
                        <th style="padding:8px; text-align:left; border:1px solid #30363d;">推荐参数</th>
                    </tr>
                    <tr>
                        <td style="padding:8px; border:1px solid #30363d;">人物角色</td>
                        <td style="padding:8px; border:1px solid #30363d;">Rank=16, LR=1e-4, Steps=800-1500, 20-30张图</td>
                    </tr>
                    <tr style="background:#161b22;">
                        <td style="padding:8px; border:1px solid #30363d;">画风风格</td>
                        <td style="padding:8px; border:1px solid #30363d;">Rank=32, LR=5e-5, Steps=1000-2000, 30-50张图</td>
                    </tr>
                    <tr>
                        <td style="padding:8px; border:1px solid #30363d;">物体/服装</td>
                        <td style="padding:8px; border:1px solid #30363d;">Rank=8, LR=1e-4, Steps=500-800, 10-20张图</td>
                    </tr>
                    <tr style="background:#161b22;">
                        <td style="padding:8px; border:1px solid #30363d;">快速测试</td>
                        <td style="padding:8px; border:1px solid #30363d;">Rank=4, LR=2e-4, Steps=200-400, 5-10张图</td>
                    </tr>
                </table>

                <h3 style="color:#58a6ff;">⚠️ 常见问题</h3>
                <ul>
                    <li><b>显存不足：</b>降低分辨率(256)、batch_size=1、开启梯度检查点</li>
                    <li><b>训练效果差：</b>检查数据质量、增加训练步数、提高 Rank</li>
                    <li><b>过拟合：</b>减少训练步数、降低 Rank、增加 Dropout</li>
                    <li><b>图片模糊：</b>确保训练分辨率足够、图片本身清晰</li>
                </ul>
                </div>
                """)

        # 底部状态
        gr.HTML("""
        <div style="text-align:center; color:#484f58; font-size:11px; padding:10px; margin-top:10px; border-top:1px solid #30363d;">
            LoRA Training Tool | Powered by Diffusers + PEFT | 训练完成后用图片生成工具加载 LoRA 使用
        </div>
        """)

        # ============================================================
        # 绑定事件（Gradio 6.0 要求事件绑定必须在 Blocks 上下文内）
        # ============================================================
        if handlers is not None:
            ui_state_inputs = [
                dataset_dir,
                model_list_dropdown,
                image_size_slider,
                batch_size,
                grad_accum,
                output_dir_input,
                training_state,
            ]
            ui_state_outputs = [
                config_summary_html,
                readiness_html,
                start_train_btn,
            ]

            def _refresh_ui_state(*args):
                return handlers["on_refresh_ui_state"](*args)

            for component in ui_state_inputs:
                component.change(
                    fn=_refresh_ui_state,
                    inputs=ui_state_inputs,
                    outputs=ui_state_outputs,
                )

            training_state.change(
                fn=_refresh_ui_state,
                inputs=ui_state_inputs,
                outputs=ui_state_outputs,
            )

            scan_dataset_btn.click(
                fn=handlers["on_scan_dataset"],
                inputs=[dataset_dir],
                outputs=[dataset_info],
            ).then(
                fn=_refresh_ui_state,
                inputs=ui_state_inputs,
                outputs=ui_state_outputs,
            )

            caption_btn.click(
                fn=handlers["on_caption_images"],
                inputs=[dataset_dir, caption_prefix, caption_undesired, caption_threshold],
                outputs=[caption_progress, caption_result],
            ).then(
                fn=_refresh_ui_state,
                inputs=ui_state_inputs,
                outputs=ui_state_outputs,
            )

            scan_models_btn.click(
                fn=handlers["on_scan_models"],
                inputs=[model_dir_input],
                outputs=[model_list_dropdown, model_info_text],
            ).then(
                fn=_refresh_ui_state,
                inputs=ui_state_inputs,
                outputs=ui_state_outputs,
            )

            start_train_btn.click(
                fn=handlers["on_start_training"],
                inputs=[
                    dataset_dir,
                    image_size_slider,
                    center_crop_check,
                    flip_aug_check,
                    model_dir_input,
                    model_list_dropdown,
                    model_type_dropdown,
                    lora_rank,
                    lora_alpha,
                    lora_dropout,
                    train_text_encoder_check,
                    learning_rate,
                    lr_scheduler,
                    lr_warmup,
                    batch_size,
                    grad_accum,
                    max_steps,
                    num_epochs,
                    mixed_precision,
                    optimizer_type,
                    gradient_checkpoint,
                    output_dir_input,
                    output_name_input,
                    save_steps,
                    save_limit,
                    val_prompt,
                    val_steps,
                ],
                outputs=[
                    training_progress_html,
                    training_error_html,
                    training_log,
                    val_gallery,
                    train_result,
                    training_state,
                ],
            )

            stop_train_btn.click(
                fn=handlers["on_stop_training"],
                outputs=[training_progress_html, training_log],
            )

            def _on_app_load():
                dataset_msg = handlers["on_scan_dataset"]("datasets/images")
                summary, checklist, btn = handlers["on_refresh_ui_state"](
                    "datasets/images",
                    None,
                    512,
                    1,
                    4,
                    "outputs/lora",
                    "idle",
                )
                return dataset_msg, summary, checklist, btn

            app.load(
                fn=_on_app_load,
                outputs=[dataset_info, config_summary_html, readiness_html, start_train_btn],
            )

    # ============================================================
    # 存储组件引用
    # ============================================================
    app._components = {
        "training_state": training_state,
        "config_summary_html": config_summary_html,
        "readiness_html": readiness_html,
        # 数据集
        "dataset_dir": dataset_dir,
        "scan_dataset_btn": scan_dataset_btn,
        "dataset_info": dataset_info,
        "caption_prefix": caption_prefix,
        "caption_undesired": caption_undesired,
        "caption_threshold": caption_threshold,
        "caption_btn": caption_btn,
        "caption_progress": caption_progress,
        "caption_result": caption_result,
        "image_size_slider": image_size_slider,
        "center_crop_check": center_crop_check,
        "flip_aug_check": flip_aug_check,
        # 训练
        "model_dir_input": model_dir_input,
        "scan_models_btn": scan_models_btn,
        "model_list_dropdown": model_list_dropdown,
        "model_type_dropdown": model_type_dropdown,
        "model_info_text": model_info_text,
        "lora_rank": lora_rank,
        "lora_alpha": lora_alpha,
        "lora_dropout": lora_dropout,
        "train_text_encoder_check": train_text_encoder_check,
        "learning_rate": learning_rate,
        "lr_scheduler": lr_scheduler,
        "lr_warmup": lr_warmup,
        "batch_size": batch_size,
        "grad_accum": grad_accum,
        "max_steps": max_steps,
        "num_epochs": num_epochs,
        "mixed_precision": mixed_precision,
        "optimizer_type": optimizer_type,
        "gradient_checkpoint": gradient_checkpoint,
        "output_dir_input": output_dir_input,
        "output_name_input": output_name_input,
        "save_steps": save_steps,
        "save_limit": save_limit,
        "val_prompt": val_prompt,
        "val_steps": val_steps,
        # 控制
        "start_train_btn": start_train_btn,
        "stop_train_btn": stop_train_btn,
        "training_progress_html": training_progress_html,
        "training_error_html": training_error_html,
        "training_log": training_log,
        "train_result": train_result,
        "val_gallery": val_gallery,
    }
    app._css = css

    return app
