# Wallpaper Hub 1.1.0 试用版

Windows 桌面壁纸工具：按主题和附加关键词检索开放馆藏，下载、收藏、导入本地文件夹，并在客户端运行时按时段离线轮换。当前不收费，不提供付费图库或商业用图授权。

## 图源

- 暂定默认：[大都会艺术博物馆](https://www.metmuseum.org/hubs/open-access) `isPublicDomain=true`、[克利夫兰艺术博物馆](https://openaccess-api.clevelandart.org/) `share_license_status=CC0`。
- 设置中可选：[芝加哥艺术博物馆](https://www.artic.edu/image-licensing) `is_public_domain=true`、[Openverse](https://docs.openverse.org/terms_of_service.html) `license=cc0`。本产品使用 Openverse API，未经 Openverse 背书或认证。使用前须在作品原站独立复核权利。
- 旧版的每日、随机、人像组合、动漫、未确认许可或限制壁纸下载的来源不在试用版准入范围。首次升级后请重新选择图源；旧图库仍在本地。仅启用安全模式，标题与标签筛选无法替代人工审核。
- 搜索与缓存按源隔离。原图由客户端从图源下载。配置代理时若失败可能回退直连。

## 使用说明

- 在“海景”中输入“日落”时，图名或真实标签要同时支持这两个条件。选择“全部”且无关键词时以风景作为初始推荐。尺寸未知的候选只在不限尺寸时出现。可在“保存至”中另选目录，已成功保存的作品复用原文件。
- 设置 → 查看实际请求统计：显示本次运行内搜索、缩略图、原图预览和下载的成功次数与平均耗时。缓存命中不算网络请求。下载失败可重试当前批次的失败项。
- 本机图库 → 导入本地文件夹（只索引，不复制）或重建下载目录索引（补录未收录图片）。外部导入文件只移出图库。轮换支持跨午夜，开始和结束相同表示全天；退出程序后不再轮换。
- [隐私和帮助](docs/Trial.txt) · [反馈与下架](docs/trial-support.md) · [构建、签名与回退](docs/windows-release.md)

## 运行

```powershell
cd wallpaper_hub
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ui_vue
npm install
npm run build
cd ..
python scripts/generate_icon.py
python main.py
```

开发模式可先 `python main.py --server`，再在 `ui_vue` 里 `npm run dev`。仅后端模式不启动自动轮换。

## 验收

```powershell
python -m unittest discover -s tests -v
cd ui_vue
npm test
npm run build
```

离线分类样本见 [relevance_cases.json](tests/relevance_cases.json)。这些断言只验证规则，不代表线上准确率。正式销售前，按[实测说明](docs/pilot-checks.md)完成真实结果抽查、连续一周图源验证以及 Windows 安装/升级验收。
