# Universal plug-in

[中文](#中文) · [English](#english)

## 中文

Windows 本机工具集合。每个子目录是独立项目，可以单独安装、运行和打包。

| 目录 | 用途 | 详细说明 |
| --- | --- | --- |
| [wallpaper_hub](wallpaper_hub/README.md) | 按分类检索壁纸，下载、收藏，并在程序运行时轮换桌面 | 试用版 1.1.0 |
| [image_studio](image_studio/README.md) | 图片批处理，以及超分、人脸修复等增强 | 模型按需下载 |
| [dev_toolbox](dev_toolbox/README.md) | 本地开发工具箱：JSON、编码、时间戳、正则、二维码等 | 数据只在本机处理 |
| [ddns](ddns/README.md) | 检测公网 IP 变化并更新域名解析 | 支持多家 DNS 服务商 |
| [cursor_bridge](cursor_bridge/README.md) | 把 Cursor API 转成本地 OpenAI 兼容网关 | 需要 Cursor API Key |

### 环境

- Windows 10 或更高版本
- Python 3.12
- Node.js 18 或更高版本，用于带 Vue 界面的项目

各项目的依赖写在自己的 `requirements.txt` 和 `package.json` 里。虚拟环境、`node_modules`、模型权重和打包产物留在本机，不放进这个仓库。

### 运行

进入对应目录后，按该项目 README 安装依赖并启动。常见方式如下。

#### Wallpaper Hub

```powershell
cd wallpaper_hub
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ui_vue
npm install
npm run build
cd ..
python main.py
```

开发时可先运行 `python main.py --server`，再在 `ui_vue` 里执行 `npm run dev`，浏览器打开 `http://localhost:5177`。

#### Image Studio

```powershell
cd image_studio
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
cd ui_vue
npm install
npm run build
cd ..
.\.venv\Scripts\python scripts\download_models.py
.\.venv\Scripts\python main.py
```

AI 增强需要 `models\upscale` 中的 ONNX 模型。下载脚本和模型名单见 [image_studio/README.md](image_studio/README.md)。

#### 码工箱

```powershell
cd dev_toolbox
npm install
npm run dev
```

打包后生成 `dist\DevToolbox.exe`。

#### DDNS

```powershell
cd ddns
pip install -r requirements.txt
cd ui_vue
npm install
npm run build
cd ..
python main.py
```

开发时后端默认在 `8080`，前端开发页在 `http://localhost:5173`。

#### Cursor Bridge

```powershell
cd cursor_bridge
npm install
```

打包和首次配置见 [cursor_bridge/README.md](cursor_bridge/README.md)。打包后的程序请放到工作区目录之外再运行。API Key 只保存在本机，不要写进仓库。

### 仓库里没有的内容

下面这些内容需要在本机另行准备，克隆仓库后不会自动出现：

- Python 虚拟环境和前端依赖
- Image Studio 的模型文件
- 各项目打包出的 exe、zip 和安装包
- 本机配置、缓存、下载记录和 API Key

## English

A collection of local Windows tools. Each subdirectory is a separate project and can be installed, run, and packaged on its own.

| Directory | Purpose | Notes |
| --- | --- | --- |
| [wallpaper_hub](wallpaper_hub/README.md) | Search wallpapers by category, download and favorite them, and rotate the desktop while the app is running | Trial 1.1.0 |
| [image_studio](image_studio/README.md) | Batch image processing, plus upscaling, face restoration, and related enhancement | Models are downloaded when needed |
| [dev_toolbox](dev_toolbox/README.md) | Local developer toolbox for JSON, encoding, timestamps, regular expressions, QR codes, and similar tasks | Data stays on this machine |
| [ddns](ddns/README.md) | Detect public IP changes and update DNS records | Supports several DNS providers |
| [cursor_bridge](cursor_bridge/README.md) | Expose the Cursor API as a local OpenAI-compatible gateway | Requires a Cursor API Key |

### Requirements

- Windows 10 or later
- Python 3.12
- Node.js 18 or later, for projects with a Vue interface

Each project lists its own dependencies in `requirements.txt` and `package.json`. Virtual environments, `node_modules`, model weights, and packaged builds stay on the local machine and are not stored in this repository.

### Run

Open the project directory, then follow that project's README to install dependencies and start it. Common commands are below.

#### Wallpaper Hub

```powershell
cd wallpaper_hub
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ui_vue
npm install
npm run build
cd ..
python main.py
```

For development, run `python main.py --server`, then run `npm run dev` in `ui_vue` and open `http://localhost:5177`.

#### Image Studio

```powershell
cd image_studio
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
cd ui_vue
npm install
npm run build
cd ..
.\.venv\Scripts\python scripts\download_models.py
.\.venv\Scripts\python main.py
```

AI enhancement needs the ONNX models in `models\upscale`. The download script and model list are in [image_studio/README.md](image_studio/README.md).

#### Dev Toolbox

```powershell
cd dev_toolbox
npm install
npm run dev
```

Packaging produces `dist\DevToolbox.exe`.

#### DDNS

```powershell
cd ddns
pip install -r requirements.txt
cd ui_vue
npm install
npm run build
cd ..
python main.py
```

During development, the backend defaults to port `8080`, and the frontend dev page is `http://localhost:5173`.

#### Cursor Bridge

```powershell
cd cursor_bridge
npm install
```

Packaging and first-time setup are described in [cursor_bridge/README.md](cursor_bridge/README.md). Run the packaged app outside the workspace directory. Keep the API Key on this machine and do not commit it.

### Not included in the repository

These items must be prepared locally. Cloning the repository does not create them:

- Python virtual environments and frontend dependencies
- Image Studio model files
- Packaged exe, zip, and installer files
- Local configuration, caches, download history, and API keys
