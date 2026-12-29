# 实现自检记录（T2，归档原文）

> 归档说明：本文件是 T2 实现者的自检记录，原文未改动，仅加本段说明。
> T3 的**独立**验证结论见 [verification.md](./verification.md)（不采信本文件的自测结果，全部重新执行）。

> 环境：Windows 10 19045 x64 / Node v26.3.0 / npm 11.16.0 / Electron 45.1.0（内置 Node 24.22.1、Chromium 156）
> 全部命令都在 `D:\work\Universal_plug-in\cursor_bridge` 下执行，输出为真实结果（不含任何真实 Cursor API Key）。
> 该会话是**受限沙箱**：禁止带管道的子进程（`spawn EPERM`）、AppData 不可写、Chromium 无法创建窗口。下面的「限制」一节逐条给出边界证据。

## 1. 结果总览

| # | 检查 | 命令 | 结果 |
|---|---|---|---|
| 1 | 类型检查（主进程+网关 / 渲染进程 / preload） | `npm run typecheck` | ✅ exit 0 |
| 2 | 网关契约测试（mock 模式） | `npm test` | ✅ 21/21 pass |
| 3 | 构建（网关+主进程、UI） | `npm run build` | ✅ exit 0，`dist/renderer` 产出 |
| 4 | mock 网关逐条契约 | `npm run verify:mock` | ✅ 15/15 checks，`all checks passed` |
| 5 | Electron 壳 + 网关子进程 headless 自检 | `npm run smoke:headless` | ✅ 16/16 checks，exit 0 |
| 6 | 打包目录（asar + extraResources + staged node_modules） | `npm run package:dir` | ✅ `dist/win-unpacked` 产出 |
| 7 | 打包产物 headless 自检 | `npm run smoke:packaged` | ✅ 16/16 checks，exit 0 |
| 8 | portable 单文件 exe | `npm run package` | ⚠️ 仅在最后一步归档失败（沙箱禁止管道子进程），见 §5 |

## 2. 类型检查

```
> npm run typecheck
typecheck:node   tsc -p tsconfig.node.json --noEmit        ✔
typecheck:web    vue-tsc -p tsconfig.web.json --noEmit      ✔
typecheck:preload tsc -p tsconfig.preload.json --noEmit     ✔
exit 0
```

覆盖范围：`gateway/**`、`electron/**`、`shared/**`（strict + noUnusedLocals）、`src/**`（含 `.vue` 的 SFC 类型检查）、`electron/preload.cjs`（`checkJs`）。

## 3. 网关契约测试（21 条，`npm test`）

```
✔ gateway contract (mock mode)          (639 ms)
✔ configuration and redaction           (8 ms)
ℹ tests 21  pass 21  fail 0
```

逐条覆盖：

1. `/health` 模式/端口/计数；
2. `/v1/models` 形状 + 单模型 + 未知模型 404；
3. 非流式内容公式 `MOCK<roles>:<hash8>` 与 usage 公式；
4. 缺省模型回退、未知模型 400 `MODEL_NOT_FOUND`；
5. SSE 分片 ≥4、`id` 恒定、`finish_reason:stop`、usage 分片、`[DONE]`；
6. 空 messages / 非法 role / 末条 assistant / 非法 JSON → 400；
7. `TRIGGER_429`（含 `Retry-After: 1`）、`TRIGGER_500`、`TRIGGER_401`；
8. `TRIGGER_TIMEOUT`：先 1 个分片再 `TIMEOUT`；
9. 501：`/v1/embeddings`、`/v1/responses`、强制 `tool_choice`、`n=2`；未知路径 404；
10. CORS 预检 204；
11. 工具桥：非流式/流式 `tool_calls`、`finish_reason:tool_calls`、工具结果回到 `roleSeq`；
12. 本地令牌 401 / 正确令牌 200 / `/health` 开放；
13. 控制端点 `/internal/config` 令牌校验 + 默认模型热更新；
14. 客户端中断 → `cancelledRuns` 递增；
15. 并发流隔离（id 不串、`peakActiveRuns ≥ 2`）；
16. 200 KB 输入不截断；
17. mock 模式不读 `CURSOR_API_KEY`（env Proxy 陷阱）+ 源码扫描；
18. CLI/env 解析；
19. 日志脱敏 + `maskKey`；
20. 会话键稳定性（hint / 开场哈希 / 换模型）；
21. preload 通道名与 `shared/protocol.ts` 不漂移。

## 4. UI 构建与 mock 全链路

```
vite v7.3.7 building client environment for production...
✓ 18 modules transformed.
dist/renderer/index.html                  0.70 kB │ gzip: 0.40 kB
dist/renderer/assets/index-Bc0wg8ZI.css   2.77 kB │ gzip: 0.99 kB
dist/renderer/assets/index-D3XsgL5D.js   90.40 kB │ gzip: 33.22 kB
✓ built in 3.01s
[build-ui] renderer built into dist/renderer
```

`npm run verify:mock`（真实 HTTP 网关 + MockBackend）：

```
✔ health mode=mock            ✔ models list 2 items
✔ non-stream completion MOCKuser:ad4843ba
✔ usage mapping {"prompt_tokens":4,"completion_tokens":5,"total_tokens":9}
✔ sse streaming               ✔ sse chunks >= 3   ✔ sse content matches non-stream
✔ sse finish_reason stop      ✔ sse [DONE]
✔ rate limit mapping retry-after=1   ✔ server error mapping
✔ model_not_found -> 400      ✔ unsupported endpoint -> 501
✔ stats counters {"requests":5,"errors":4,...}
all checks passed
```

`npm run smoke:headless`（Electron 壳 → `electron.exe + ELECTRON_RUN_AS_NODE=1` 子进程 → 真实 HTTP/SSE）：

```
✔ gateway running             ✔ gateway base url — http://127.0.0.1:64593
✔ health ping                 ✔ health mode — mock
✔ models list — 2 model(s)    ✔ non-stream completion — MOCKuser:75eba68c
✔ usage present               ✔ sse content-type  ✔ sse chunks — 6
✔ sse done marker             ✔ sse content matches — 17 chars
✔ sse finish reason           ✔ sse usage chunk
✔ unsupported endpoint -> 501 ✔ shell log ring buffer — 20 line(s)
✔ child log forwarding skipped (inherited stdio)
result ok=true checks=16      exit 0
```

## 5. 打包

`npm run package:dir`（受限会话里需要 `ELECTRON_DIST` + `ELECTRON_BUILDER_CACHE` + `CURSOR_BRIDGE_SKIP_RCEDIT=1`）：

```
• using custom electronDist zip file  zipFile=…/electron-v45.1.0-win32-x64.zip
• skipped dependencies rebuild  reason=npmRebuild is set to false
• using manual traversal of node_modules to build dependency tree
• executable resource editing and code signing skipped
dist/win-unpacked/CursorBridge.exe            ✔
dist/win-unpacked/resources/app.asar          ✔ (24.4 MB，含 dist/renderer + dist-node)
dist/win-unpacked/resources/gateway/dist-node/{gateway,shared}      ✔
dist/win-unpacked/resources/gateway/dist-node/node_modules/@cursor ✔ (含 rg.exe / cursorsandbox.exe / *.node)
dist/win-unpacked/resources/gateway/dist-node/node_modules/@cursor/sdk-win32-x64/bin/rg.exe → True
```

`npm run smoke:packaged`（直接跑打包后的 `CursorBridge.exe`，`app.isPackaged=true`，网关入口解析到 `resources/gateway/dist-node/gateway/server.js`）：

```
[smoke:packaged] ... dist\win-unpacked\CursorBridge.exe --single-process --disable-gpu --no-sandbox ...
[smoke:packaged] ok=true checks=16 baseUrl=http://127.0.0.1:65172
✔ gateway running ✔ health ping ✔ models list ✔ non-stream completion ✔ sse …（同 §4 的 16 条）
exit 0
```

`npm run package`（portable 单文件）在受限会话里只能走到最后一步：

```
• building  target=portable file=dist\CursorBridge-0.1.0-portable.exe
⨯ spawn EPERM  at execFile (builder-util/util.ts:152) … NsisTarget.buildAppPackage
```

原因：NSIS 打包用 `execFile` 起 7za/makensis（管道子进程），本沙箱禁止。**普通 Windows 会话无此限制**，同一条命令即可产出 `dist\CursorBridge-0.1.0-portable.exe`。

## 6. 已定位的环境限制（非产品缺陷）

| 限制 | 证据 | 影响 | 对策 |
|---|---|---|---|
| 禁止带管道 stdio 的子进程 | `spawn EPERM`（esbuild / 7za / npm 收集 / `node --test`） | 构建与归档步骤 | `scripts/build-ui.mjs` + `vite.config.mjs` 用 TS compiler API 与自写 define 处理；`npm test` 直接跑测试文件；`smoke:*` 用继承 stdio；portable 归档留给普通会话 |
| AppData / electron zip 缓存不可写 | `EPERM: mkdir C:\Users\…\AppData\Local\electron\Cache\…` | electron 下载 | `ELECTRON_DIST` 指向本地 zip；`ELECTRON_BUILDER_CACHE` 指向工作区 |
| 重写 exe 资源失败 | `UNKNOWN: unknown error, open dist\win-unpacked\CursorBridge.exe` | 图标/版本信息 | `CURSOR_BRIDGE_SKIP_RCEDIT=1`（本质是签名/资源编辑，普通会话可保留默认） |
| Chromium 无法创建窗口 | 最小 `BrowserWindow` 探针（`electron.exe` + `--single-process --disable-gpu --no-sandbox`）以 `0x80000003` 退出，无任何日志；换多组 Chromium 开关仍崩溃 | **无法在沙箱内验证界面渲染与截图** | 界面相关断言（`#app` 挂载、显示「运行中」、`capturePage` 截图）已写进 `electron/smoke.ts` 的完整 smoke：在普通会话用 `CURSOR_BRIDGE_SMOKE=1 npm start -- --disable-gpu` 触发，产物 `ui.png` + `smoke-result.json` |

## 7. 界面验证的交接清单（给验证方）

普通 Windows 会话里执行：

```powershell
cd cursor_bridge
npm run build
$env:CURSOR_BRIDGE_MOCK='1'
npm start                     # 打开窗口
# 或者一次性自动化：截图 + UI 断言 + 网关/SSE 自检
$env:CURSOR_BRIDGE_SMOKE='1'
$env:CURSOR_BRIDGE_SMOKE_OUT="$PWD\..\.tmp_run\smoke-ui"
npm start
# 产物：.tmp_run\smoke-ui\ui.png 与 smoke-result.json（checks 里含 "renderer mounted" / "ui shows running gateway" / "screenshot captured"）
```

需要肉眼确认的点：概览状态灯/端口/计数、模型列表可拉取并设默认、测试对话流式渲染、日志页脱敏且可复制、接入 DSH 页的 baseURL/占位 key 一键复制。

真实 key 联调（可选）：保存 Cursor API Key → 概览显示 `sk-…末4位` → 「模型列表」拉到真实模型 → 「测试对话」问一句 → DSH 里填 baseURL + `cursor-bridge-local` 验证。

## 8. 安全相关自检

- 仓库里没有任何真实 key：`secrets.bin` 只在 `userData`（DPAPI 密文）；测试与脚本用的都是假 key 或 mock。
- `.gitignore` 覆盖 `node_modules/`、`dist/`、`dist-node/`、`build/gateway/`、日志、`secrets*.json`、`.env*`。
- 日志脱敏有单测：`sk-live-secret-9876`、`sk-other-key-1234`、`Bearer abcdefghijklmnop` 均被替换；`maskKey('sk-abcdefgh1234') === 'sk-…1234'`。
- 网关拒绝非 loopback 绑定（`createGatewayServer.listen()` 主动抛错），并有单测覆盖本地令牌 401。
