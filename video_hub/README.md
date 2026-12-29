# Video Hub 短视频聚合

桌面端短视频聚合：哔哩哔哩 / YouTube / Dailymotion / PeerTube 可直接刷；Pexels / Pixabay 填官方 Key 后可刷；国外源可走 HTTP/SOCKS 代理。

## 能力

- 多源浏览与搜索（哔哩哔哩免 Key 推荐流 / 搜索，YouTube RSS / Data API，Dailymotion，PeerTube Sepia Search，Pexels / Pixabay 官方视频 API）
- 推荐流时长上限可调：60 秒（默认）/ 3 分钟 / 10 分钟 / 不限；哔哩哔哩按自家 10 分钟上限收整片
- 竖屏信息流播放：点卡片后滚轮、方向键或上下滑切下一条
- 下滑加载更多（按源独立翻页）
- 粘贴分享链接导入：哔哩哔哩（b23.tv 短链 / BV 号 / av 号）、抖音、快手、TikTok、Instagram、YouTube
- 国外源走应用内代理；封面图本地中转，视频代理支持 Range（可拖动进度）
- 官方嵌入或官方提供的 mp4 播放，不搬运非公开片源
- 收藏夹保存元数据，随时回看

## 启动

```powershell
cd video_hub
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ui_vue
npm install
npm run build
cd ..
python main.py
```

开发时前端热更新：

```powershell
# 终端 1
python main.py --server

# 终端 2
cd ui_vue
npm run dev
```

浏览器打开 `http://127.0.0.1:5178`。

## 代理

设置里填写 `http://127.0.0.1:7890` 或 `socks5://127.0.0.1:7890`。默认仅国外源走代理（哔哩哔哩等国内源直连）。嵌入播放页会尽量继承同一代理；若 iframe 仍打不开，请把系统代理也打开。

## 平台说明

- 哔哩哔哩：国内免 Key，首页推荐流 + 关键词搜索；只收 10 分钟以内的视频，播放走官方 `player.bilibili.com` 嵌入；粘贴 `b23.tv` 短链、`BV` 号或 `av` 号可直接解析成一条视频
- YouTube：无 Key 时按分类频道 RSS 分页浏览；关键词搜索需 Data API Key
- Dailymotion：公开搜索，推荐分类用热门排序
- PeerTube：Sepia Search 公开索引，免 Key
- Pexels / Pixabay：设置里填写官方 API Key 后可浏览库存短片（播放走官方 mp4，需署名）
- TikTok / Instagram / 抖音 / 快手：无公开信息流，仅支持粘贴作品链接

本项目不抓取各 App 非公开接口，避免违规与账号风险。

## 版权

只做聚合入口与官方嵌入 / 官方媒体地址，不提供批量下载或绕过平台限制。请遵守各平台条款与当地法律。
