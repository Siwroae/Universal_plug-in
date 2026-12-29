# T7 修复记录（按 docs/review.md 编号）

> 范围：`cursor_bridge/`。基线 = T4 审查结论 SHIP + 发布门禁 R1。
> 约束遵守：仍只绑 `127.0.0.1`、mock 模式不读 `CURSOR_API_KEY`、未写入任何真实密钥、未改动 Electron 版本（保持 45.1.0）。
> 所有结论都附「怎么验的」；沙箱内跑不了的项明确标注，不用受限冒烟冒充真机结论。

## 0. 总览

| 编号 | 级别 | 状态 | 一句话 |
|---|---|---|---|
| S1 | medium | 已修 | 壳首启生成 64 位十六进制本地令牌（DPAPI 加密落盘）；`/v1/*` 一律要 `Authorization: Bearer`；CORS 仅放行本机 Origin，其它 Origin 403 且不返回 ACAO；UI 展示令牌供 DSH 使用 |
| P1 | medium | 已修 + 回归测试 | `cancel()` 先把 `session.run` 置空再取消；pump 每次 push 前校验 run 身份；abort 后立即重发不再串上残留文本 |
| P2 | medium | 已修 + 回归测试 | 测试对话自动回填 `role:"tool"` 占位结果并续聊（最多 2 轮）+ 90s 空闲超时；后端对「拿到工具调用但不会回结果」的会话立刻 reset，不再卡 300s |
| M3 | medium | 已修 | 默认端口固定 47821，占用时 +1…+10 回退；窗口右上角/概览/DSH 页都显示实际端口 |
| K1 | medium | 已修 | asar 不再重复打包生产依赖：`app.asar` 24.4 MB / 888 项 → **102 KB / 28 项**，`node_modules` 条目 0 条 |
| P5 | low | 已修 | SSE 1s 后强制开流，并每 15s 写 `: ping` 注释帧；结束/断开时清理定时器 |
| P7 | low | 已修 + 测试 | `/v1/models` 失败只计一次错误（由唯一顶层错误出口计数），测试断言 `errors === 1` |
| P3 | low | 已修 + 测试 | `HEAD /v1/models`、`HEAD /v1/models/{id}`、`HEAD /health` 返回 200 且无 body |
| S3 | low | 已修 + 测试 | `redact` 覆盖 `key_` 前缀；`maskKey` 同步识别 `key_` |
| S4 | low | 已修 + 测试 | `/internal/*` 只认 header 令牌，移除 `?token=`；未配置控制令牌时仅允许 loopback 且无 Origin |
| **P0** | blocker | 已修 | 渲染页改用 `app.getAppPath()`；新增 `did-fail-load` / `render-process-gone` / `loadFile` 失败兜底（显示窗口 + 错误页 + 日志） |
| **P0-2** | blocker | 已修 | 打包产物里**根本没有 UI**：renderer 建在 `dist/renderer`，而 `dist` 是 electron-builder 输出目录被整体排除 → 改为 `dist-renderer/`；同时确认 renderer 现在确实在 asar 内 |
| ACL | 现场 | 已记录 | 双击 `0x80000003` 的真因是 DSH 工作区 ACL 阻止 Chromium 沙箱建缓存，**必须把产物复制到工作区外运行**（docs/packaging.md §2.4） |

---

## 1. S1 令牌鉴权 + CORS 收紧

**改了什么**

- `electron/secrets.ts`：新增 `loadOrCreateGatewayToken()` / `generateGatewayToken()` / `gatewayTokenFilePath()`。
  - 首次启动生成 `randomBytes(32).toString('hex')`（64 位十六进制，远超要求的 ≥32 位）；
  - 用 `safeStorage.encryptStringAsync` 加密后写入 `userData/gateway-token.bin`（与 Cursor key 同级保护，DPAPI 用户作用域）；
  - 安全存储不可用时降级为「仅本次运行有效」并把原因返回给 UI（不静默）。
- `electron/gateway-host.ts`：`GatewayRuntime.apiToken`，通过环境变量 `CURSOR_BRIDGE_API_TOKEN` 传给网关子进程（每次启动都带）。
- `gateway/http-server.ts`
  - `requireApiToken()`：配置了令牌就必须 `Authorization: Bearer <token>`（或 `x-api-key`）匹配，否则 401 `AUTH`；
    未配置令牌时**默认拒绝**（401，除非 `allowAnonymous: true` 显式放开，仅供测试/CLI）。
  - CORS：移除 `Access-Control-Allow-Origin: *`。只有本地来源（`http://127.0.0.1:*`、`http://localhost:*`、`file://` 的 `Origin: null`）会回显 ACAO；
    其它 Origin 直接 403 且不带 ACAO；预检同理。另补 `Vary: Origin` 与 `Access-Control-Expose-Headers: X-Cursor-Bridge-Code, Retry-After`（顺带 S2）。
  - `/health` 保持免鉴权，且 payload 不含 token / key / 环境信息。
- `src/views/DshView.vue`：把「占位 Key」换成真实本地令牌，显示 + 一键复制，并注明「保存在 `gateway-token.bin`，只对 `/v1/*` 生效」。
- `src/views/ChatView.vue`：请求带 `Authorization: Bearer <令牌>`。
- `shared/protocol.ts`：`GatewayState` 增加 `token` / `tokenError`。

**怎么验的**

```powershell
npm test    # security 套件：token 401/200、跨源 403 且无 ACAO、本地 Origin 回显、file:// 可用、health 不泄漏
npm run verify:mock   # S1: /v1/models without token -> 401、foreign Origin -> 403、no ACAO、local origin echoed、health leaks no token
npm run smoke:headless # 壳生成令牌 → 子进程鉴权 → health/models/SSE 全通（17/17）
```

---

## 2. P1 取消后残留（确定性复现 → 已闭环）

**改了什么**（`gateway/cursor-backend.ts`）

- 新增 `resetSessionRun(session, reason)`：**先把 `session.run` 置 null**，再 reject 挂起的工具调用、`run.cancel()`、`channel.reset()`。
  `cancel()` 直接复用它。
- `pump()` 每轮循环先判 `session.closed || session.run !== run` → 直接 break；结束/异常分支再判一次 `session.run !== run`，
  不匹配就丢弃尾部事件并且**不调用 `channel.end()`**（否则会把新的一轮提前结束）。
- `run()` 的语义保持：只有在「既无 pending 又无活动 run」时才 `startRun()`；现在取消后 `run` 已为空，符合预期。
- 增加 `sdkLoader?: () => Promise<Sdk>` 测试注入点（默认仍是 `import('@cursor/sdk')`），让回归测试可以驱动真实状态机而不连 Cursor。

**回归测试**（`test/cursor-backend.test.mjs`，fake SDK 的最坏情况：旧 run 无视 cancel 继续吐字）

```
✔ never leaks text from an aborted run into the next turn           # 断言无 LEFTOVER、文本恰为 SECOND-TURN、send 次数=2
✔ drops late events from a superseded run instead of closing the new turn
```

---

## 3. P2 测试对话的工具调用

**改了什么**

- `src/views/ChatView.vue`
  - 请求头带令牌；流式解析忽略 `: ping` 心跳；
  - 收到 `tool_calls` 后自动补一条 `role:"tool"` 的**占位结果**（`{"ok":false,"error":"tool execution is not available in the built-in test chat"}`）
    并把 assistant 的 `tool_calls` 一起回传，最多续聊 2 轮；超过则提示改用 DSH（它会真正执行工具）；
  - 90 秒无新数据自动 abort 并提示「超过 90 秒没有收到新数据」（`IDLE_TIMEOUT_MS`）。
- `gateway/cursor-backend.ts`：`resumeHeldTool()` 发现「有 pending 但最后一条不是 `role:"tool"`」时，先 `resetSessionRun()` 再抛 400，
  会话不再僵死到 300s。

**回归测试**（`test/cursor-backend.test.mjs`）

```
✔ resets a wedged session when the client cannot return a tool result
   # 触发 tool_call → 用普通 user 消息续 → 400 INVALID_REQUEST → 下一轮能正常启动并返回文本
```

---

## 4. M3 固定默认端口

- `electron/config.ts`：`DEFAULT_GATEWAY_PORT = 47821`，`StoredConfig` 缺失/损坏时也用 47821；
  端口被占用时沿用网关既有的 `+1…+10 → 系统分配` 回退。
- `src/App.vue`：标题栏新增 `端口 47821` 徽标；`DshView` 说明改为「默认 47821，被占用时 47822…47831，实际端口看右上角」。
- 实测：`smoke:headless` / `smoke:packaged` 的 baseUrl 均为 `http://127.0.0.1:47821`。

---

## 5. K1 asar 不再重复打包生产依赖

- `electron-builder.yml` `files` 增加 `- "!node_modules/**/*"`（网关依赖只保留在 `resources/gateway`）。
- 实测（本轮产物）：

| 项 | 修复前 | 修复后 |
|---|---|---|
| `app.asar` | 24,474,018 B / 888 项（含 `node_modules/@cursor`、`zod`） | **102,409 B / 28 项** |
| `node_modules` 条目 | 有 | **0** |
| 应用可运行 | —（且 UI 缺失，见 P0-2） | `smoke:packaged` 17/17，`renderer` 指向 `app.asar\dist-renderer\index.html` |

---

## 6. 低成本项（P5 / P7 / P3 / S3 / S4）

- **P5 心跳**：`handleChat()` 在流式请求开始 1s 后强制 `ensureHeaders()`（先发 role 块），随后每 15s 写 `: ping\n\n`；
  `finally` 与客户端断开时清理定时器。1s 内失败的请求仍返回真实 HTTP 状态码（429/500/401 语义不被破坏）。
- **P7 重复计数**：`listModels()` 只抛错不再自行 `recordError`，统一由顶层 catch 计一次；测试断言失败一次后 `stats.errors === 1`。
- **P3 HEAD**：`/v1/models`、`/v1/models/{id}`、`/health` 接受 `GET|HEAD`，`respondJson(..., headOnly)` 只发头不发 body；测试断言 200 + 空 body。
- **S3 redact**：静态规则新增 `/\bkey_[A-Za-z0-9_-]{8,}/g → key_***`，`maskKey('key_…')` 也识别前缀；单测覆盖。
- **S4 控制端点**：只接受 `x-cursor-bridge-control` 头，**移除了 `?token=` 查询参数**；未配置控制令牌时仅允许「loopback + 无 Origin」的调用（独立 CLI 场景），
  shell 场景始终配置随机控制令牌。测试覆盖：无令牌 401、`?token=` 401、正确头 200、无控制令牌时带 Origin 401。

---

## 7. P0 / E2 渲染页路径 + 失败兜底

**改了什么**（`electron/main.ts`）

- `rendererEntry()` 改为 `join(app.getAppPath(), 'dist-renderer', 'index.html')`（不再用 `__dirname`，它在 `asarUnpack` 后指向 `app.asar.unpacked`）。
- preload 用「存在即用」的两条候选路径（unpacked 与 asar 都能工作）。
- 失败兜底：
  - `webContents.on('did-fail-load')`：记日志 + `win.show()` + 直接加载一个内联错误页（显示 code/description/url），**绝不静默隐藏窗口**；
  - `webContents.on('render-process-gone')`：记日志 + 显示窗口；
  - `loadFile()/loadURL()` 的 promise rejection 同样记日志 + 显示窗口；
  - `did-finish-load` 兜底 `show()`（即使 `ready-to-show` 没触发）。
- `electron/smoke.ts`：headless 自检新增 `renderer entry readable via app.getAppPath`（真实读取 index.html 并校验 `#app`/`assets/index-`）；
  UI 冒烟新增 `renderer loaded without did-fail-load` 与 `renderer url points at dist-renderer/index.html`。

---

## 8. P0-2 打包里没有 UI（现场「窗口空白/无窗口」的第二个真因）

**根因**（两次叠加，必须一起修）

1. **renderer 从未进包**：Vite 产物在 `dist/renderer`，而 electron-builder 的 `directories.output` 也是 `dist`，
   打包器会加 `!dist{,/**/*}` 把输出目录整体排除。修复前的 `app.asar` 只有 102 KB / 29 项，`dist/renderer` **一条都没有**。
   修复：Vite `outDir` 改为 `dist-renderer/`，`files` 改为 `dist-renderer/**/*`，`main` 用 `app.getAppPath()` 解析。
2. **路径解析错位**：`asarUnpack: dist-node/**/*` 让 `main.js` 从 `app.asar.unpacked` 运行，
   `__dirname/../../dist/renderer` 指向不存在的 `app.asar.unpacked/dist/renderer`。修复见 P0。

**怎么验的**

```powershell
node -e "const a=require('./node_modules/@electron/asar');const f=a.listPackage('dist/win-unpacked/resources/app.asar');console.log(f.length, f.filter(x=>x.includes('dist-renderer')), f.filter(x=>x.includes('node_modules')).length)"
# → 28 [ '\dist-renderer', '\dist-renderer\assets', ... '\dist-renderer\index.html' ] 0

npm run smoke:packaged
# → ok=true checks=17，其中 renderer entry readable via app.getAppPath —
#   ...\dist\win-unpacked\resources\app.asar\dist-renderer\index.html

# 再对 zip 解压产物重复一次：同样 17/17，renderer 指向 <解压目录>\resources\app.asar\dist-renderer\index.html
```

**启动面包屑（给真机排障用）**：`main.ts` 在 `app.whenReady()` 之前就开始写
`%LOCALAPPDATA%\CursorBridge\boot.log`（不可写时退回 `%TEMP%`），记录
`main-loaded`（含 appPath/argv/版本）、`single-instance-lock-*`、`waiting-for-ready`、`app-ready`、
`userdata-ready`、`renderer-finished-load` / `renderer-failed-load`。
实测（打包产物、mock）：

```
main-loaded {... "appPath":"...\resources\app.asar" ...}
single-instance-lock-acquired
waiting-for-ready
app-ready
userdata-ready {...}
```

> 说明：0x80000003 在真机上的根因见 §9（ACL），**不是** Electron 版本问题，因此**不降级 Electron**。

---

## 9. 运行位置：必须放在 DSH 工作区外（现场证据，非代码缺陷）

现场：双击 `dist\win-unpacked\CursorBridge.exe` 立即退出，`-2147483645 = 0x80000003`，无窗口；
复制到 `C:\Users\<user>\...` 后双击正常出窗口。

- 根因：DSH 给工作区目录加了拒绝 ACL（`Everyone:(CI)(DENY)(S,DC)` 一类），Chromium 沙箱进程在该目录创建
  AppContainer/缓存被拒（stderr：`Unable to move the cache: 拒绝访问 (0x5)`、`Gpu Cache Creation failed`）→ CHECK abort。
  用最小 Electron 程序做 A/B 可复现：同一份 Electron 43.3.0 在工作区目录里 `0x80000003`，在用户目录里正常。
- 处理：产物/解压目录复制到工作区外再运行（安装包默认装到 `%LOCALAPPDATA%\Programs`，天然在外）；
  临时排障可加 `--no-sandbox`（会关闭 Chromium 沙箱，代价见 docs/packaging.md §2.4）。
- 文档：`docs/packaging.md` §2.4「必须放在工作区外运行」；`pack.bat` 完成后打印同一提示。

---

## 10. 验证记录（本轮真实执行）

| 检查 | 命令 | 结果 |
|---|---|---|
| 类型检查（node/web/preload） | `npm run typecheck` | exit 0 |
| 网关契约 + 安全回归 | `npm test` | **30/30**（gateway 27 + cursor-backend 3） |
| mock 网关逐条契约 | `npm run verify:mock` | 22 项全 ✔（含 S1/S4/P3 新检查） |
| UI 构建 | `npm run build` | exit 0，`dist-renderer`（92.61 kB JS + 2.99 kB CSS） |
| 壳+网关 headless 自检 | `npm run smoke:headless` | 17/17，exit 0（baseUrl `127.0.0.1:47821`） |
| 打包目录 | `npm run package:nsis` / `package` / `package:zip` | 全部 exit 0（见 docs/packaging.md §1 hash） |
| 打包产物自检 | `npm run smoke:packaged` | 17/17，renderer 指向 `resources\app.asar\dist-renderer\index.html` |
| zip 解压自检 | `Expand-Archive` → `node scripts\smoke-packaged.mjs <解压>\CursorBridge.exe` | 17/17，exit 0 |
| 开窗自检 | `npm run smoke:plain` | **需普通桌面会话 + 工作区外**；受限会话会以退出码 2 明确提示（脚本内探测「管道 stdio 被禁」） |

> 关于「smoke:packaged 通过 ≠ 能开窗」：该脚本为了在受限会话里启动 Electron 会附加
> `--single-process --no-sandbox`，而且它执行的是 **headless** 自检（不创建窗口）。真正的开窗证据只能用
> `smoke:plain`（不加任何开关）或人工双击；这一点同时写进了 docs/packaging.md §2.4 / §5。

---

## 11. 变更文件

```
cursor_bridge/
├─ gateway/http-server.ts          # S1/S2/S4/P3/P5/P7
├─ gateway/cursor-backend.ts       # P1/P2 + sdkLoader 测试注入
├─ shared/redact.ts                # S3
├─ shared/protocol.ts              # GatewayState.token / tokenError
├─ electron/secrets.ts             # 本地令牌生成/持久化（S1）
├─ electron/gateway-host.ts        # apiToken 透传（S1）
├─ electron/config.ts              # 默认端口 47821（M3）
├─ electron/main.ts                # P0 路径+兜底、boot.log、令牌接线、child-process-gone
├─ electron/smoke.ts               # renderer 可解析检查、did-fail-load 断言、令牌
├─ src/views/DshView.vue           # 展示/复制本地令牌
├─ src/views/ChatView.vue          # P2 工具回填 + 90s 超时 + 令牌
├─ src/App.vue                     # 端口徽标
├─ electron-builder.yml            # K1 + renderer 目录
├─ vite.config.mjs                 # renderer 输出到 dist-renderer
├─ .gitignore                      # dist-renderer
├─ package.json                    # test 增加后端回归、smoke:plain
├─ scripts/verify-mock.mjs         # 带令牌 + S1/S4/P3 检查
├─ scripts/smoke-headless.mjs      # 自动补受限开关、清理旧结果、退出码
├─ scripts/smoke-packaged.mjs      # 清理旧结果
├─ scripts/smoke-plain.mjs         # 新增：非单进程开窗自检
├─ test/gateway.test.mjs           # S1/P3/P7/S3/S4 用例
├─ test/cursor-backend.test.mjs    # P1/P2 回归（fake SDK）
└─ docs/fixes.md / docs/packaging.md / README.md
```

## 12. 未做 / 后续

- **未降级 Electron**：现场根因是工作区 ACL（§9），不是版本兼容性。若将来换机器仍遇到 `main-loaded` 后就崩，
  再按「换 Electron 43.3.0 → 复跑 `smoke:plain` → 再打包」的顺序验证，不要静默改版本。
- 未做真实 Cursor 后端的端到端联调（无 key）；P1/P2 用 fake SDK 覆盖状态机，真实链路仍建议在 R1 冒烟时跑一次。
- `smoke:plain` 在本环境无法执行（沙箱 + 工作区 ACL 双重限制），需普通桌面会话在工作区外运行。

---

## 13. T8 优化批（P9 / M2 / M7 / P4 / 低优打包）

| 编号 | 状态 | 一句话 |
|---|---|---|
| P9 | 已修 + 测试 | 全局最多 4 路并发（可配），超出 429；`EventChannel` 队列软上限 4096 |
| M2 | 已修 + 测试 | mock 同会话锁，并发第二条 → 409 `SESSION_BUSY` |
| M7 | 已修 | 关窗隐藏到托盘；概览页醒目提示；托盘「退出」才停网关 |
| P4 | 已修 + 测试 | `max_tokens`/`temperature`/… → 501；非 text content part → 400 |
| P6 | 已修 + 测试 | `MODEL_NOT_FOUND` HTTP 404 + `not_found_error` |
| P10 | 已修 | 非流式 tool_calls 时 `message.content` 为 `null` |
| P8/S6 | 已修 | 4xx 记 warn 且不带 stack；5xx 仍 error |
| M4 | 已修 | 删除 `toolNames`/`lastError`/`runTimeoutMs` 与 `void basename` |
| K3 | 已修 | staging 迁到 `.staging/gateway`，不再占 `buildResources` |
| K4 | 已修 | 补 `build/icon.ico` |
| R1 | **未做** | 仍需真实 Cursor Key 冒烟 |
