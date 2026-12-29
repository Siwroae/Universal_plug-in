# Image Studio 统一图片工具

统一桌面产品：基础图片批处理 + AI 图片增强。技术栈为 Python + FastAPI + Vue 3 + pywebview + PyInstaller。

## 功能

- 基础处理：格式转换、尺寸调整、比例裁剪、亮度/对比度/饱和度/锐化、预设滤镜
- AI 增强：Real-ESRGAN 超分、人脸修复、真实感增强
- 批量文件/目录处理
- 原图/效果试跑预览
- 任务进度、日志、取消
- AI 模型按需下载，不内置到 exe

## 开发运行

```bat
cd image_studio
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
cd ui_vue && npm install && npm run build && cd ..
.venv\Scripts\python main.py
```

仅后端：

```bat
.venv\Scripts\python main.py --server
```

前端热更新：先 `main.py --server`，再在 `ui_vue` 执行 `npm run dev`（代理到 8785）。

## 模型

打包产物不包含大型 ONNX 模型。AI 功能会检测以下目录：

1. `image_studio\models\upscale`
2. 已存在的 `image_upscale\models\upscale`（便于复用旧软件模型）
3. 打包后 exe 同级 `models\upscale`
4. `%LOCALAPPDATA%\ImageStudio\models\upscale`

下载模型：

```bat
.venv\Scripts\python scripts\download_models.py
```

需要的模型：

- `realesrgan-x4plus.onnx`
- `face_detection_yunet_2023mar.onnx`
- `codeformer.onnx`（推荐）
- `GFPGANv1.4.onnx`（可选备用）

## 打包

```bat
scripts\build.bat
```

产物：`dist\ImageStudio.exe`。
