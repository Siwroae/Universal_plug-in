"""
自动打标引擎 - 使用 WD14 Tagger 或 BLIP 自动生成图片标注
"""
from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import List, Dict, Optional, Callable

import torch
from PIL import Image

logger = logging.getLogger(__name__)


class AutoCaptioner:
    """自动图片打标器"""

    def __init__(self, device: str = "cuda"):
        self.device = device if torch.cuda.is_available() else "cpu"
        self._wd14_model = None
        self._blip_model = None
        self._blip_processor = None

    def unload(self):
        """卸载模型释放显存"""
        if self._wd14_model is not None:
            del self._wd14_model
            self._wd14_model = None
        if self._blip_model is not None:
            del self._blip_model
            self._blip_model = None
        if self._blip_processor is not None:
            del self._blip_processor
            self._blip_processor = None
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    def caption_with_wd14(
        self,
        image_paths: List[str],
        model_name: str = "SmilingWolf/wd-swinv2-tagger-v3",
        general_threshold: float = 0.35,
        character_threshold: float = 0.85,
        prefix: str = "",
        suffix: str = "",
        undesired_tags: str = "",
        progress_callback: Optional[Callable] = None,
    ) -> Dict[str, str]:
        """
        使用 WD14 Tagger 打标

        Args:
            image_paths: 图片路径列表
            model_name: WD14 模型名称
            general_threshold: 通用标签置信度阈值
            character_threshold: 角色标签阈值
            prefix: 标签前缀
            suffix: 标签后缀
            undesired_tags: 要排除的标签（逗号分隔）
            progress_callback: 进度回调

        Returns:
            {image_path: tags_string} 映射
        """
        results = {}

        try:
            # 动态加载模型
            from transformers import AutoModelForImageClassification, AutoImageProcessor

            logger.info(f"加载 WD14 模型: {model_name}")

            self._wd14_model = AutoModelForImageClassification.from_pretrained(
                model_name,
                trust_remote_code=True,
            ).to(self.device)
            self._wd14_model.eval()

            processor = AutoImageProcessor.from_pretrained(model_name)

            # 获取标签列表
            id2label = self._wd14_model.config.id2label
            all_tags = [id2label[i] for i in range(len(id2label))]

            # 解析要排除的标签
            exclude_set = set()
            if undesired_tags:
                exclude_set = {t.strip().lower() for t in undesired_tags.split(",") if t.strip()}

            import numpy as np

            total = len(image_paths)
            for idx, img_path in enumerate(image_paths):
                try:
                    image = Image.open(img_path).convert("RGB")
                    inputs = processor(images=image, return_tensors="pt").to(self.device)

                    with torch.no_grad():
                        outputs = self._wd14_model(**inputs)
                        probs = torch.sigmoid(outputs.logits).cpu().numpy()[0]

                    # 筛选标签
                    selected_tags = []
                    for i, prob in enumerate(probs):
                        tag = all_tags[i].replace("_", " ")
                        if tag.lower() in exclude_set:
                            continue

                        # 以 "rating:" 开头的标签跳过
                        if tag.lower().startswith("rating:"):
                            continue

                        threshold = character_threshold if tag.startswith("character ") else general_threshold
                        if prob >= threshold:
                            selected_tags.append((tag, prob))

                    # 按置信度排序
                    selected_tags.sort(key=lambda x: x[1], reverse=True)

                    tags_str = ", ".join([t[0] for t in selected_tags])

                    # 添加前后缀
                    if prefix:
                        tags_str = f"{prefix}, {tags_str}"
                    if suffix:
                        tags_str = f"{tags_str}, {suffix}"

                    results[img_path] = tags_str

                except Exception as e:
                    logger.warning(f"打标失败 {img_path}: {e}")
                    results[img_path] = ""

                if progress_callback:
                    progress_callback(idx + 1, total)

            logger.info(f"WD14 打标完成: {len(results)} 张图片")

        except ImportError:
            logger.warning("WD14 模型依赖未安装，请运行: pip install transformers")
        except Exception as e:
            logger.error(f"WD14 打标失败: {e}")

        return results

    def caption_with_blip(
        self,
        image_paths: List[str],
        progress_callback: Optional[Callable] = None,
    ) -> Dict[str, str]:
        """
        使用 BLIP 模型生成描述

        Returns:
            {image_path: caption_string} 映射
        """
        results = {}

        try:
            from transformers import BlipProcessor, BlipForConditionalGeneration

            logger.info("加载 BLIP 模型...")
            self._blip_processor = BlipProcessor.from_pretrained(
                "Salesforce/blip-image-captioning-base"
            )
            self._blip_model = BlipForConditionalGeneration.from_pretrained(
                "Salesforce/blip-image-captioning-base"
            ).to(self.device)

            total = len(image_paths)
            for idx, img_path in enumerate(image_paths):
                try:
                    image = Image.open(img_path).convert("RGB")
                    inputs = self._blip_processor(image, return_tensors="pt").to(self.device)

                    with torch.no_grad():
                        outputs = self._blip_model.generate(**inputs, max_length=75)
                        caption = self._blip_processor.decode(outputs[0], skip_special_tokens=True)

                    results[img_path] = caption
                except Exception as e:
                    logger.warning(f"BLIP 描述失败 {img_path}: {e}")
                    results[img_path] = ""

                if progress_callback:
                    progress_callback(idx + 1, total)

            logger.info(f"BLIP 描述完成: {len(results)} 张图片")

        except ImportError:
            logger.warning("BLIP 依赖未安装: pip install transformers")
        except Exception as e:
            logger.error(f"BLIP 描述失败: {e}")

        return results

    def save_captions(self, captions: Dict[str, str], caption_ext: str = ".txt"):
        """将标注保存为文件"""
        saved = 0
        for img_path, caption in captions.items():
            if not caption:
                continue
            p = Path(img_path)
            txt_path = p.with_suffix(caption_ext)
            txt_path.write_text(caption, encoding="utf-8")
            saved += 1
        logger.info(f"标注文件已保存: {saved} 个")
        return saved


def caption_images(
    image_dir: str,
    method: str = "wd14",
    wd14_model: str = "SmilingWolf/wd-v1-4-moat-tagger-v2",
    wd14_threshold: float = 0.35,
    wd14_character_threshold: float = 0.85,
    prefix: str = "",
    suffix: str = "",
    undesired_tags: str = "",
    caption_ext: str = ".txt",
    progress_callback: Optional[Callable] = None,
    device: str = "cuda",
) -> Dict:
    """
    对目录下的所有图片进行自动打标

    Returns:
        统计信息字典
    """
    img_dir = Path(image_dir)
    exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
    images = []
    for ext in exts:
        images.extend(img_dir.glob(f"*{ext}"))
        images.extend(img_dir.glob(f"*{ext.upper()}"))
    images = sorted(set(images))

    if not images:
        return {"success": False, "message": "目录中没有图片文件", "captioned": 0, "total": 0}

    image_paths = [str(p) for p in images]
    captioner = AutoCaptioner(device=device)

    try:
        if method == "wd14":
            captions = captioner.caption_with_wd14(
                image_paths=image_paths,
                model_name=wd14_model,
                general_threshold=wd14_threshold,
                character_threshold=wd14_character_threshold,
                prefix=prefix,
                suffix=suffix,
                undesired_tags=undesired_tags,
                progress_callback=progress_callback,
            )
        elif method == "blip":
            captions = captioner.caption_with_blip(
                image_paths=image_paths,
                progress_callback=progress_callback,
            )
        else:
            return {"success": False, "message": f"未知打标方法: {method}", "captioned": 0, "total": len(images)}

        saved = captioner.save_captions(captions, caption_ext=caption_ext)

        if saved == 0 and len(images) > 0:
            return {
                "success": False,
                "message": f"打标失败：未能成功标注任何图片（{len(images)} 张）",
                "captioned": 0,
                "total": len(images),
            }

        return {
            "success": True,
            "message": f"打标完成: {saved}/{len(images)} 张",
            "captioned": saved,
            "total": len(images),
        }
    finally:
        captioner.unload()
