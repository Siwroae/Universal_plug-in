# 动态 DDNS 客户端 v2

自动检测宽带公网 IP 变化，实时更新域名解析。支持 **7 家** DNS 服务商。

> 新版采用 **Vue 3 + FastAPI** 架构，双击 exe 即为桌面应用，同时支持浏览器远程访问。

---

## 功能

- **自动检测公网 IP** — 优先国内检测源，多重确认
- **定时更新 DNS** — 自定义频率（1 分钟 ~ 1 小时）
- **Vue 3 界面** — Apple 风格，毛玻璃导航栏，响应式布局
- **Web 远程访问** — 开启后手机/平板/其他电脑均可管理
- **系统托盘运行** — 最小化后台静默工作
- **开机自启** — 注册表方式
- **实时日志** — SSE 推送，毫秒级刷新

### 支持的 DNS 服务商

| 服务商 | 说明 |
|--------|------|
| 阿里云 DNS | 国内用户最多，文档最全 |
| 百度智能云 DNS | 百度云用户首选 |
| 腾讯云 DNSPod | 国内老牌 DNS |
| 华为云 DNS | 华为云用户 |
| 京东云 DNS | 京东云用户 |
| Cloudflare | 全球最大的免费 DNS |
| 自定义 HTTP | 任意 DDNS 更新 API |

---

## 快速开始

### 开发模式

```bash
# 1. 启动后端
pip install -r requirements.txt
python main.py

# 2. 新终端，启动前端
cd ui_vue
npm install
npm run dev        # 默认代理到后端 8080 端口

# 3. 打开 http://localhost:5173
```

### 生产模式（仅后端，无前端热更新）

```bash
# 先构建前端
cd ui_vue && npm run build

# 启动（含 Vue 静态页面）
python main.py
# 打开 http://localhost:8080
```

### 纯服务器模式（无窗口）

```bash
python main.py --server
```

### 打包 exe

```bash
# Windows
.\scripts\build.bat
# 产物：dist/DynamicDDNS.exe
```

---

## 项目结构

```
ddns/
├── main.py                    # 入口
├── src/
│   ├── core/                  # 业务逻辑
│   │   ├── service.py         # DDNS 调度器
│   │   ├── config.py          # 配置管理
│   │   ├── models.py          # 数据模型
│   │   ├── ip_detector.py     # IP 检测
│   │   ├── autostart.py       # 开机自启
│   │   └── tray.py            # 托盘图标
│   ├── api/                   # REST API
│   │   ├── server.py          # FastAPI 应用工厂
│   │   ├── routes.py          # 全部接口
│   │   └── webview.py         # pywebview 桌面壳
│   ├── providers/             # 7 家 DNS 服务商
│   └── utils/                 # 工具
├── ui_vue/                    # Vue 3 前端
│   ├── src/
│   │   ├── views/             # 页面
│   │   ├── components/        # 组件
│   │   ├── stores/            # Pinia 状态
│   │   └── api/               # 前端 API 封装
│   └── dist/                  # 构建产物
├── scripts/                   # 构建脚本
├── resources/                 # 图标
└── requirements.txt
```

---

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/status` | 运行状态 + 公网 IP |
| POST | `/api/ip/refresh` | 手动刷新 IP |
| GET | `/api/providers` | 服务商列表 + 字段定义 |
| GET | `/api/tasks` | 任务列表 |
| POST | `/api/tasks` | 创建任务 |
| PUT | `/api/tasks/{id}` | 更新任务 |
| DELETE | `/api/tasks/{id}` | 删除任务 |
| POST | `/api/tasks/{id}/run` | 立即执行 |
| POST | `/api/service/start` | 启动服务 |
| POST | `/api/service/stop` | 停止服务 |
| GET | `/api/settings` | 获取设置 |
| PUT | `/api/settings` | 更新设置 |
| GET | `/api/logs` | 日志流（SSE） |

---

## 技术栈

- **后端** — Python + FastAPI + uvicorn
- **前端** — Vue 3 + Naive UI + Pinia + Vite
- **桌面壳** — pywebview（系统 WebView2）
- **打包** — PyInstaller

---

## License

MIT
