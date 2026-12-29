"""
数据集准备 - 图片加载、预处理、标注管理
"""
from __future__ import annotations

import os
import random
import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple

import torch
from torch.utils.data import Dataset
from PIL import Image
import numpy as np

logger = logging.getLogger(__name__)


class LoraDataset(Dataset):
    """LoRA 训练数据集"""

    def __init__(
        self,
        image_dir: str,
        caption_ext: str = ".txt",
        image_size: int = 512,
        center_crop: bool = True,
        flip_aug: bool = False,
        tokenizer=None,
        max_token_length: int = 77,
        model_type: str = "sd1",
    ):
        self.image_dir = Path(image_dir)
        self.caption_ext = caption_ext
        self.image_size = image_size
        self.center_crop = center_crop
        self.flip_aug = flip_aug
        self.tokenizer = tokenizer
        self.model_type = model_type

        # Token 长度将由 trainer 动态检测，这里只设置默认值
        # 实际训练时会使用 tokenizer.model_max_length
        if max_token_length is None or max_token_length == 77:
            # Transformer 架构通常需要更长的序列
            if model_type in {"sd3", "flux", "qwen", "zimage"}:
                self.max_token_length = 256  # 默认值，会被 trainer 覆盖
            else:
                self.max_token_length = 77
        else:
            self.max_token_length = max_token_length

        # 扫描图片文件
        self.image_files = self._scan_images()
        if not self.image_files:
            raise ValueError(f"在 {image_dir} 中未找到图片文件。支持的格式: png, jpg, jpeg, webp, bmp")

        logger.info(f"数据集加载完成: {len(self.image_files)} 张图片, token长度={self.max_token_length}")

    def _scan_images(self) -> List[Path]:
        """扫描目录中的图片文件"""
        extensions = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
        files = []
        for ext in extensions:
            files.extend(self.image_dir.glob(f"*{ext}"))
            files.extend(self.image_dir.glob(f"*{ext.upper()}"))
        return sorted(files)

    def _find_caption(self, image_path: Path) -> str:
        """查找图片对应的标注文件"""
        # 优先查找同名 txt 文件
        txt_path = image_path.with_suffix(self.caption_ext)
        if txt_path.exists():
            return txt_path.read_text(encoding="utf-8").strip()

        # 尝试 .caption 文件
        cap_path = image_path.with_suffix(".caption")
        if cap_path.exists():
            return cap_path.read_text(encoding="utf-8").strip()

        # 没找到标注，返回空
        return ""

    def _preprocess_image(self, image: Image.Image) -> Image.Image:
        """图像预处理：调整大小 + 中心裁剪"""
        # 转换为 RGB
        if image.mode != "RGB":
            image = image.convert("RGB")

        width, height = image.size

        if self.center_crop:
            # 中心裁剪为正方形
            min_side = min(width, height)
            left = (width - min_side) // 2
            top = (height - min_side) // 2
            image = image.crop((left, top, left + min_side, top + min_side))
        else:
            # 缩放到目标尺寸（可能拉伸）
            pass

        image = image.resize((self.image_size, self.image_size), Image.LANCZOS)
        return image

    def _tokenize_caption(self, caption: str) -> Dict[str, torch.Tensor]:
        """将标注文本转为 token - 兼容 CLIP / T5 / Qwen2 tokenizer"""
        if self.tokenizer is None:
            return {}

        # 处理不同 tokenizer 的 pad_token
        tokenizer = self.tokenizer
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token

        tokens = tokenizer(
            caption if caption else "",
            max_length=self.max_token_length,
            padding="max_length",
            truncation=True,
            return_tensors="pt",
        )

        result = {k: v.squeeze(0) for k, v in tokens.items()}
        # 确保 attention_mask 存在（T5/Qwen 需要）
        if "attention_mask" not in result:
            result["attention_mask"] = (result["input_ids"] != tokenizer.pad_token_id).long()
        return result

    def __len__(self) -> int:
        return len(self.image_files)

    def __getitem__(self, idx: int, _retry: int = 0) -> Dict:
        image_path = self.image_files[idx]

        # 加载图片
        try:
            image = Image.open(image_path)
        except Exception as e:
            logger.warning(f"无法加载图片 {image_path}: {e}")
            # 尝试下一张，最多重试 len 次
            if _retry < len(self.image_files):
                return self.__getitem__((idx + 1) % len(self.image_files), _retry + 1)
            raise RuntimeError(f"无法加载任何图片，最后失败: {image_path}")

        # 预处理图片
        image = self._preprocess_image(image)

        # 水平翻转增强
        if self.flip_aug and random.random() < 0.5:
            image = image.transpose(Image.FLIP_LEFT_RIGHT)

        # 转为张量 [-1, 1]
        image_tensor = torch.from_numpy(np.array(image).astype(np.float32) / 127.5 - 1.0)
        # HWC -> CHW
        image_tensor = image_tensor.permute(2, 0, 1)

        # 加载标注
        caption = self._find_caption(image_path)

        result = {
            "image": image_tensor,
            "caption": caption,
            "image_path": str(image_path),
        }

        # Tokenize
        if self.tokenizer is not None and caption:
            tokens = self._tokenize_caption(caption)
            result.update(tokens)

        return result


def prepare_dataset(
    image_dir: str,
    caption_ext: str = ".txt",
    image_size: int = 512,
    center_crop: bool = True,
    flip_aug: bool = False,
    tokenizer=None,
    model_type: str = "sd1",
) -> Tuple[LoraDataset, Dict]:
    """
    准备训练数据集

    Returns:
        (dataset, info_dict): 数据集实例和统计信息
    """
    dataset = LoraDataset(
        image_dir=image_dir,
        caption_ext=caption_ext,
        image_size=image_size,
        center_crop=center_crop,
        flip_aug=flip_aug,
        tokenizer=tokenizer,
        model_type=model_type,
    )

    # 统计信息
    captioned = sum(1 for f in dataset.image_files if dataset._find_caption(f))
    info = {
        "total_images": len(dataset.image_files),
        "captioned_images": captioned,
        "uncaptioned_images": len(dataset.image_files) - captioned,
        "image_size": image_size,
        "center_crop": center_crop,
        "flip_aug": flip_aug,
    }

    return dataset, info


def scan_dataset_dir(image_dir: str) -> Dict:
    """扫描数据集目录，返回统计信息"""
    img_path = Path(image_dir)
    if not img_path.exists():
        return {"exists": False, "total_images": 0, "captioned": 0}

    exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
    images = []
    for ext in exts:
        images.extend(img_path.glob(f"*{ext}"))
        images.extend(img_path.glob(f"*{ext.upper()}"))
    images = sorted(set(images))

    captioned = 0
    for img in images:
        if img.with_suffix(".txt").exists() or img.with_suffix(".caption").exists():
            captioned += 1

    return {
        "exists": True,
        "total_images": len(images),
        "captioned": captioned,
        "uncaptioned": len(images) - captioned,
        "sample_files": [str(p.name) for p in images[:10]],
    }
