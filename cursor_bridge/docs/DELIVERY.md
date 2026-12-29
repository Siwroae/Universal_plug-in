# 交付清单（Cursor Bridge v0.1.0）

> 本文件是"发版/交接"的事实清单：产物在哪、多大、SHA256 多少、跑哪条命令构建的、哪些验证做了、哪些没做。
> 全部数值都是在本仓库当前 `dist\` 上**实测**得到的（`Get-FileHash` / `Get-Item`），不是估的。

---

## 0. 一句话

**v0.1.0，Windows x64，三件产物（portable / zip / 安装包）都已真实构建成功并通过 headless 自检；未用真实 Cursor Key 做过端到端联调（见 §7 R1）。**

| 项 | 值 |
|---|---|
| 版本 | `0.1.0`（取自 `package.json`；`electron-builder.yml` 的 `productName: CursorBridge`） |
| 构建时间 | 2026-10-29 18:54–19:13（本地时间；各文件 mtime 见 §1） |
| 构建机 | Windows 10 (19045) x64 |
| 打包运行时 | Electron **45.1.0**（内置 Node **24.22.1**、Chromium 156.0.8078.49） |
| 打包器 | electron-builder **26.18.0**（Node-API 依赖，`npmRebuild: false`，无需 node-gyp） |
| 后端 SDK | `@cursor/sdk` **1.2.0** + 传递依赖 `@bufbuild/protobuf` / `@connectrpc/*` / `@statsig/js-client` / `zod@4.6.7` |
| 产物目录 | `cursor_bridge\dist\`（已在 `.gitignore`，不入库） |

---

## 1. 产物清单（三个交付物）

| 产物 | 大小（字节） | SHA256 | 构建时刻 | 用途 |
|---|---:|---|---|---|
| `dist\CursorBridge-0.1.0-win-x64.zip` | 173,399,522 | `f988c43a1428bc31213d86cfb35186deecb6706f9c2804f0dce6bb001185ef48` | 2026-10-29 19:00:37 | **推荐分发**：绿色包，解压即用，不经过 NSIS 自解压 |
| `dist\CursorBridge-Setup-0.1.0.exe` | 130,197,519 | `f0a6185f7154ecf86e4615342f8f685180ba531a8fe3a1746cf1211fef391198` | 2026-10-29 18:54:27 | NSIS 安装包（当前用户安装、可选目录、开始菜单/桌面快捷方式） |
| `dist\CursorBridge-0.1.0-portable.exe` | 115,576,571 | `f6d6b64a89af1ad2d0837b6942f6e5d125c2c9fc01a07304886129f45355ab23` | 2026-10-29 19:00:13 | 单文件便携版，每次启动自解压到 `%TEMP%\CursorBridge`，**首启约 35 秒** |

附带（不算交付物，排错/对照用）：

| 路径 | 大小 | SHA256 | 说明 |
|---|---:|---|---|
| `dist\win-unpacked\CursorBridge.exe` | 249,799,168 | `7f247ca1f4cc11c1ff30c3b0833ddaadecbafb56661041c833e7cd40ced49b55` | 未压缩目录版，冷启动约 0.5 s，`npm run package:dir` 产出 |
| `dist\win-unpacked\resources\app.asar` | 102,409 | — | 壳 + UI（28 个条目，含 `dist-renderer/index.html`，**0 条 node_modules**） |
| `dist\win-unpacked\resources\gateway\` | 38.5 MB / 1,966 文件 | — | 网关 + 生产依赖（`dist-node\gateway\server.js`、`@cursor/sdk-win32-x64\bin\rg.exe`、`…\cursorsandbox.exe`、两枚 N-API `.node`） |

### 校验（复制即用）

```bat
certutil -hashfile "dist\CursorBridge-0.1.0-win-x64.zip" SHA256
certutil -hashfile "dist\CursorBridge-Setup-0.1.0.exe" SHA256
certutil -hashfile "dist\CursorBridge-0.1.0-portable.exe" SHA256
```

```powershell
Get-FileHash dist\CursorBridge-0.1.0-win-x64.zip -Algorithm SHA256 | Format-List
```

> **重建后 hash 一定会变**（NSIS 写入时间戳、zip 内含生成序），只有"同一份文件"比对才有意义。
> 换版本号后文件名里的 `0.1.0` 也会跟着变。

### 构建命令（复现）

```powershell
cd cursor_bridge
pack.bat            # = portable + 顺手产出 zip（失败不阻断主产物）
pack.bat nsis       # 安装包
pack.bat zip        # 只出绿色包（需要先有 dist\win-unpacked）
pack.bat check      # 只做环境自检
```

或等价 npm 命令：`npm run package` / `package:nsis` / `package:zip` / `package:dir`。
首次构建需联网拉 Electron（约 158 MB）与 NSIS/winCodeSign/7zip 工具；离线用 `ELECTRON_DIST` + `ELECTRON_BUILDER_CACHE`（见 README §7）。

---

## 2. 交付给最终用户的最小集合

1. **`CursorBridge-0.1.0-win-x64.zip`**（或安装包 / portable，三选一）
2. [README.md](../README.md) —— 安装、首次配置、限制、常见问题（**页首有"不要放在 DSH 工作区里运行"的头号坑**）
3. [docs/dsh-integration.md](dsh-integration.md) —— DSH 接入逐步指南
4. 本文件 —— 版本、校验值、已知限制

用户拿到后的最短路径：解压到**工作区外** → 打开 → 粘贴 Cursor API Key → 「接入 DSH」页复制三项 → DSH 里选「自定义模型 API」填好。

---

## 3. 产物里有什么 / 没有什么

**有**：Electron 运行时、壳（`dist-node/electron/*`）、UI（`app.asar!dist-renderer/*`）、网关（`resources/gateway`）、`@cursor/sdk` 及其原生资产（`rg.exe`、`cursorsandbox.exe`、两枚 `binding.node`）。

**没有**（有意为之，且已核查）：

| 项 | 状态 | 依据 |
|---|---|---|
| Cursor API Key / 本地令牌 / 任何密钥 | **无** | 密钥只在首次运行时由 DPAPI 写入 `%APPDATA%\cursor-bridge\`；代码里只有 `maskKey` 与测试用的假串 |
| `.env` / `secrets.bin` / 私钥 | **无** | T3 的 security-scan：`secrets=0 / privateKeys=0 / envFiles=0` |
| 重复的 `node_modules`（asar 内） | **无** | K1 已修：`app.asar` 28 个条目里 0 条 `node_modules`；生产依赖只随 `resources/gateway` 发一份（此前重复约 23 MB） |
| 源码/开发依赖（vue、vite、typescript…） | **无** | `files` 只收 `dist-*`；asar 102 KB |
| 代码签名 | **无** | 未购买证书，首次运行有 SmartScreen 提示 |

运行期新增的路径（不随产物走）：

| 路径 | 内容 |
|---|---|
| `%APPDATA%\cursor-bridge\secrets.bin` | Cursor API Key（DPAPI 密文） |
| `%APPDATA%\cursor-bridge\gateway-token.bin` | 本地令牌（DPAPI 密文，`/v1/*` 鉴权用） |
| `%APPDATA%\cursor-bridge\config.json` | 默认模型、端口偏好（默认 47821） |
| `%APPDATA%\cursor-bridge\logs\cursor-bridge.log` | 脱敏日志 |
| `%LOCALAPPDATA%\CursorBridge\boot.log` | 启动面包屑（窗口创建前崩溃也能定位） |
| `%TEMP%\CursorBridge\` | 仅 portable 的自解压目录 |

> `%APPDATA%` 是 **Roaming**（Electron `app.getPath('userData')` 的实测值：`C:\Users\<你>\AppData\Roaming\cursor-bridge`）。

---

## 4. 运行产物前必须知道的两条

1. **复制到 DSH 工作区外再运行**（`D:\work\Universal_plug-in` 这类目录有拒绝 ACL → Chromium 沙箱建缓存失败 → 退出码 `0x80000003`、无窗口）。详见 [README 页首](../README.md) 与 [packaging.md §2.4](packaging.md)。
2. **portable 在个别机器上会报 `Error writing temporary file`**（NSIS 写 `%TEMP%` 失败）→ 换 zip 或安装包，功能完全一致。排查见 [packaging.md §3](packaging.md)。

---

## 5. 本次交付的验证状态（可复跑）

| 检查 | 命令 | 结果 |
|---|---|---|
| 类型检查 | `npm run typecheck` | exit 0 |
| 单测 | `npm test` | **30/30** 通过（网关契约 + 后端状态机，mock） |
| mock 契约 | `npm run verify:mock` | 22 项全过（含令牌/CORS/HEAD/SSE/usage/tool_calls） |
| 壳 + 网关（headless） | `npm run smoke:headless` | 17/17，baseUrl `http://127.0.0.1:47821` |
| 打包后 headless | `npm run smoke:packaged` | 17/17（对 `dist\win-unpacked\CursorBridge.exe`） |
| zip 解压后 headless | `Expand-Archive` → `node scripts\smoke-packaged.mjs <解压目录>\CursorBridge.exe` | 17/17 |
| 鉴权/CORS（独立复核） | T8 探针 | 26/26；无令牌 401、错令牌 401、正确令牌 200，foreign Origin 403 |
| 体积 | `@electron/asar listPackage` | `app.asar` 102,409 B / 28 项，`node_modules` 0 条 |
| 窗口真渲染 | `npm run smoke:plain` | **未完成**：需普通桌面会话 + 工作区外（受限会话如实 exit 2） |
| 真实 Cursor 后端 | — | **未完成**：无 key，见 §7 R1 |

---

## 6. 已知限制（用户可感知）

1. 这是 **agent 语义**，不是纯模型：更慢、token 更多、可能多步/调用工具。
2. 无 `/v1/embeddings`、`/v1/responses`、图片/音频/文件、`n>1`、强制 `tool_choice` → `501`。
3. `max_tokens` / `temperature` / `top_p` **不生效**（静默忽略）。
4. 会话只存在网关进程内存：重启、换 key、清空会话、空闲 30 分钟、64 会话 LRU 后失效（下一轮重建 agent，首轮更慢）。
5. 同一会话串行；并发第二条 `409 SESSION_BUSY`。
6. 只监听 `127.0.0.1`：WSL2/容器里的客户端访问不到；不支持局域网。
7. portable 首启约 35 秒（自解压），且受 `%TEMP%`/杀软影响。
8. 产物未签名（SmartScreen 提示）。
9. 体积较大（110–170 MB，Electron 本体为主）；`app.asar` 已从 24.4 MB 瘦到 102 KB，但网关侧 38.5 MB 仍是必需成本。
10. `@cursor/sdk` 自带 analytics/Statsig 外发面（README §5 已披露）。

---

## 7. 后续项

### R1（**发布门禁**，必须做一次）

真实 Cursor Key 下的端到端冒烟 —— 目前 `CursorBackend` 的每个 SDK 交互点只有类型检查证据，没有运行证据。逐项确认（出自 [review.md §8](review.md)）：

1. `Cursor.models.list({ apiKey })` 返回的 `id` / `displayName` / `aliases` 形状与我们映射一致；
2. `Agent.create({ model: { id }, apiKey, tools: ['mcp'], local: { cwd, settingSources: [] } })` 被接受（`systemPrompt` 需账号白名单，代码已规避）；
3. `agent.send(text, { model, local: { customTools } })` 能跑通，`customTools[].execute(args, ctx)` 真被调用、`args` 已是对象；
4. `run.stream()` 的消息类型与 `gateway/cursor-backend.ts` 的假设一致（`assistant` / `tool_call` / `usage` / `status`，尤其 `message.message.content[].type === 'text'`）；
5. `run.cancel()` 的实际时延（决定中止后重发的窗口大小）；
6. `AgentBusyError` 的 `name` 与我们映射 409 的判据一致；
7. `tools: ['mcp']` 确实把 shell/文件工具排除在 executor 之外（README 的安全承诺）。

建议做法：Cursor Bridge 里保存真实 Key →「测试对话」页跑 3 轮（普通问答 / 长回答 / 带工具）→ 再去 DSH 发一条 → 把结果补进 `docs/verification.md`。

### 其它（非阻塞）

- 窗口/UI 的真渲染与交互（点击、滚动、复制）尚未自动化，需普通桌面会话人工过一遍（`npm run smoke:plain` + 手动）。
- `CursorBackend` 零单测覆盖（无 `sdkFactory` 注入接缝）；mock 未模拟 `409 SESSION_BUSY`（该契约无测试）。
- 壳里「概览」页的 DSH 提示已改为必须填写「接入 DSH」页的本地令牌，与令牌鉴权一致。
- 体积可再瘦：`@cursor/sdk` 的 `dist/cjs` 若确认不用可排除（约 9 MB）。
- 未做 fuzz/压力测试（超长 SSE、大量并发会话、断线重连风暴）。

---

## 8. 回收 / 清理

```powershell
# 产物（可随时重新构建）
Remove-Item -Recurse -Force dist

# 本机运行数据（会丢密钥与令牌）
Remove-Item -Recurse -Force "$env:APPDATA\cursor-bridge"
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\CursorBridge"
Remove-Item -Recurse -Force "$env:TEMP\CursorBridge"
```

> 卸载安装包版本时，`deleteAppDataOnUninstall: false`，所以 `%APPDATA%\cursor-bridge`（含密钥）**不会被自动删除**，需要按上面的命令手动清理。
