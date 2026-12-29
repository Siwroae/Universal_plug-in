"""
LoRA 训练引擎 - 多架构支持 (UNet / Transformer)
支持: SD1.5 / SD2 / SDXL / Z-Image-Turbo / Qwen / Flux / SD3
"""
from __future__ import annotations

import os
import sys
import math
import logging
from pathlib import Path
from contextlib import nullcontext
from typing import Dict, Optional, Callable, Any, List, Tuple
from datetime import datetime
from dataclasses import dataclass, field

import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader
from PIL import Image

logger = logging.getLogger(__name__)

# ================================================================
# 模型信息数据结构（用于 LoRA 训练）
# ================================================================

@dataclass
class TrainingModelInfo:
    """训练模型元数据 - 影响 LoRA 训练的关键参数"""
    architecture: str = "unknown"           # UNet / DiT / S3-DiT
    backbone_type: str = "unknown"          # UNet2DConditionModel / Transformer2DModel 等
    prediction_type: str = "auto"           # epsilon / v_prediction / flow_matching
    latent_channels: int = 0                # VAE latent 通道数
    
    text_encoders: List[str] = field(default_factory=list)     # 文本编码器类型列表
    tokenizers: List[str] = field(default_factory=list)        # tokenizer 类型列表
    max_token_length: int = 0                 # 最大 token 长度（累加）
    
    lora_targets: List[str] = field(default_factory=list)      # LoRA 可挂载目标
    supports_text_encoder_training: bool = False  # 是否支持文本编码器训练
    
    pipeline_class: str = ""                # Pipeline 类名
    
    def __post_init__(self):
        """初始化后处理"""
        if not self.lora_targets:
            # 根据架构设置默认 LoRA 目标
            if self.architecture == "UNet":
                self.lora_targets = ["UNet"]
            elif self.architecture in ("DiT", "S3-DiT"):
                self.lora_targets = ["Transformer"]
        
        if not self.supports_text_encoder_training:
            self.supports_text_encoder_training = len(self.text_encoders) > 0


class LoraTrainer:
    """LoRA 训练器 - 多模型架构支持"""

    def __init__(self, config: Dict, progress_callback: Optional[Callable] = None):
        self.config = config
        self.progress_callback = progress_callback
        self.device = "cuda" if torch.cuda.is_available() else "cpu"

        # 模型组件
        self.pipeline = None
        self.backbone = None          # UNet 或 Transformer
        self.text_encoder = None      # 主文本编码器
        self.text_encoder_2 = None    # 第二文本编码器 (SDXL, SD3)
        self.text_encoder_3 = None    # 第三文本编码器 (SD3)
        self.tokenizer = None         # 主 tokenizer
        self.tokenizer_2 = None       # 第二 tokenizer (SDXL, SD3)
        self.tokenizer_3 = None       # 第三 tokenizer (SD3)
        self.vae = None
        self.noise_scheduler = None

        # 模型信息（自动探测）
        self.model_info = TrainingModelInfo()
        
        # 训练状态
        self.optimizer = None
        self.lr_scheduler = None
        self.current_step = 0
        self._stop_requested = False

    def request_stop(self):
        self._stop_requested = True

    # ================================================================
    # 模型结构自动探测（核心）
    # ================================================================
    
    def _auto_detect_model_structure(self):
        """
        自动探测模型结构，生成 TrainingModelInfo
        
        探测优先级：
        1. model_index.json / config.json
        2. 组件类型检测 (unet/transformer, text_encoder 数量)
        3. scheduler.config.prediction_type
        4. vae.config.latent_channels
        5. tokenizer.model_max_length
        """
        logger.info("="*60)
        logger.info("开始自动探测模型结构...")
        logger.info("="*60)
        
        info = TrainingModelInfo()
        
        # 1. 探测 Pipeline 类
        if self.pipeline is not None:
            info.pipeline_class = type(self.pipeline).__name__
            logger.info(f"Pipeline: {info.pipeline_class}")
        
        # 2. 探测 Backbone 架构
        self._detect_backbone_architecture(info)
        
        # 3. 探测文本编码器
        self._detect_text_encoders(info)
        
        # 4. 探测 prediction_type
        self._detect_prediction_type(info)
        
        # 5. 探测 latent_channels
        self._detect_latent_channels(info)
        
        # 6. 探测 token length
        self._detect_token_lengths(info)
        
        # 7. 设置 LoRA 目标
        self._setup_lora_targets(info)
        
        self.model_info = info
        
        logger.info("="*60)
        logger.info(f"模型结构探测完成:")
        logger.info(f"  架构: {info.architecture}")
        logger.info(f"  Backbone: {info.backbone_type}")
        logger.info(f"  预测类型: {info.prediction_type}")
        logger.info(f"  Latent通道: {info.latent_channels}")
        logger.info(f"  文本编码器: {len(info.text_encoders)}个 - {info.text_encoders}")
        logger.info(f"  Token长度: {info.max_token_length}")
        logger.info(f"  LoRA目标: {info.lora_targets}")
        logger.info("="*60)
    
    def _detect_backbone_architecture(self, info: TrainingModelInfo):
        """探测 backbone 架构类型"""
        if self.backbone is None:
            logger.warning("Backbone 未加载，无法探测架构")
            return
        
        backbone_class = type(self.backbone).__name__
        info.backbone_type = backbone_class
        
        # 根据类名判断架构
        if "UNet" in backbone_class:
            info.architecture = "UNet"
            logger.info(f"检测到 UNet 架构: {backbone_class}")
        elif "Transformer" in backbone_class or "DiT" in backbone_class:
            # 进一步区分 DiT 类型
            if "SD3" in backbone_class:
                info.architecture = "DiT"
                logger.info(f"检测到 SD3 DiT 架构: {backbone_class}")
            elif "Flux" in backbone_class:
                info.architecture = "DiT"
                logger.info(f"检测到 Flux DiT 架构: {backbone_class}")
            else:
                info.architecture = "DiT"
                logger.info(f"检测到 DiT 架构: {backbone_class}")
        else:
            info.architecture = "Unknown"
            logger.warning(f"未知架构: {backbone_class}")
    
    def _detect_text_encoders(self, info: TrainingModelInfo):
        """探测文本编码器配置"""
        encoders = []
        tokenizers = []
        
        # 检测 text_encoder
        if self.text_encoder is not None:
            te_class = type(self.text_encoder).__name__
            encoders.append(te_class)
            logger.info(f"Text Encoder 1: {te_class}")
        
        # 检测 text_encoder_2
        if self.text_encoder_2 is not None:
            te2_class = type(self.text_encoder_2).__name__
            encoders.append(te2_class)
            logger.info(f"Text Encoder 2: {te2_class}")
        
        # 检测 text_encoder_3
        if self.text_encoder_3 is not None:
            te3_class = type(self.text_encoder_3).__name__
            encoders.append(te3_class)
            logger.info(f"Text Encoder 3: {te3_class}")
        
        # 检测 tokenizers
        if self.tokenizer is not None:
            tok_class = type(self.tokenizer).__name__
            tokenizers.append(tok_class)
        
        if self.tokenizer_2 is not None:
            tok2_class = type(self.tokenizer_2).__name__
            tokenizers.append(tok2_class)
        
        if self.tokenizer_3 is not None:
            tok3_class = type(self.tokenizer_3).__name__
            tokenizers.append(tok3_class)
        
        info.text_encoders = encoders
        info.tokenizers = tokenizers
        info.supports_text_encoder_training = len(encoders) > 0
    
    def _detect_prediction_type(self, info: TrainingModelInfo):
        """从 scheduler.config 读取 prediction_type"""
        if self.noise_scheduler is not None and hasattr(self.noise_scheduler, 'config'):
            sched_config = self.noise_scheduler.config
            if hasattr(sched_config, 'prediction_type'):
                info.prediction_type = sched_config.prediction_type
                logger.info(f"从 scheduler 读取 prediction_type: {info.prediction_type}")
                return
        
        #  fallback：根据架构推测
        if info.architecture == "UNet":
            info.prediction_type = "epsilon"
        elif info.architecture in ("DiT", "S3-DiT"):
            info.prediction_type = "flow_matching"
        else:
            info.prediction_type = "epsilon"
        
        logger.warning(f"无法读取 scheduler config，使用默认 prediction_type: {info.prediction_type}")
    
    def _detect_latent_channels(self, info: TrainingModelInfo):
        """从 VAE config 读取 latent_channels"""
        if self.vae is not None and hasattr(self.vae, 'config'):
            vae_config = self.vae.config
            if hasattr(vae_config, 'latent_channels'):
                info.latent_channels = vae_config.latent_channels
                logger.info(f"从 VAE 读取 latent_channels: {info.latent_channels}")
                return
        
        # fallback：根据架构推测
        if info.architecture == "UNet":
            info.latent_channels = 4
        elif info.architecture in ("DiT", "S3-DiT"):
            info.latent_channels = 16
        else:
            info.latent_channels = 4
        
        logger.warning(f"无法读取 VAE config，使用默认 latent_channels: {info.latent_channels}")
    
    def _detect_token_lengths(self, info: TrainingModelInfo):
        """检测各个 tokenizer 的最大序列长度并累加"""
        total_length = 0
        
        # 检测 tokenizer
        if self.tokenizer is not None:
            length = getattr(self.tokenizer, 'model_max_length', 
                           getattr(self.tokenizer, 'max_len_single_sentence', 77))
            total_length += length
            logger.info(f"Tokenizer 1 max_length: {length}")
        
        # 检测 tokenizer_2
        if self.tokenizer_2 is not None:
            length = getattr(self.tokenizer_2, 'model_max_length',
                           getattr(self.tokenizer_2, 'max_len_single_sentence', 77))
            total_length += length
            logger.info(f"Tokenizer 2 max_length: {length}")
        
        # 检测 tokenizer_3
        if self.tokenizer_3 is not None:
            length = getattr(self.tokenizer_3, 'model_max_length', 256)
            total_length += length
            logger.info(f"Tokenizer 3 max_length: {length}")
        
        info.max_token_length = total_length if total_length > 0 else 77
        logger.info(f"总 Token 长度: {info.max_token_length}")
    
    def _setup_lora_targets(self, info: TrainingModelInfo):
        """设置 LoRA 可挂载目标"""
        targets = []
        
        # Backbone 总是可以挂载 LoRA
        if info.architecture == "UNet":
            targets.append("UNet")
        elif info.architecture in ("DiT", "S3-DiT"):
            targets.append("Transformer")
        
        # 文本编码器也可以挂载 LoRA
        if info.supports_text_encoder_training:
            for i, te in enumerate(info.text_encoders, 1):
                targets.append(f"TextEncoder{i}")
        
        info.lora_targets = targets
        logger.info(f"LoRA 目标: {targets}")

    # ================================================================
    # 模型类型检测
    # ================================================================

    def _detect_model_type(self, model_path: str) -> str:
        """自动检测模型类型"""
        name_lower = os.path.basename(model_path).lower()

        patterns = [
            (["z-image-turbo", "zimage-turbo", "z_image_turbo"], "zimage"),
            (["z-image-base", "zimage-base", "z_image_base"], "zimage"),
            (["z-image", "zimage", "z_image"], "zimage"),
            (["qwen", "qwenvl", "qwen-image"], "qwen"),
            (["flux", "flux-dev", "flux-schnell"], "flux"),
            (["sd3", "sd_3", "stable-diffusion-3"], "sd3"),
            (["sdxl", "sd_xl", "stable-diffusion-xl"], "sdxl"),
            (["sd2", "sd_2", "stable-diffusion-2", "v2"], "sd2"),
            (["sd1", "sd_1", "stable-diffusion-1", "v1"], "sd1"),
        ]

        # 优先检查 Diffusers 格式的 model_index.json
        model_index = Path(model_path) / "model_index.json"
        if model_index.exists():
            try:
                import json
                with open(model_index) as f:
                    idx = json.load(f)
                class_name = idx.get("_class_name", "").lower()
                pipe_map = {
                    "flux": "flux", "stable_diffusion_3": "sd3",
                    "stable_diffusion_xl": "sdxl", "stable_diffusion": "sd1",
                    "qwenimage": "qwen", "zimage": "zimage",
                }
                for key, val in pipe_map.items():
                    if key in class_name:
                        return val
            except Exception:
                pass

        for keywords, mtype in patterns:
            for kw in keywords:
                if kw in name_lower:
                    return mtype

        # 检查文件内部
        if os.path.isfile(model_path):
            try:
                from safetensors import safe_open
                with safe_open(model_path, framework="pt") as f:
                    keys = list(f.keys())[:50]
                    key_str = " ".join(keys).lower()
                    if "double_blocks" in key_str or "img_in" in key_str:
                        return "flux"
                    if "x_embedder" in key_str:
                        return "sd3" if "y_embedder" in key_str else "sdxl"
            except Exception:
                pass

        return "sd1"

    def _resolve_architecture(self, model_type: str):
        """根据模型类型确定架构参数（仅设置基础架构，具体参数从模型文件动态读取）"""
        # 基础架构映射（latent_channels、max_text_length、prediction_type 都从模型 config 动态读取）
        arch_map = {
            "sd1":   (ARCH_UNET, TE_CLIP),
            "sd2":   (ARCH_UNET, TE_OPENCLIP),  # SD2.x 可能使用 OpenCLIP-H
            "sdxl":  (ARCH_UNET, TE_CLIP_BIGG),
            "zimage":(ARCH_TRANSFORMER, TE_UNKNOWN),  # S3-DiT 架构，编码器待检测
            "sd3":   (ARCH_TRANSFORMER, TE_CLIP_BIGG_T5),
            "flux":  (ARCH_TRANSFORMER, TE_CLIP_T5),
            "qwen":  (ARCH_TRANSFORMER, TE_QWEN2),
        }
        
        if model_type in arch_map:
            self.arch_type, self.te_type = arch_map[model_type]
        else:
            self.arch_type, self.te_type = ARCH_UNET, TE_CLIP
        
        # 这些值将在 _detect_model_config() 中从模型文件动态读取
        self.latent_channels = None  # 待检测
        self.max_text_length = None  # 待检测
        self.prediction_type = PREDICTION_AUTO  # 从 scheduler.config 读取
        
        logger.info(f"基础架构: {self.arch_type}, 编码器类型: {self.te_type}")

    # ================================================================
    # 模型加载
    # ================================================================

    def _load_base_model(self, checkpoint_path: str, model_type: str):
        """加载底模 - 支持多种架构"""
        logger.info(f"加载底模: {checkpoint_path} (类型: {model_type})")

        self.model_type = model_type
        self._resolve_architecture(model_type)

        is_file = os.path.isfile(checkpoint_path)

        # 根据模型类型选择 Pipeline
        if model_type == "sdxl":
            self._load_as_sdxl(checkpoint_path, is_file)
        elif model_type == "zimage":
            self._load_as_zimage(checkpoint_path, is_file)
        elif model_type == "qwen":
            self._load_as_qwen(checkpoint_path, is_file)
        elif model_type == "flux":
            self._load_as_flux(checkpoint_path, is_file)
        elif model_type == "sd3":
            self._load_as_sd3(checkpoint_path, is_file)
        else:
            self._load_as_sd(checkpoint_path, is_file)

        self._extract_components()

    def _load_as_sd(self, path: str, is_file: bool):
        """加载 SD1.5 / SD2 模型"""
        from diffusers import StableDiffusionPipeline
        load_kwargs = {"torch_dtype": self._get_dtype(), "safety_checker": None}
        self.pipeline = (
            StableDiffusionPipeline.from_single_file(path, **load_kwargs) if is_file
            else StableDiffusionPipeline.from_pretrained(path, **load_kwargs)
        )

    def _load_as_sdxl(self, path: str, is_file: bool):
        """加载 SDXL 模型"""
        from diffusers import StableDiffusionXLPipeline
        load_kwargs = {"torch_dtype": self._get_dtype(), "safety_checker": None}
        self.pipeline = (
            StableDiffusionXLPipeline.from_single_file(path, **load_kwargs) if is_file
            else StableDiffusionXLPipeline.from_pretrained(path, **load_kwargs)
        )

    def _load_as_zimage(self, path: str, is_file: bool):
        """加载 Z-Image 模型（S3-DiT 架构）"""
        logger.info("加载 Z-Image 模型 (S3-DiT 架构)...")
        load_kwargs = {"torch_dtype": self._get_dtype()}

        try:
            # Z-Image 是 Transformer 架构，使用 DiffusionPipeline 通用加载
            from diffusers import DiffusionPipeline
            self.pipeline = DiffusionPipeline.from_pretrained(path, **load_kwargs)
            logger.info("Z-Image 模型加载成功")
        except Exception as e:
            logger.warning(f"DiffusionPipeline 加载失败: {e}，尝试 Flux 管线...")
            try:
                # 如果失败，尝试按 Flux 方式加载（同为 Transformer）
                self._load_as_flux(path, is_file)
            except Exception as e2:
                raise RuntimeError(f"Z-Image 模型加载失败: {e2}")

    def _load_as_qwen(self, path: str, is_file: bool):
        """加载 Qwen 图像模型"""
        logger.info("加载 Qwen 图像模型...")
        load_kwargs = {"torch_dtype": self._get_dtype()}

        try:
            # 尝试 QwenImagePipeline
            from diffusers import DiffusionPipeline
            self.pipeline = DiffusionPipeline.from_pretrained(path, **load_kwargs)
            logger.info("Qwen 模型加载成功")
        except Exception as e:
            logger.warning(f"DiffusionPipeline 加载失败: {e}，尝试 Flux 管线...")
            try:
                self._load_as_flux(path, is_file)
                self.te_type = TE_QWEN2  # 覆盖编码器类型
            except Exception as e2:
                raise RuntimeError(f"Qwen 模型加载失败: {e2}")

    def _load_as_flux(self, path: str, is_file: bool):
        """加载 Flux 模型"""
        from diffusers import FluxPipeline
        load_kwargs = {"torch_dtype": self._get_dtype()}
        self.pipeline = (
            FluxPipeline.from_single_file(path, **load_kwargs) if is_file
            else FluxPipeline.from_pretrained(path, **load_kwargs)
        )

    def _load_as_sd3(self, path: str, is_file: bool):
        """加载 SD3 模型"""
        from diffusers import StableDiffusion3Pipeline
        load_kwargs = {"torch_dtype": self._get_dtype()}
        self.pipeline = (
            StableDiffusion3Pipeline.from_single_file(path, **load_kwargs) if is_file
            else StableDiffusion3Pipeline.from_pretrained(path, **load_kwargs)
        )

    def _get_dtype(self):
        return torch.float16 if self.device == "cuda" else torch.float32

    def _detect_model_config(self):
        """从模型文件中动态读取配置参数（latent_channels、token_length、prediction_type）"""
        logger.info("检测模型配置参数...")
        
        # 1. 从 scheduler 读取 prediction_type
        if self.noise_scheduler is not None and hasattr(self.noise_scheduler, 'config'):
            sched_config = self.noise_scheduler.config
            if hasattr(sched_config, 'prediction_type'):
                self.prediction_type = sched_config.prediction_type
                logger.info(f"从 scheduler 读取 prediction_type: {self.prediction_type}")
            else:
                # 默认值
                if self.arch_type == ARCH_TRANSFORMER:
                    self.prediction_type = "flow_matching"
                else:
                    self.prediction_type = "epsilon"
                logger.info(f"scheduler 无 prediction_type，使用默认: {self.prediction_type}")
        else:
            # 根据架构类型推测
            if self.arch_type == ARCH_TRANSFORMER:
                self.prediction_type = "flow_matching"
            else:
                self.prediction_type = "epsilon"
            logger.warning(f"无法读取 scheduler config，使用默认 prediction_type: {self.prediction_type}")
        
        # 2. 从 VAE 读取 latent_channels
        if self.vae is not None and hasattr(self.vae, 'config'):
            vae_config = self.vae.config
            if hasattr(vae_config, 'latent_channels'):
                self.latent_channels = vae_config.latent_channels
                logger.info(f"从 VAE 读取 latent_channels: {self.latent_channels}")
            else:
                # 根据架构类型推测
                self.latent_channels = 16 if self.arch_type == ARCH_TRANSFORMER else 4
                logger.warning(f"VAE 无 latent_channels，使用默认: {self.latent_channels}")
        else:
            # 根据架构类型推测
            self.latent_channels = 16 if self.arch_type == ARCH_TRANSFORMER else 4
            logger.warning(f"无法读取 VAE config，使用默认 latent_channels: {self.latent_channels}")
        
        # 3. 从 tokenizer 读取 max_text_length
        self._detect_tokenizer_lengths()
        
        logger.info(f"模型配置: latent={self.latent_channels}ch, "
                     f"token_len={self.max_text_length}, pred_type={self.prediction_type}")
    
    def _detect_tokenizer_lengths(self):
        """检测各个 tokenizer 的最大序列长度"""
        token_lengths = {}
        
        # 检测 tokenizer (CLIP-L / OpenCLIP)
        if self.tokenizer is not None:
            if hasattr(self.tokenizer, 'model_max_length'):
                token_lengths['tokenizer'] = self.tokenizer.model_max_length
            elif hasattr(self.tokenizer, 'max_len_single_sentence'):
                token_lengths['tokenizer'] = self.tokenizer.max_len_single_sentence
            else:
                token_lengths['tokenizer'] = 77  # CLIP 默认
        
        # 检测 tokenizer_2 (OpenCLIP-bigG / T5)
        if self.tokenizer_2 is not None:
            if hasattr(self.tokenizer_2, 'model_max_length'):
                token_lengths['tokenizer_2'] = self.tokenizer_2.model_max_length
            elif hasattr(self.tokenizer_2, 'max_len_single_sentence'):
                token_lengths['tokenizer_2'] = self.tokenizer_2.max_len_single_sentence
            else:
                # T5 默认 256，但 Flux 可能用 512
                if self.te_type in (TE_CLIP_T5, TE_CLIP_BIGG_T5):
                    token_lengths['tokenizer_2'] = 512  # T5-XXL for Flux/SD3
                else:
                    token_lengths['tokenizer_2'] = 77
        
        # 检测 tokenizer_3 (T5-XXL for SD3)
        if self.tokenizer_3 is not None:
            if hasattr(self.tokenizer_3, 'model_max_length'):
                token_lengths['tokenizer_3'] = self.tokenizer_3.model_max_length
            else:
                token_lengths['tokenizer_3'] = 256  # T5-XXL default
        
        # 计算总 token 长度
        if token_lengths:
            total_length = sum(token_lengths.values())
            self.max_text_length = total_length
            logger.info(f"Tokenizer 长度: {token_lengths}, 总计: {total_length}")
        else:
            # 默认值
            if self.arch_type == ARCH_TRANSFORMER:
                self.max_text_length = 256
            else:
                self.max_text_length = 77
            logger.warning(f"无法检测 tokenizer，使用默认 token_length: {self.max_text_length}")

    def _detect_zimage_encoder(self):
        """动态检测 Z-Image 的文本编码器类型"""
        logger.info("检测 Z-Image 文本编码器配置...")
        
        # 检查有哪些编码器
        encoders = []
        if self.text_encoder is not None:
            encoders.append(type(self.text_encoder).__name__.lower())
        if self.text_encoder_2 is not None:
            encoders.append(type(self.text_encoder_2).__name__.lower())
        if self.text_encoder_3 is not None:
            encoders.append(type(self.text_encoder_3).__name__.lower())
        
        encoder_str = " ".join(encoders)
        logger.info(f"检测到的编码器: {encoder_str}")
        
        # 根据编码器类型推断
        if "qwen" in encoder_str:
            self.te_type = TE_QWEN2
            logger.info("Z-Image 使用 Qwen2 编码器")
        elif "t5" in encoder_str and ("clip" in encoder_str or "openclip" in encoder_str):
            self.te_type = TE_CLIP_T5
            logger.info("Z-Image 使用 CLIP + T5 编码器")
        elif len(encoders) >= 2:
            self.te_type = TE_CLIP_BIGG
            logger.info("Z-Image 使用双 CLIP 编码器")
        else:
            self.te_type = TE_CLIP
            logger.info("Z-Image 使用单 CLIP 编码器")

    def _extract_components(self):
        """从 pipeline 中提取各个组件"""
        pipe = self.pipeline

        # VAE (所有模型都有)
        self.vae = pipe.vae if hasattr(pipe, "vae") else None

        # 噪声调度器
        self.noise_scheduler = pipe.scheduler

        # 根据架构提取 backbone
        if self.arch_type == ARCH_UNET:
            self.backbone = pipe.unet
        elif self.arch_type == ARCH_TRANSFORMER:
            self.backbone = pipe.transformer if hasattr(pipe, "transformer") else None
            if self.backbone is None:
                raise ValueError("Transformer 架构模型未找到 transformer 组件")

        # 文本编码器 - 支持多种配置
        self.text_encoder = pipe.text_encoder if hasattr(pipe, "text_encoder") else None
        self.text_encoder_2 = pipe.text_encoder_2 if hasattr(pipe, "text_encoder_2") else None
        self.text_encoder_3 = getattr(pipe, "text_encoder_3", None)  # SD3 可能有第三个编码器
        
        self.tokenizer = pipe.tokenizer if hasattr(pipe, "tokenizer") else None
        self.tokenizer_2 = pipe.tokenizer_2 if hasattr(pipe, "tokenizer_2") else None
        self.tokenizer_3 = getattr(pipe, "tokenizer_3", None)  # SD3 可能有第三个 tokenizer

        # 对于 Z-Image，动态检测文本编码器类型
        if self.te_type == TE_UNKNOWN:
            self._detect_zimage_encoder()
        
        # 动态读取模型配置参数（latent_channels、token_length、prediction_type）
        self._detect_model_config()
        
        # 自动探测完整模型结构
        self._auto_detect_model_structure()

        # 冻结 VAE
        if self.vae is not None:
            self.vae.requires_grad_(False)

        # 冻结文本编码器（默认）
        train_te = self.config.get("training", {}).get("train_text_encoder", True)
        for te in [self.text_encoder, self.text_encoder_2, self.text_encoder_3]:
            if te is not None and not train_te:
                te.requires_grad_(False)

        logger.info(f"组件提取完成 - Backbone: {type(self.backbone).__name__}, "
                     f"TE1: {type(self.text_encoder).__name__ if self.text_encoder else 'None'}, "
                     f"TE2: {type(self.text_encoder_2).__name__ if self.text_encoder_2 else 'None'}, "
                     f"TE3: {type(self.text_encoder_3).__name__ if self.text_encoder_3 else 'None'}")

    # ================================================================
    # LoRA 注入
    # ================================================================

    def _prepare_lora(self):
        """为 backbone 和 text encoder 添加 LoRA 层"""
        from peft import LoraConfig, get_peft_model, TaskType

        train_cfg = self.config.get("training", {})
        lora_rank = train_cfg.get("lora_rank", 16)
        lora_alpha = train_cfg.get("lora_alpha", 16)
        lora_dropout = train_cfg.get("lora_dropout", 0.0)
        train_text_encoder = train_cfg.get("train_text_encoder", True)

        # ---- Backbone LoRA ----
        if self.arch_type == ARCH_UNET:
            target_modules = [
                "to_q", "to_k", "to_v", "to_out.0",
                "proj_in", "proj_out",
                "ff.net.0.proj", "ff.net.2",
            ]
        elif self.arch_type == ARCH_TRANSFORMER:
            # DiT / Transformer 的 attention 层命名
            target_modules = [
                "to_q", "to_k", "to_v", "to_out.0",
                "attn.to_q", "attn.to_k", "attn.to_v", "attn.to_out.0",
                "qkv", "proj",
                "ff", "ff.net.0.proj", "ff_context.net.0.proj",
            ]

        backbone_config = LoraConfig(
            r=lora_rank,
            lora_alpha=lora_alpha,
            lora_dropout=lora_dropout,
            target_modules=target_modules,
            bias="none",
            task_type=TaskType.FEATURE_EXTRACTION,
        )

        logger.info(f"为 Backbone ({self.arch_type}) 添加 LoRA (rank={lora_rank}, alpha={lora_alpha})")
        self.backbone = get_peft_model(self.backbone, backbone_config)

        try:
            trainable, total = self.backbone.get_nb_trainable_parameters()
            logger.info(f"Backbone 可训练参数: {trainable:,} / {total:,} ({100*trainable/total:.2f}%)")
        except Exception:
            logger.info("Backbone LoRA 已添加")

        # ---- Text Encoder LoRA ----
        if train_text_encoder:
            te_target_modules = ["q_proj", "v_proj", "k_proj", "out_proj"]
            # 确保 rank 和 alpha 为偶数，避免整除问题
            te_rank = max(1, lora_rank // 2)
            te_alpha = max(1, lora_alpha // 2)
            te_lora_config = LoraConfig(
                r=te_rank,
                lora_alpha=te_alpha,
                lora_dropout=lora_dropout,
                target_modules=te_target_modules,
                bias="none",
                task_type=TaskType.FEATURE_EXTRACTION,
            )

            for name, te in [("text_encoder", self.text_encoder), ("text_encoder_2", self.text_encoder_2)]:
                if te is not None:
                    try:
                        logger.info(f"为 {name} 添加 LoRA")
                        setattr(self, name, get_peft_model(te, te_lora_config))
                    except Exception as e:
                        logger.warning(f"{name} LoRA 添加失败: {e}")

    # ================================================================
    # 优化器 & 调度器
    # ================================================================

    def _prepare_optimizer(self):
        train_cfg = self.config.get("training", {})
        lr = train_cfg.get("learning_rate", 0.0001)
        optimizer_type = train_cfg.get("optimizer", "adamw8bit")
        use_8bit = train_cfg.get("use_8bit_adam", True)

        params = [p for p in self.backbone.parameters() if p.requires_grad]
        for te in [self.text_encoder, self.text_encoder_2]:
            if te is not None and train_cfg.get("train_text_encoder", True):
                params += [p for p in te.parameters() if p.requires_grad]

        if optimizer_type == "adamw8bit" and use_8bit:
            try:
                import bitsandbytes as bnb
                self.optimizer = bnb.optim.AdamW8bit(params, lr=lr)
                logger.info("使用 8-bit AdamW")
            except ImportError:
                logger.warning("bitsandbytes 未安装，使用标准 AdamW")
                self.optimizer = torch.optim.AdamW(params, lr=lr, weight_decay=0.01)
        elif optimizer_type == "sgd":
            self.optimizer = torch.optim.SGD(params, lr=lr, momentum=0.9)
        else:
            self.optimizer = torch.optim.AdamW(params, lr=lr, weight_decay=0.01)

    def _prepare_lr_scheduler(self, total_steps: int):
        train_cfg = self.config.get("training", {})
        scheduler_type = train_cfg.get("lr_scheduler", "cosine")
        warmup_steps = train_cfg.get("lr_warmup_steps", 0)

        if scheduler_type == "cosine":
            from torch.optim.lr_scheduler import CosineAnnealingLR
            decay_steps = max(1, total_steps - warmup_steps)
            self.lr_scheduler = CosineAnnealingLR(self.optimizer, T_max=decay_steps)
        elif scheduler_type == "linear":
            from torch.optim.lr_scheduler import LinearLR
            decay_steps = max(1, total_steps - warmup_steps)
            self.lr_scheduler = LinearLR(self.optimizer, start_factor=1.0, end_factor=0.0, total_iters=decay_steps)
        else:
            self.lr_scheduler = None

        self._warmup_steps = warmup_steps
        self._base_lr = self.optimizer.param_groups[0]["lr"]
        self._warmup_start_lr = self._base_lr * 0.1

    # ================================================================
    # 文本编码
    # ================================================================

    def _encode_text(self, input_ids, attention_mask=None, input_ids_2=None, input_ids_3=None) -> Tuple[torch.Tensor, Optional[torch.Tensor]]:
        """编码文本，返回 (encoder_hidden_states, pooled_prompt_embeds)"""
        pooled = None

        if self.arch_type == ARCH_UNET:
            # SD1.5 / SD2
            if input_ids is not None and self.text_encoder is not None:
                out = self.text_encoder(input_ids)
                encoder_hidden_states = out[0] if isinstance(out, tuple) else out.last_hidden_state
            else:
                encoder_hidden_states = self._empty_text_embed(input_ids.shape[0] if input_ids is not None else 1)

            # SDXL 需要 pooled prompt embeds from text_encoder_2
            if self.model_type == "sdxl" and self.text_encoder_2 is not None:
                if input_ids is not None:
                    with torch.no_grad():
                        te2_out = self.text_encoder_2(input_ids)
                        pooled = te2_out.text_embeds if hasattr(te2_out, "text_embeds") else te2_out.pooler_output

        elif self.arch_type == ARCH_TRANSFORMER:
            # SD3 / Flux / Qwen - 可能需要 pooled_prompt_embeds
            if input_ids is not None and self.text_encoder is not None:
                out = self.text_encoder(input_ids, attention_mask=attention_mask)
                if isinstance(out, tuple) and len(out) >= 2:
                    encoder_hidden_states, pooled = out[0], out[1]
                else:
                    encoder_hidden_states = out[0] if isinstance(out, tuple) else out.last_hidden_state
            else:
                encoder_hidden_states = self._empty_text_embed(input_ids.shape[0] if input_ids is not None else 1)
                
            # 对于 SD3/Flux/Z-Image，处理多个编码器
            if self.te_type in (TE_CLIP_T5, TE_CLIP_BIGG_T5) and self.text_encoder_2 is not None and input_ids_2 is not None:
                try:
                    with torch.no_grad():
                        te2_out = self.text_encoder_2(input_ids_2)
                        # T5 的输出可能不同
                        if hasattr(te2_out, 'last_hidden_state'):
                            # 如果第一个编码器没有输出 pooled，使用第二个的 pooled
                            if pooled is None:
                                pooled = te2_out.last_hidden_state[:, 0, :]  # 取第一个 token
                except Exception as e:
                    logger.debug(f"第二编码器处理失败: {e}")
            
            # SD3 可能有第三个编码器 (T5-XXL)
            if self.te_type == TE_CLIP_BIGG_T5 and self.text_encoder_3 is not None and input_ids_3 is not None:
                try:
                    with torch.no_grad():
                        te3_out = self.text_encoder_3(input_ids_3)
                        if hasattr(te3_out, 'last_hidden_state'):
                            if pooled is None:
                                pooled = te3_out.last_hidden_state[:, 0, :]
                except Exception as e:
                    logger.debug(f"第三编码器处理失败: {e}")
        else:
            encoder_hidden_states = self._empty_text_embed(1)

        return encoder_hidden_states, pooled

    def _empty_text_embed(self, batch_size: int) -> torch.Tensor:
        """生成空文本嵌入"""
        dim_map = {ARCH_UNET: 768, ARCH_TRANSFORMER: 4096}
        dim = dim_map.get(self.arch_type, 768)
        seq_len = self.max_text_length
        return torch.zeros(batch_size, seq_len, dim, device=self.device,
                           dtype=self._get_dtype())

    def _make_empty_input_ids(self, batch_size: int) -> torch.Tensor:
        """生成空 token IDs"""
        if self.tokenizer is not None:
            empty = self.tokenizer(
                [""], max_length=self.max_text_length,
                padding="max_length", truncation=True, return_tensors="pt"
            ).input_ids.to(self.device)
            return empty.expand(batch_size, -1)

        return torch.zeros(batch_size, self.max_text_length, dtype=torch.long, device=self.device)

    # ================================================================
    # 核心训练
    # ================================================================

    def train(self) -> Dict:
        """开始训练"""
        train_cfg = self.config.get("training", {})
        checkpoint_dir = self.config.get("models", {}).get("checkpoint_dir", "models/checkpoints")
        model_type_input = self.config.get("models", {}).get("model_type", "auto")

        # 扫描模型
        cp_path = Path(checkpoint_dir)
        if not cp_path.exists():
            return {"success": False, "error": f"底模目录不存在: {checkpoint_dir}"}

        model_files = list(cp_path.glob("*.safetensors")) + list(cp_path.glob("*.ckpt"))
        for item in cp_path.iterdir():
            if item.is_dir() and (item / "model_index.json").exists():
                model_files.append(item)

        if not model_files:
            return {"success": False, "error": f"在 {checkpoint_dir} 中未找到模型文件"}

        model_path = str(model_files[0])

        # 检测模型类型
        if model_type_input == "auto":
            model_type = self._detect_model_type(model_path)
        else:
            model_type = model_type_input

        logger.info(f"底模: {model_path} | 类型: {model_type}")

        # 加载模型
        try:
            self._load_base_model(model_path, model_type)
        except Exception as e:
            logger.error(f"加载模型失败: {e}", exc_info=True)
            return {"success": False, "error": f"加载模型失败: {str(e)}"}

        # 移到设备
        self.backbone = self.backbone.to(self.device)
        if self.text_encoder is not None:
            self.text_encoder = self.text_encoder.to(self.device)
        if self.text_encoder_2 is not None:
            self.text_encoder_2 = self.text_encoder_2.to(self.device)
        if self.vae is not None:
            self.vae = self.vae.to(self.device)
            self.vae.eval()

        # 添加 LoRA
        self._prepare_lora()

        # 准备数据集
        dataset_cfg = self.config.get("dataset", {})
        image_dir = dataset_cfg.get("image_dir", "datasets/images")
        resolution = train_cfg.get("resolution", 512)

        from engine.dataset import LoraDataset
        dataset = LoraDataset(
            image_dir=image_dir,
            caption_ext=dataset_cfg.get("caption_ext", ".txt"),
            image_size=resolution,
            center_crop=dataset_cfg.get("center_crop", True),
            flip_aug=dataset_cfg.get("flip_aug", False),
            tokenizer=self.tokenizer,
            model_type=model_type,
        )

        batch_size = train_cfg.get("train_batch_size", 1)
        num_workers = self.config.get("performance", {}).get("dataloader_num_workers", 2)
        dataloader = DataLoader(
            dataset, batch_size=batch_size, shuffle=True,
            num_workers=num_workers,
            pin_memory=True if self.device == "cuda" else False,
        )
        logger.info(f"数据集: {len(dataset)} 张图片, batch={batch_size}")

        # 优化器 & 调度器
        self._prepare_optimizer()
        grad_accum = train_cfg.get("gradient_accumulation_steps", 4)
        max_steps = train_cfg.get("max_train_steps", 0)
        num_epochs = train_cfg.get("num_epochs", 10)

        if max_steps > 0:
            total_steps = max_steps
        else:
            total_steps = (len(dataloader) // grad_accum) * num_epochs

        self._prepare_lr_scheduler(total_steps)

        # 混合精度
        mixed_precision = train_cfg.get("mixed_precision", "fp16")
        use_amp = mixed_precision in ("fp16", "bf16") and self.device == "cuda"
        amp_dtype = torch.float16 if mixed_precision == "fp16" else torch.bfloat16
        scaler = torch.amp.GradScaler('cuda') if use_amp and mixed_precision == "fp16" else None

        # 梯度检查点
        if train_cfg.get("gradient_checkpointing", True):
            if hasattr(self.backbone, "enable_gradient_checkpointing"):
                self.backbone.enable_gradient_checkpointing()
            if self.text_encoder is not None and hasattr(self.text_encoder, "gradient_checkpointing_enable"):
                self.text_encoder.gradient_checkpointing_enable()

        # 保存配置
        save_steps = train_cfg.get("save_steps", 200)
        save_limit = train_cfg.get("save_total_limit", 5)
        output_dir = Path(train_cfg.get("output_dir", "outputs/lora"))
        output_name = train_cfg.get("output_name", "my_lora")
        output_dir.mkdir(parents=True, exist_ok=True)
        max_grad_norm = self.config.get("performance", {}).get("max_grad_norm", 1.0)

        # ========== 训练循环 ==========
        logger.info(f"=" * 50)
        logger.info(f"开始训练: 步数={total_steps}, LR={self.optimizer.param_groups[0]['lr']:.2e}")
        logger.info(f"架构: {self.arch_type}, 模型类型: {model_type}")
        logger.info(f"LoRA rank={train_cfg.get('lora_rank')}, alpha={train_cfg.get('lora_alpha')}")
        logger.info(f"Latent: {self.latent_channels}ch, 文本长度: {self.max_text_length}")
        logger.info(f"=" * 50)

        self.backbone.train()
        for te in [self.text_encoder, self.text_encoder_2]:
            if te is not None and train_cfg.get("train_text_encoder", True):
                te.train()

        self.current_step = 0
        epoch = 0
        losses = []
        saved_checkpoints = []
        start_time = datetime.now()
        data_iter = iter(dataloader)

        while self.current_step < total_steps:
            if self._stop_requested:
                logger.info("⚠️ 收到停止请求")
                break

            epoch += 1
            self.optimizer.zero_grad()

            for micro_step in range(grad_accum):
                try:
                    batch = next(data_iter)
                except StopIteration:
                    data_iter = iter(dataloader)
                    batch = next(data_iter)

                # 图片编码为 latent
                images = batch["image"].to(self.device, dtype=self.vae.dtype if self.vae else torch.float32)

                with torch.no_grad():
                    if self.vae is not None:
                        latent_dist = self.vae.encode(images).latent_dist
                        latents = latent_dist.sample()
                        latents = latents * self.vae.config.scaling_factor
                    else:
                        latents = images

                # 添加噪声
                noise = torch.randn_like(latents)
                bsize = latents.shape[0]
                num_steps = self.noise_scheduler.config.num_train_timesteps
                timesteps = torch.randint(0, num_steps, (bsize,), device=self.device).long()

                if self.prediction_type == "flow_matching":
                    noisy_latents = (1 - timesteps[:, None, None, None] / num_steps) * latents + \
                                    (timesteps[:, None, None, None] / num_steps) * noise
                    target = noise - latents  # flow matching velocity
                else:
                    noisy_latents = self.noise_scheduler.add_noise(latents, noise, timesteps)
                    target = noise

                # 文本编码
                input_ids = batch.get("input_ids")
                if input_ids is not None:
                    input_ids = input_ids.to(self.device)
                else:
                    input_ids = self._make_empty_input_ids(bsize)
                
                # 对于 Flux/SD3/Z-Image，可能需要第二个 tokenizer 的输出
                input_ids_2 = None
                if self.tokenizer_2 is not None and self.te_type in (TE_CLIP_T5, TE_CLIP_BIGG_T5):
                    input_ids_2_batch = batch.get("input_ids_2")
                    if input_ids_2_batch is not None:
                        input_ids_2 = input_ids_2_batch.to(self.device)
                    else:
                        # 生成空的 input_ids_2
                        input_ids_2 = self._make_empty_input_ids(bsize)

                encoder_hidden_states, pooled = self._encode_text(input_ids, attention_mask=None, input_ids_2=input_ids_2)

                # 前向传播
                ctx = torch.autocast(device_type='cuda', dtype=amp_dtype) if use_amp else nullcontext()
                with ctx:
                    # 根据架构调用不同的 backbone
                    if self.arch_type == ARCH_UNET:
                        pred_kwargs = {
                            "sample": noisy_latents,
                            "timestep": timesteps,
                            "encoder_hidden_states": encoder_hidden_states,
                        }
                        if pooled is not None:
                            pred_kwargs["added_cond_kwargs"] = {"text_embeds": pooled}

                        noise_pred = self.backbone(**pred_kwargs).sample

                    elif self.arch_type == ARCH_TRANSFORMER:
                        pred_kwargs = {
                            "hidden_states": noisy_latents,
                            "timestep": timesteps,
                            "encoder_hidden_states": encoder_hidden_states,
                        }
                        if pooled is not None:
                            pred_kwargs["pooled_projections"] = pooled
                        noise_pred = self.backbone(**pred_kwargs).sample

                    loss = F.mse_loss(noise_pred, target, reduction="mean") / grad_accum

                if scaler is not None:
                    scaler.scale(loss).backward()
                else:
                    loss.backward()

                losses.append(loss.item() * grad_accum)

            # 梯度裁剪
            if max_grad_norm > 0:
                params = [p for p in self.backbone.parameters() if p.requires_grad]
                if scaler is not None:
                    scaler.unscale_(self.optimizer)
                torch.nn.utils.clip_grad_norm_(params, max_grad_norm)

            # 优化器步进
            if scaler is not None:
                scaler.step(self.optimizer)
                scaler.update()
            else:
                self.optimizer.step()

            # LR 调度
            if self.current_step < self._warmup_steps:
                progress = (self.current_step + 1) / max(1, self._warmup_steps)
                warmup_lr = self._warmup_start_lr + (self._base_lr - self._warmup_start_lr) * progress
                for pg in self.optimizer.param_groups:
                    pg["lr"] = warmup_lr
            elif self.lr_scheduler is not None and self.current_step >= self._warmup_steps:
                self.lr_scheduler.step()

            self.optimizer.zero_grad()
            self.current_step += 1

            avg_loss = sum(losses[-grad_accum:]) / min(grad_accum, len(losses))

            # 日志
            if self.current_step % 10 == 0 or self.current_step == 1:
                lr = self.optimizer.param_groups[0]["lr"]
                elapsed = (datetime.now() - start_time).total_seconds()
                eta = (elapsed / self.current_step) * (total_steps - self.current_step) if self.current_step > 0 else 0
                logger.info(f"Step {self.current_step}/{total_steps} | Loss: {avg_loss:.4f} | "
                            f"LR: {lr:.2e} | ETA: {eta:.0f}s")

            if self.progress_callback:
                self.progress_callback(
                    step=self.current_step, total=total_steps,
                    loss=avg_loss,
                    lr=self.optimizer.param_groups[0]["lr"],
                    epoch=epoch,
                )

            # 保存检查点
            if self.current_step % save_steps == 0:
                ckpt_dir = output_dir / f"{output_name}_step{self.current_step}"
                self._save_checkpoint(ckpt_dir)
                saved_checkpoints.append(str(ckpt_dir))
                logger.info(f"💾 保存检查点: {ckpt_dir}")

                if len(saved_checkpoints) > save_limit:
                    old = Path(saved_checkpoints.pop(0))
                    if old.exists():
                        import shutil
                        shutil.rmtree(old, ignore_errors=True)

            # 验证推理
            val_prompt = train_cfg.get("validation_prompt", "")
            val_steps = train_cfg.get("validation_steps", 200)
            val_neg = train_cfg.get("validation_negative", "")
            if val_prompt and val_steps > 0 and self.current_step % val_steps == 0:
                val_img = self._validate(val_prompt, val_neg, self.current_step, output_dir)
                if val_img:
                    logger.info(f"🎨 验证图片已保存: {val_img}")

        # 保存最终模型
        final_dir = output_dir / output_name
        self._save_checkpoint(final_dir)

        total_time = (datetime.now() - start_time).total_seconds()
        avg_loss_final = sum(losses[-100:]) / min(100, len(losses))

        logger.info(f"✅ 训练完成! 步数: {self.current_step}, 耗时: {total_time:.0f}s")
        logger.info(f"   最终 Loss: {avg_loss_final:.4f}")
        logger.info(f"   模型保存至: {final_dir}")

        self.backbone.eval()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

        return {
            "success": True,
            "total_steps": self.current_step,
            "final_loss": avg_loss_final,
            "total_time": total_time,
            "output_dir": str(final_dir),
            "model_type": model_type,
            "arch_type": self.arch_type,
            "checkpoints": saved_checkpoints,
        }

    def _validate(self, prompt: str, negative_prompt: str, step: int, output_dir: Path) -> Optional[str]:
        """验证推理 - 生成一张样本图片"""
        if not prompt or self.vae is None or self.backbone is None:
            return None

        try:
            val_dir = output_dir / "validation"
            val_dir.mkdir(parents=True, exist_ok=True)

            # 编码 prompt
            self.backbone.eval()
            for te in [self.text_encoder, self.text_encoder_2]:
                if te is not None:
                    te.eval()

            with torch.no_grad():
                # tokenize - 检查 tokenizer 是否存在
                if self.tokenizer is None:
                    logger.warning("验证失败：tokenizer 未初始化")
                    return None
                
                # 对于 Flux/SD3 等模型，可能需要使用 tokenizer_2
                tokens = self.tokenizer(
                    [prompt], max_length=self.max_text_length,
                    padding="max_length", truncation=True, return_tensors="pt"
                )
                input_ids = tokens.input_ids.to(self.device)
                
                # 如果有第二个 tokenizer（如 T5），也需要编码
                input_ids_2 = None
                if self.tokenizer_2 is not None and self.te_type in (TE_CLIP_T5, TE_CLIP_BIGG_T5):
                    tokens_2 = self.tokenizer_2(
                        [prompt], max_length=self.max_text_length,
                        padding="max_length", truncation=True, return_tensors="pt"
                    )
                    input_ids_2 = tokens_2.input_ids.to(self.device)

                encoder_hidden_states, pooled = self._encode_text(input_ids, attention_mask=None, input_ids_2=input_ids_2)

                # 生成噪声 - 根据 VAE 的缩放因子计算 latent 尺寸
                num_inference_steps = 20
                vae_scale_factor = getattr(self.vae.config, 'scaling_factor', 8)
                # 对于大多数模型，latent 是 image_size / 8
                latent_size = self.config.get("dataset", {}).get("image_size", 512) // 8
                latents_shape = (1, self.latent_channels, latent_size, latent_size)
                latents = torch.randn(latents_shape, device=self.device, dtype=self._get_dtype())

                self.noise_scheduler.set_timesteps(num_inference_steps)
                timesteps = self.noise_scheduler.timesteps

                for t in timesteps:
                    latent_input = latents
                    t_tensor = t.unsqueeze(0).to(self.device).long()

                    if self.arch_type == ARCH_UNET:
                        pred_kwargs = {
                            "sample": latent_input,
                            "timestep": t_tensor,
                            "encoder_hidden_states": encoder_hidden_states,
                        }
                        if pooled is not None:
                            pred_kwargs["added_cond_kwargs"] = {"text_embeds": pooled}
                        noise_pred = self.backbone(**pred_kwargs).sample
                    else:
                        pred_kwargs = {
                            "hidden_states": latent_input,
                            "timestep": t_tensor,
                            "encoder_hidden_states": encoder_hidden_states,
                        }
                        if pooled is not None:
                            pred_kwargs["pooled_projections"] = pooled
                        noise_pred = self.backbone(**pred_kwargs).sample

                    latents = self.noise_scheduler.step(noise_pred, t, latents).prev_sample

                # 解码 latent
                latents = latents / self.vae.config.scaling_factor
                image = self.vae.decode(latents).sample
                image = (image / 2 + 0.5).clamp(0, 1)
                image = image.cpu().permute(0, 2, 3, 1).numpy()[0]
                image = (image * 255).astype("uint8")

                result_path = val_dir / f"step_{step:06d}.png"
                Image.fromarray(image).save(str(result_path))

            self.backbone.train()
            for te in [self.text_encoder, self.text_encoder_2]:
                if te is not None:
                    te.train()

            return str(result_path)
        except Exception as e:
            logger.warning(f"验证推理失败 Step {step}: {e}")
            return None

    def _save_checkpoint(self, save_dir: Path):
        """保存 LoRA 检查点"""
        save_dir.mkdir(parents=True, exist_ok=True)

        # 保存 backbone LoRA
        try:
            backbone_path = save_dir / "backbone_lora"
            self.backbone.save_pretrained(str(backbone_path))
            logger.info(f"Backbone LoRA 已保存: {backbone_path}")
        except Exception as e:
            logger.warning(f"Backbone LoRA 保存失败: {e}")

        # 保存 Text Encoder LoRA
        for name, te in [("text_encoder", self.text_encoder), ("text_encoder_2", self.text_encoder_2)]:
            if te is not None:
                try:
                    te_path = save_dir / f"{name}_lora"
                    te.save_pretrained(str(te_path))
                except Exception as e:
                    logger.warning(f"{name} LoRA 保存失败: {e}")

        # 保存训练配置
        import yaml
        config_path = save_dir / "training_config.yaml"
        save_config = dict(self.config)
        save_config["_model_type"] = self.model_type
        save_config["_arch_type"] = self.arch_type
        save_config["_te_type"] = self.te_type
        with open(config_path, "w", encoding="utf-8") as f:
            yaml.dump(save_config, f, allow_unicode=True, default_flow_style=False)

        return str(save_dir)
