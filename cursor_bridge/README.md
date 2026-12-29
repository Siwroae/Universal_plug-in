# Cursor Bridge

用 **Cursor API Key**（[@cursor/sdk](https://www.npmjs.com/package/@cursor/sdk)）当后端模型的 **本地 OpenAI 兼容网关**，带一个 Windows 桌面小工具管理它。任何 OpenAI 兼容客户端（包括 **DeepSeek Harness** 的「设置 → 模型 → 自定义模型 API」）只要指向 `http://127.0.0.1:<端口>/v1`，就能用 Cursor 的模型。

```
DeepSeek Harness / 任意 OpenAI 客户端
        │  http://127.0.0.1:<port>/v1   （OpenAI 形状，SSE 流式）
        ▼
┌─────────────────────────────────────────────────┐
│ CursorBridge.exe（Electron 壳，Vue3 + naive-ui） │
│   UI ──IPC──> 主进程（密钥 / 配置 / 日志 / 子进程）│
│                   │ spawn：electron.exe + ELECTRON_RUN_AS_NODE=1
│                   ▼
│              网关子进程（Node，只绑 127.0.0.1）  │
│                   │ import @cursor/sdk            │
│                   ▼
│              Cursor API（需要 Cursor API Key）    │
└─────────────────────────────────────────────────┘
```

---

## ⚠️ 先看这条：**不要把 exe 放在 DSH 工作区里运行**

| | |
|---|---|
| **症状** | 双击 `CursorBridge.exe`（portable / zip / 安装包都一样）**没有任何窗口**，进程立即退出，退出码 `-2147483645`（十六进制 **`0x80000003`**，`STATUS_BREAKPOINT`）；`%APPDATA%\cursor-bridge` 甚至不会被创建。加 `--disable-gpu` 也一样。 |
| **根因** | **关闭 DSH 工作区目录的拒绝 ACL**：DSH 会给 `D:\work\Universal_plug-in` 这类工作区加 `Everyone:(CI)(DENY)(S,DC)` 之类条目，Chromium 的沙箱子进程在该目录下无法创建 AppContainer / GPU 缓存，触发内部 CHECK（`Unable to move the cache: 拒绝访问 (0x5)`、`Gpu Cache Creation failed`）→ 直接 abort。**与本程序、与 Electron 45 都无关**（最小 Electron 窗口程序放在同一目录也一样崩）。 |
| **解法（推荐）** | 把产物**复制/解压到工作区外**再运行，例如 `%USERPROFILE%\Apps\CursorBridge\`、`C:\Apps\`、桌面。安装包默认装到 `%LOCALAPPDATA%\Programs\CursorBridge`，天然在工作区外。 |
| **应急（不推荐）** | `CursorBridge.exe --no-sandbox` 可以在工作区内起窗口，但会关闭 Chromium 进程沙箱，仅用于临时排障，日常请复制到外面。 |

```bat
mkdir "%USERPROFILE%\Apps\CursorBridge"
powershell -NoProfile -Command "Expand-Archive -Path dist\CursorBridge-0.1.0-win-x64.zip -DestinationPath '%USERPROFILE%\Apps\CursorBridge' -Force"
"%USERPROFILE%\Apps\CursorBridge\CursorBridge.exe"
```

复现该 ACL：`icacls "D:\work\Universal_plug-in" | findstr /i DENY`。
完整的症状对照、`boot.log` 解读与 `--no-sandbox` 的代价见 [docs/packaging.md §2.4](docs/packaging.md)。

---

## 1. 这是什么 / 能做什么

| | |
|---|---|
| **本质** | 一个本地 HTTP 服务（网关）+ 一个管理它的桌面窗口。网关把 OpenAI Chat Completions 请求翻译成 **Cursor 本地 agent**（`@cursor/sdk`）的一次 run，再把结果翻译回 OpenAI 形状（含 SSE 流式、usage、tool_calls）。 |
| **能接谁** | 任何 OpenAI 兼容客户端：DeepSeek Harness、Continue、Cline、Open WebUI、`curl`、LangChain… 只要支持自定义 baseURL。 |
| **界面** | 概览（网关状态/计数/API Key/端口）· 模型 · 测试对话（直连网关的 SSE 聊天）· 日志（脱敏、可复制）· 接入 DSH（baseURL、模型 id、本地令牌一键复制）。 |
| **无 key 体验** | `CURSOR_BRIDGE_MOCK=1` → 确定性 mock 模型，**不联网、不读 key**，可以完整跑通 UI 与协议。 |

## 2. 它**不是**什么（重要限制，先读再提问）

1. **这是 agent，不是纯模型。** 每次请求都会驱动一个带工具的 Cursor agent（可以多步、可以调工具、可以"想一想"），所以：首轮慢、token 消耗可能明显高于同长度对话、同一个问题两次结果可能不同。
2. **没有 embeddings。** `/v1/embeddings`、`/v1/completions`、`/v1/responses`、图片/音频/文件/批处理、`n>1`、强制 `tool_choice` 全部返回 **501 `NOT_SUPPORTED`** 并附说明文字（不会假装成功）。
3. **`max_tokens` / `temperature` / `top_p` / `response_format` / `stop` 等采样参数会显式返回 501 `NOT_SUPPORTED`**（不再静默忽略）。图片等多模态 content part 返回 400。输出长度由 Cursor 侧决定；想让它写长一点，请在提示词里要求，或让它"继续"。
4. **会话只活在内存里。** agent 会话表在网关进程内存中，应用/网关重启、切换 API Key、点「清空会话」、空闲 30 分钟、超过 64 个会话（LRU）都会丢；丢了下一次对话会**重新创建 agent**（首轮明显变慢），历史不会被重放。
5. **按 Cursor 套餐计费。** 本工具不计费、不代理账号、不绕过额度：每次 run 都算在你自己的 Cursor API Key 上（计费口径以 Cursor 为准）。
6. **同一会话串行；全局最多 4 路并发。** 同一会话的第二条并发请求返回 `409 SESSION_BUSY`；不同会话可以并发，但超过全局上限返回 `429 RATE_LIMIT`。
7. **只给本机用。** 只监听 `127.0.0.1`，传 `--host 0.0.0.0` 会直接拒绝启动；DSH 跑在 WSL2 / 容器里时访问不到 Windows 的 loopback（见 §5）。
8. **关窗 ≠ 停网关。** 点窗口关闭只会隐藏到系统托盘，网关继续跑；要彻底退出请用托盘菜单「退出（停止网关）」或概览页「停止」。

## 3. 安装与首次配置（5 分钟）

### 3.1 选一个产物

| 产物 | 适合 | 说明 |
|---|---|---|
| `CursorBridge-0.1.0-win-x64.zip` | **推荐** | 绿色包，解压即用，不写临时目录、不经过 NSIS，最不容易被环境卡住 |
| `CursorBridge-Setup-0.1.0.exe` | 想要开始菜单/桌面快捷方式 | 装到 `%LOCALAPPDATA%\Programs\CursorBridge`（当前用户，不需要管理员） |
| `CursorBridge-0.1.0-portable.exe` | 单文件拷来拷去 | 每次启动自解压到 `%TEMP%\CursorBridge`，**首启约 35 秒**；部分机器会报 `Error writing temporary file`（见 §10） |

产物不在 `dist\` 里跑：**先复制/解压到工作区外**（见页首警示）。SHA256 与构建信息见 [docs/DELIVERY.md](docs/DELIVERY.md)。

### 3.2 首次配置

1. 打开程序（窗口标题 `Cursor Bridge`；右上角显示实际端口）。
2. **概览 → Cursor API Key**：粘贴你的 Cursor API Key（`sk-…` / `key_…`）→「保存」。
   - 保存后立刻用 Windows DPAPI（`safeStorage`）加密写到 `%APPDATA%\cursor-bridge\secrets.bin`；界面只显示末 4 位。
   - 保存时网关会自动（重）启动；概览的状态灯变「运行中」。
3. **模型**：点「刷新模型」，下拉里选一个默认模型（真实模式来自 `Cursor.models.list()`，缓存 5 分钟）。
4. **接入 DSH**：这一页会显示 `baseURL`（如 `http://127.0.0.1:47821/v1`）、模型 id、以及**本地令牌**，每个都有「复制」，也有「一键复制全部」。
5. 打开 DeepSeek Harness → 设置 → 模型 → 添加模型提供商 / 自定义模型 API，按 [docs/dsh-integration.md](docs/dsh-integration.md) 填三项并保存。
6. 回 DSH 发一条消息验证。想单独验证网关，用「测试对话」页（它和 DSH 走同一条 HTTP/SSE 链路）。

> 不需要联网「登录」，也不需要 Cursor 客户端；只要有 API Key。

## 4. 端口、防火墙与网络

| 项 | 行为 |
|---|---|
| 默认端口 | **47821**（T7 起固定，这样 DSH 里的 baseURL 重启后不会变） |
| 被占用 | 依次尝试 `47822…47831`，再不行交给系统分配（随机） |
| 改端口 | 概览 → 端口 → 输入（`0` = 自动）→ 保存（网关在运行会自动重启）。DSH 的 baseURL 要跟着改 |
| 看实际端口 | 窗口右上角、概览「网关状态」、`GET /health` 的 `port` |
| 绑定地址 | **只绑 `127.0.0.1`**（`localhost` 等价）。传 `--host 0.0.0.0` 会直接抛错退出 |
| Windows 防火墙 | **不需要放行**：loopback 流量不经过防火墙。若装了第三方防火墙并拦截本机回环，需要给 `CursorBridge.exe` 加白 |
| WSL2 / Docker 里的客户端 | 默认**访问不到**（它们有独立的 network namespace）。要么让 DSH 跑在 Windows 本机，要么用 Windows 11 的 `networkingMode=mirrored` / Docker Desktop host networking——本工具不支持改成对外监听 |
| 局域网其他机器 | **不支持**（安全设计，避免把 Cursor 额度暴露给网络邻居） |

## 5. 安全与令牌（必读）

- **API Key 只以密文落盘**：DPAPI（用户作用域）→ `%APPDATA%\cursor-bridge\secrets.bin`。明文只在主进程内存与网关子进程的环境变量里；渲染进程拿不到，日志三级脱敏（`sk-…`、`key_…`、`Bearer …`、`API_KEY=…`、`?token=` + 已知 secret 精确替换）。
- **`/v1/*` 需要本地令牌**（T7 起）：首次启动生成 **64 位十六进制**令牌，同样用 DPAPI 加密存在 `%APPDATA%\cursor-bridge\gateway-token.bin`，只在本机、只对 `/v1/*` 生效。
  - 在 **「接入 DSH」页**可以看到完整令牌并复制；把它填进 DSH 的 **API Key** 字段。
  - 请求形式：`Authorization: Bearer <令牌>`（也接受 `x-api-key`）；缺失/错误 → `401 AUTH`。
  - **令牌丢了怎么办**：正常情况随时可以在「接入 DSH」页再复制一次（不需要重置）。若确实要换新令牌：关闭程序 → 删除 `%APPDATA%\cursor-bridge\gateway-token.bin` → 重新打开（会生成新令牌）→ 回 DSH 更新 API Key。
  - **丢失后果**：DSH 会一直 401，直到你把新令牌填回去；令牌本身不含你的 Cursor Key，泄漏的最坏情况是别人能借你的网关消耗你的额度——所以别贴到公开 issue/截图里。
  - 若「接入 DSH」页提示**令牌未持久化**（DPAPI 不可用），令牌只在本次运行有效，重启后要重新复制到 DSH。
- **CORS 默认拒绝跨源**：只有 `http://127.0.0.1:*`、`http://localhost:*`、`file://`（`Origin: null`）会回显 `Access-Control-Allow-Origin`；其它 Origin 直接 403。`/health` 免鉴权，且不包含任何密钥。
- **独立运行（不走桌面壳）时**：`/v1/*` 默认仍然拒绝，除非显式设 `CURSOR_BRIDGE_ALLOW_ANONYMOUS=1`（只用于本机调试）；需要 `/internal/*` 时请设 `CURSOR_BRIDGE_CONTROL_TOKEN`。

### 隐私披露（不要相信"零外发"的说法）

网关与桌面壳**自身**只发两种请求：一是到 `127.0.0.1:<端口>`（UI ↔ 网关），二是通过 `@cursor/sdk` 到 Cursor 的 API。但 **`@cursor/sdk` 自带遥测面**，所以整体流量不止"你的一条 prompt 发往 Cursor"：

- Cursor 自家的 analytics（`AnalyticsService`）会上报 run 创建/结束、耗时、错误码、模型 id、`prompt_length` 和 **`prompt_hash`（SHA-256，不是原文）**；
- SDK 还会做 **Statsig 特征开关**的拉取（`bootstrapStatsig`），实际是否直连 Statsig CDN 取决于 SDK 内部实现，静态代码无法完全确定。

结论：**当你使用真实 Cursor Key 时，请假定存在到 Cursor 及其基础设施（可能含 Statsig）的流量**；本工具不额外收集任何数据，也没有自建上报。（来源：`@cursor/sdk@1.2.0` 的 `dist/esm/analytics.d.ts`、`dist/esm/index.js`；见 [docs/review.md](docs/review.md) S7。）

## 6. 接入 DeepSeek Harness（摘要）

三项就够，详细字段与排错见 **[docs/dsh-integration.md](docs/dsh-integration.md)**：

| 字段 | 填什么 |
|---|---|
| 协议 / Provider 类型 | OpenAI Compatible（Chat Completions） |
| Base URL | `http://127.0.0.1:47821/v1`（**以「接入 DSH」页显示的为准**） |
| API Key | **「接入 DSH」页的本地令牌**（64 位十六进制；不是 Cursor Key，也不是占位值） |
| 模型 id | `/v1/models` 返回的第一个，例如 `cursor-composer-2` |

## 7. 一键打包

`打包.bat` 与 `pack.bat` 是同一个东西（`打包.bat` 只是中文名转发）。双击 = 无参数 = `portable`。

| 命令 | 产物 |
|---|---|
| `打包.bat` / `pack.bat` | `dist\CursorBridge-<版本>-portable.exe` **＋** 顺手产出 `dist\CursorBridge-<版本>-win-x64.zip`（zip 失败只告警，不影响 portable） |
| `pack.bat zip` | `dist\win-unpacked\` + `dist\CursorBridge-<版本>-win-x64.zip`（**推荐分发**，免自解压） |
| `pack.bat nsis` | `dist\CursorBridge-Setup-<版本>.exe`（安装包） |
| `pack.bat dir` | `dist\win-unpacked\CursorBridge.exe`（不压缩，排错用） |
| `pack.bat smoke` | 打包后再跑一遍 UI/网关自检（mock 模式） |
| `pack.bat check` | 只做环境自检，不打包 |

要点：

- **首次打包需要联网**：electron-builder 要从 GitHub 拉 Electron 压缩包（约 158 MB）和 NSIS/winCodeSign/7zip 工具，缓存在 `%LOCALAPPDATA%\electron-builder\Cache`。之后再用就走缓存。
- `pack.bat` 会**复用本地已装好的 Electron**（检测到 `node_modules\electron\path.txt` 就跳过 `npm install`），不会重复下载那 158 MB；但 electron-builder 自己的缓存仍需要它自己的那份。要做完全离线构建：

  ```powershell
  $env:ELECTRON_DIST='D:\cache\electron-v45.1.0-win32-x64.zip'
  $env:ELECTRON_BUILDER_CACHE='D:\cache\eb'
  $env:CURSOR_BRIDGE_SKIP_RCEDIT='1'
  npm run package
  ```

- **产物未签名**，首次运行 Windows SmartScreen 会提示「Windows 已保护你的电脑」→「更多信息」→「仍要运行」；企业环境可能被 AppLocker 拦截。
- 打包完**先复制到工作区外再双击**（页首那条坑）。
- NSIS/7za 依赖子进程：在"禁止管道子进程"的受限会话里，`scripts/package.mjs` 会自动加载 `scripts/unpipe-child-stdio.mjs`（可用 `CURSOR_BRIDGE_UNPIPE_STDIO=0/1` 强制开关）。

## 8. 目录结构

```
cursor_bridge/
├─ electron/                 # 主进程（TS）+ 沙箱化 preload（CJS）
│  ├─ main.ts                # 生命周期、窗口、IPC、boot.log 面包屑、错误页兜底
│  ├─ gateway-host.ts        # 网关子进程：spawn / ready 握手 / 健康轮询 / 停止
│  ├─ config.ts              # userData/config.json（默认模型、端口偏好=47821）
│  ├─ secrets.ts             # DPAPI：secrets.bin（Cursor Key）与 gateway-token.bin（本地令牌）
│  ├─ log-store.ts           # 环形缓冲 + 文件落盘，统一脱敏
│  ├─ smoke.ts               # 开窗自检与 headless 自检
│  └─ preload.cjs            # contextBridge（contextIsolation + sandbox）
├─ gateway/                  # 网关子进程（独立运行，OpenAI 兼容）
│  ├─ server.ts              # CLI：--port/--ready-file/--log-file/--parent-pid/--mock
│  ├─ http-server.ts         # 路由、SSE、错误映射、CORS、令牌鉴权、/internal/*
│  ├─ cursor-backend.ts      # @cursor/sdk 后端（会话复用 + 工具挂起）
│  ├─ mock-backend.ts        # 确定性 mock（无网络、不读 key）
│  ├─ event-channel.ts       # run 泵 ↔ HTTP 消费者队列
│  ├─ backend.ts / errors.ts / log.ts / config.ts
├─ shared/                   # 主进程 / 网关 / 渲染进程共用类型 + 脱敏（redact.ts）
├─ src/                      # Vue3 + naive-ui 深色 UI（views/ 五个页面）
├─ test/                     # 网关契约 + 后端状态机回归（node:test，30 条）
├─ scripts/                  # 构建、staging、zip、unpipe、verify:mock、各种 smoke
├─ docs/                     # API / packaging / dsh-integration / DELIVERY / review / fixes / verification
├─ dist-renderer/            # `npm run build` 产物（UI，不带 map）
├─ dist-node/                # `npm run build` 产物（主进程 + 网关 JS）
├─ .staging/gateway/         # `npm run package` 时 staging 出来的网关 + 生产依赖（K3）
├─ pack.bat / 打包.bat / 诊断.bat
└─ electron-builder.yml / vite.config.mjs / tsconfig.*.json
```

运行时数据（不在仓库里）：

| 路径 | 内容 |
|---|---|
| `%APPDATA%\cursor-bridge\secrets.bin` | Cursor API Key（DPAPI 密文） |
| `%APPDATA%\cursor-bridge\gateway-token.bin` | 本地令牌（DPAPI 密文） |
| `%APPDATA%\cursor-bridge\config.json` | 默认模型、端口偏好 |
| `%APPDATA%\cursor-bridge\logs\cursor-bridge.log` | 脱敏后的运行日志（JSONL 文本） |
| `%LOCALAPPDATA%\CursorBridge\boot.log` | 启动面包屑（崩在窗口创建前也能看到走到哪一步） |
| `%TEMP%\CursorBridge\` | 仅 portable exe 的自解压目录 |

> 具体路径以「概览」页/日志里打印的 `userData` 为准（不同 Windows 账户不同；换用户后 DPAPI 解不开，需要重新输入 Key）。

## 9. 构建与开发

```powershell
cd cursor_bridge
npm.cmd install                 # 受限会话：npm.cmd install --ignore-scripts --cache <可写目录>
npm run typecheck               # tsc + vue-tsc + preload checkJs
npm test                        # 30 条（网关契约 + 后端状态机，mock，无需 key）
npm run build                   # → dist-node/ + dist-renderer/
npm start                       # 开发模式开窗（工作区外运行；ELECTRON_RUN_AS_NODE 必须为空）
```

| 命令 | 作用 |
|---|---|
| `npm run verify:mock` | 起真实 HTTP 网关跑 mock 契约（22 项，含令牌/CORS/HEAD） |
| `npm run smoke:headless` | 壳 → 子进程 → health/models/非流式/SSE/501（不开窗口） |
| `npm run smoke:packaged` | 对打包后的 exe 跑同一套 headless 自检（`node scripts/smoke-packaged.mjs <exe>`） |
| `npm run smoke:plain` | **真开窗**自检（不加任何 Chromium 开关）：断言窗口可见、`#app` 挂载、截图。需要普通桌面会话 + 工作区外 |
| `npm run package` / `package:dir` / `package:zip` / `package:nsis` | 三种产物（见 §7） |

无 key 开发：

```powershell
$env:CURSOR_BRIDGE_MOCK='1'
npm start
# 或只起网关，用 curl 调
node dist-node\gateway\server.js --port 0 --ready-file ready.json
```

mock 的确定性约定：输出 `MOCK<roleSeq>:<sha256(最后一条 user 消息)[0..8]>`，usage `prompt_tokens=ceil(Σ字符/4)`；故障注入关键词 `TRIGGER_401 / TRIGGER_429 / TRIGGER_500 / TRIGGER_TIMEOUT / TRIGGER_TOOL_CALL`。

## 10. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| **双击无反应 / 退出码 `0x80000003`** | 放在 DSH 工作区里运行（页首那条） | 复制到 `%USERPROFILE%`、桌面、`C:\Apps` 再运行；应急 `--no-sandbox` |
| **`Error writing temporary file`** | portable 的 NSIS 外壳写 `%TEMP%` 失败（临时目录坏了/被杀软拦/空间不足） | 换 zip 或安装包（功能一样）。定位：在 cmd 里 `echo %TEMP%`、`echo t > "%TEMP%\cb-temp-test.txt"`、看空间、清 `%TEMP%\CursorBridge` 残留；详见 [docs/packaging.md §3](docs/packaging.md) |
| **`401 AUTH` / `authentication_error`** | 二选一：① DSH 里 API Key 不是本地令牌（填了 Cursor Key 或占位值）；② 程序里还没保存 Cursor Key 或 Key 本身无效 | 从「接入 DSH」页复制令牌重填；概览里确认 Key「已保存」且状态灯「运行中」；`curl` `/health` 看 `status` 是否 `degraded` |
| **`429 RATE_LIMIT`** | Cursor 侧限流（不是本工具限流） | 等 `Retry-After` 秒后重试；降低并发；换时段/检查套餐额度 |
| **`504 TIMEOUT`** | run 超时、工具挂起超时（默认 300s）、或 mock 的 `TRIGGER_TIMEOUT` | 重试；把任务拆小；长任务先在「测试对话」里跑通 |
| **`409 SESSION_BUSY`** | 同一会话的两条请求并发 | 客户端串行发送；或给每轮不同 `session_id`（注意会新开 agent，首轮更慢） |
| **`501 NOT_SUPPORTED`** | 用了 embeddings / responses / `n>1` / 强制 `tool_choice` 等未实现能力 | 换 `/v1/chat/completions`；见 §2 |
| **首轮特别慢 / 上下文像丢了** | 会话在内存，重启或换 key 后重建 agent | 正常行为；同一会话后续轮次会变快 |
| **端口变了，DSH 连不上** | 47821 被别的进程占用，回退到 47822+ | 看右上角实际端口；改 DSH baseURL，或释放 47821 |
| **窗口白屏 /「界面加载失败」** | 资源缺失（旧版本 bug，已修） | 用 v0.1.0 及以后产物；看 `%LOCALAPPDATA%\CursorBridge\boot.log` 最后一行 |
| **SmartScreen「未知发布者」** | 产物未签名 | 「更多信息 → 仍要运行」；企业环境需 IT 放行 |

## 11. 已知限制与后续

- **未用真实 Cursor Key 做过端到端冒烟**：全部验证都在 mock 下完成（`CursorBackend` 的 SDK 交互点只有类型检查证据）。发布前请按 [docs/DELIVERY.md](docs/DELIVERY.md) 的 **R1 清单**在真实 key 下跑一次。
- 未实现：embeddings、图片/音频/文件、`n>1`、强制工具、多 key 管理、开机自启、参数（temperature 等）透传。
- 界面渲染的自动化证据只到静态/静态资源级；窗口观感请在普通桌面会话里人工确认（`npm run smoke:plain`）。
- 体积：安装包/绿色包约 110–170 MB（Electron 本体占大头）；asar 已瘦身到约 102 KB（生产依赖只随网关发一份）。

## 12. 文档索引

| 文档 | 内容 |
|---|---|
| [docs/dsh-integration.md](docs/dsh-integration.md) | **DSH 接入逐步指南**：字段、验证、排错、回滚 |
| [docs/DELIVERY.md](docs/DELIVERY.md) | **交付清单**：三件产物 + SHA256 + 版本/构建信息 + 已知限制 + R1 清单 |
| [docs/API.md](docs/API.md) | 网关 HTTP 契约：端点、错误码、会话键、工具挂起、令牌鉴权、CORS |
| [docs/packaging.md](docs/packaging.md) | 打包产物、三种启动方式、工作区 ACL、NSIS 临时文件排查、受限会话开关 |
| [docs/feasibility.md](docs/feasibility.md) | 技术可行性验证（Electron + SDK + 打包链路 + safeStorage） |
| [docs/review.md](docs/review.md) | 独立代码审查（27 条问题 + 发布门禁 R1） |
| [docs/fixes.md](docs/fixes.md) | T7 修复记录（S1/P1/P2/M3/K1… 逐条对应） |
| [docs/verification.md](docs/verification.md) · [docs/verify-fixes.md](docs/verify-fixes.md) | 独立验证证据与命令输出 |
