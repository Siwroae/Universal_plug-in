# Cursor Bridge — 独立验证报告（T3）

> 验证人：T3（独立验证，不采信实现者自测；T2 的自检原文归档在 [verification-implementer.md](./verification-implementer.md)）
> 日期：2026-10-29
> 环境：Windows 10 19045 x64 / Node v26.3.0 / npm 11.16.0 / Electron 45.1.0（内置 Node 24.22.1、Chromium 156）
> 工作目录：`D:\work\Universal_plug-in\cursor_bridge`；npm 一律 `--cache D:\work\Universal_plug-in\.tmp_run\npm-cache`
> 验证脚本全部放在 `D:\work\Universal_plug-in\.tmp_run\verify\`（工作区临时目录，不入库），本轮没有改动任何产品源码。

## 0. 结论

**PASS** —— 核心链路（依赖安装 → 类型检查 → 单测 → 构建 → mock 网关契约 → portable exe 产出 → 打包产物冷启动 → 安全底线）全部独立复现通过。

两项**环境受限项**（DSH 沙箱限制，非产品缺陷；已给出复现命令与替代证据）：

| # | 受限项 | 事实 | 替代验证 |
|---|---|---|---|
| E1 | `npm run package` 原样执行在本沙箱失败 | NSIS 归档用管道子进程 → `spawn EPERM`，退出码 1（§3.1 原文） | 同一条 electron-builder 流水线、仅把子进程 stdio 重定向到文件后 **exit 0**，真实产出 `dist/CursorBridge-0.1.0-portable.exe`（§3.2），并完成冷启动与全链路 HTTP 校验（§3.3） |
| E2 | 无法验证窗口/界面渲染 | 创建 BrowserWindow 时 Chromium 以 `0x80000003` 退出（§3.4） | 打包版 HTTP/SSE 全通 + `npm run smoke:packaged` 16/16；界面断言需普通 Windows 会话（命令见 §5） |

四项**非阻塞观察**（不影响验收，见 §6）：asar 内重复携带 `@cursor/sdk`；staged gateway 含第三方源码/测试与 `.d.ts.map`；便携版冷启动 35.3s（自解压 110MB）；真实 Cursor 后端无法在本沙箱联调。

## 1. 依赖安装、类型检查、单测、构建

### 1.1 干净安装（从空 `node_modules` 开始）

先把原 `node_modules` 整体移出仓库（`mv node_modules ../.tmp_run/node_modules.t2bak`），确认 `node_modules` 不存在后执行：

```powershell
npm.cmd ci --ignore-scripts --cache D:\work\Universal_plug-in\.tmp_run\npm-cache --no-audit --no-fund
```

```
added 359 packages in 22s
NPM_CI_IGNORESCRIPTS_EXIT=0 elapsed=23.5s
```

`--ignore-scripts` 是沙箱必需项，不是产品要求：**默认**的 `npm ci` 在生命周期脚本阶段被杀：

```
npm error code EPERM
npm error syscall spawn
npm error Error: spawn EPERM
npm error     at ChildProcess.spawn (node:internal/child_process:440:11)
npm error     at D:\Program Files\nodejs\node_modules\npm\node_modules\@npmcli\arborist\lib\arborist\rebuild.js:341:17
NPM_CI_EXIT=-4048 (0xFFFFF034)
```

因为 lifecycle 脚本被禁，`electron` 的 dist 需手动补齐（zip 用 T1 已下载的官方包，未联网）：

```powershell
Expand-Archive -LiteralPath .tmp_run\spike\.tmp_run_download\electron-v45.1.0-win32-x64.zip `
               -DestinationPath node_modules\electron\dist -Force      # 8.2s
Set-Content node_modules\electron\path.txt -Value 'electron.exe' -NoNewline
node_modules\electron\dist\electron.exe -e "console.log(process.versions)"   # ELECTRON_RUN_AS_NODE=1
```

```
electron 45.1.0  node 24.22.1  modules 150
electron.exe = 249,798,656 B；@cursor/sdk 1.2.0；@cursor/sdk-win32-x64 1.2.0；vite 7.3.7；vue 3.5.44；vue-tsc 3.3.13；typescript 5.9.3；electron-builder 26.18.0；zod 4.6.7
```

### 1.2 `npm run typecheck`

```powershell
npm.cmd run typecheck --cache D:\work\Universal_plug-in\.tmp_run\npm-cache
```

```
> npm run typecheck:node      (tsc -p tsconfig.node.json --noEmit)
> npm run typecheck:web       (vue-tsc -p tsconfig.web.json --noEmit)
> npm run typecheck:preload   (tsc -p tsconfig.preload.json --noEmit)
TYPECHECK_EXIT=0 elapsed=14.4s
```

### 1.3 `npm test`

```powershell
npm.cmd test --cache D:\work\Universal_plug-in\.tmp_run\npm-cache
```

```
✔ gateway contract (mock mode) (689 ms)
✔ configuration and redaction (5 ms)
ℹ tests 21  pass 21  fail 0
TEST_EXIT=0 elapsed=6.9s
```

### 1.4 `npm run build`

```powershell
npm.cmd run build --cache D:\work\Universal_plug-in\.tmp_run\npm-cache
```

```
[build-ui] esbuild is unavailable (EPERM); vite.config.mjs substitutes the define values in-process instead.
✓ 18 modules transformed.
dist/renderer/index.html                  0.70 kB │ gzip: 0.40 kB
dist/renderer/assets/index-Bc0wg8ZI.css   2.77 kB │ gzip: 0.99 kB
dist/renderer/assets/index-D3XsgL5D.js   90.40 kB │ gzip: 33.22 kB
BUILD_EXIT=0 elapsed=11.2s
```

构建产物额外核查（`grep` 计数，均为 0，说明 define 没有被漏替换）：

```
process.env.NODE_ENV -> 0
__VUE_OPTIONS_API__ -> 0
__VUE_PROD_DEVTOOLS__ -> 0
__VUE_PROD_HYDRATION_MISMATCH_DETAILS__ -> 0
import.meta.env -> 0
```

`dist/renderer/index.html` 带 CSP（`default-src 'self' file:`、`script-src 'self' file:`，无 `unsafe-eval`；`connect-src` 只允许 `http://127.0.0.1:*`）。

## 2. mock 网关独立契约（34 项，全部通过）

脚本：`.tmp_run/verify/gw-contract-t3.mjs`（自己写的，不引用产品测试；期望值按文档公式从前端入参独立重算）。
启动方式：`node dist-node/gateway/server.js --mock --port 0 --ready-file … --log-file …`，环境变量故意注入 `CURSOR_API_KEY=sk-t3-verify-sentinel-DO-NOT-LEAK-9f3a2b1c`。

```powershell
node .tmp_run\verify\gw-contract-t3.mjs
```

```
[t3] gateway ready on http://127.0.0.1:51559 mode=mock pid=7860
PASS  /health returns 200 — status=200
PASS  /health reports ok + mock + loopback — {"status":"ok","mode":"mock","host":"127.0.0.1","port":51559}
PASS  /healthz alias returns 200
PASS  /v1/models returns OpenAI list with mock models — ids=cursor-composer-2,cursor-auto
PASS  /v1/models/{id} returns a single model — id=cursor-auto
PASS  unknown model id -> 404 + OpenAI error — status=404 code=NOT_FOUND
PASS  non-stream completion has OpenAI response shape — id=chatcmpl-91651b976adb48c18ae0a17a object=chat.completion finish=stop
PASS  non-stream content follows documented mock formula — got="MOCKsystemuser:8b435c85" expected="MOCKsystemuser:8b435c85"
PASS  non-stream usage matches documented formula — got={"prompt_tokens":13,"completion_tokens":6,"total_tokens":19} expected=same
PASS  streaming response uses text/event-stream — status=200 content-type=text/event-stream; charset=utf-8
PASS  every SSE line is `data: <valid JSON>` (or [DONE]) — json=6 bad=0
PASS  stream chunks carry one stable id and object chat.completion.chunk — ids=1 object=chat.completion.chunk
PASS  streamed content equals the non-stream content — got="MOCKsystemuser:8b435c85" chunks=3
PASS  stream ends with finish_reason=stop — finish reasons=stop
PASS  stream sends a usage chunk (include_usage) — usage={"prompt_tokens":13,"completion_tokens":6,"total_tokens":19}
PASS  stream terminates with data: [DONE] — last=[DONE]
PASS  tools[] request yields OpenAI tool_calls — finish=tool_calls name=read_file args={"path":"/tmp/x"}
PASS  tool call arguments are valid JSON — args={"path":"/tmp/x"}
PASS  tool result continues the same conversation with text — status=200 content="MOCKuserassistanttool:1de7245c"
PASS  empty messages -> 400 with OpenAI error + INVALID_REQUEST — body={"error":{"message":"`messages` must be a non-empty array","type":"invalid_request_error","param":null,"code":"INVALID_REQUEST"}}
PASS  unknown role -> 400 with OpenAI error + INVALID_REQUEST
PASS  trailing assistant message -> 400 with OpenAI error + INVALID_REQUEST
PASS  unknown model -> 400 with OpenAI error + MODEL_NOT_FOUND — body={"error":{...,"hint":"known models: cursor-composer-2, cursor-auto"}}
PASS  malformed JSON body -> 400 OpenAI error
PASS  /v1/embeddings -> 501 NOT_SUPPORTED with OpenAI error
PASS  unknown path -> 404 OpenAI error — body={"error":{"message":"GET /v1/does-not-exist is not supported","type":"not_found_error",...,"code":"NOT_FOUND"}}
PASS  ready payload + /health advertise 127.0.0.1 only — ready.host=127.0.0.1
PASS  gateway is not reachable on any non-loopback interface — 192.168.4.243:51559 connected=false reason=timeout | 172.18.144.1:51559 connected=false reason=timeout
PASS  gateway IS reachable on 127.0.0.1 — connected=true
PASS  netstat shows exactly one LISTENING socket on 127.0.0.1:<port> —   TCP    127.0.0.1:51559        0.0.0.0:0              LISTENING       7860
PASS  gateway refuses to bind a non-loopback host (--host 0.0.0.0) — exit=1
       stderr: cursor-bridge gateway failed to start: Error: refusing to bind 0.0.0.0: only loopback addresses are allowed
PASS  mock mode writes a log file — 8246 bytes
PASS  CURSOR_API_KEY sentinel never reaches the gateway log — sentinel in log=false
PASS  sentinel key never appears in any HTTP response — len=3041

[summary] checks=34 pass=34 fail=0
GW_CONTRACT_EXIT=0
```

要点：
- 非流式/流式内容都等于文档公式 `MOCK<roleSeq>:<sha256(lastUser)[0..8]>`（独立用 node `crypto` 重算）；
- usage 与公式 `ceil(chars/4)` 一致；
- `tools[]` → `tool_calls`（`finish_reason=tool_calls`，arguments 是合法 JSON），补 `role:tool` 后同会话继续返回文本；
- 所有错误都是 OpenAI 形状 `{error:{message,type,param,code}}` 且带 `X-Cursor-Bridge-Code`；
- **仅监听 127.0.0.1**：`netstat` 只有一条 `127.0.0.1:<port> LISTENING`，局域网地址连不通，而 `--host 0.0.0.0` 直接拒绝启动。

## 3. 打包与 portable exe

### 3.1 `npm run package`（沙箱内原样执行：失败，原文照贴）

```powershell
$env:ELECTRON_DIST='…\electron-v45.1.0-win32-x64.zip'
$env:ELECTRON_BUILDER_CACHE='D:\work\Universal_plug-in\.tmp_run\eb-cache'
$env:CURSOR_BRIDGE_SKIP_RCEDIT='1'
npm.cmd run package --cache D:\work\Universal_plug-in\.tmp_run\npm-cache
```

```
[stage-gateway] staged 8 package(s), 38.4 MB → D:\work\Universal_plug-in\cursor_bridge\build\gateway
[stage-gateway] packages: @cursor/sdk, zod, @bufbuild/protobuf, @connectrpc/connect, @connectrpc/connect-web, @statsig/js-client, @cursor/sdk-win32-x64, @statsig/client-core
  • packaging       platform=win32 arch=x64 electron=45.1.0 appOutDir=dist\win-unpacked
  • node module collection failed, trying next search directory/approach  pm=npm searchDir=… error=spawn EPERM
  • using manual traversal of node_modules to build dependency tree
  • building        target=portable file=dist\CursorBridge-0.1.0-portable.exe archs=x64
  ⨯ spawn EPERM     failedTask=build stackTrace=Error: spawn EPERM
    at ChildProcess.spawn (node:internal/child_process:440:11)
    at execFile (node:child_process:349:17)
    at …\builder-util\src\util.ts:152:13
    at archive (…\app-builder-lib\src\targets\archive.ts:280:17)
    at NsisTarget.buildAppPackage (…\app-builder-lib\src\targets\nsis\NsisTarget.ts:217:5)
PACKAGE_EXIT=1 elapsed=30s
```

即：asar、资源收集、win-unpacked 全部成功，只在 NSIS 的 7za 归档（`execFile` + 管道）处被沙箱拒绝。与实现者自检结论一致，本轮独立复现。

### 3.2 受限会话下真实产出 portable exe（exit 0）

同一个 electron-builder 流水线，只把子进程 stdio 从管道改为文件（验证用 shim：`node --import .tmp_run/verify/unpipe.mjs`，不改产品代码、不改构建配置）：

```powershell
node --import "file:///D:/work/Universal_plug-in/.tmp_run/verify/unpipe.mjs" `
     node_modules\electron-builder\cli.js --win portable `
     --config.electronDist=D:/work/Universal_plug-in/.tmp_run/spike/.tmp_run_download/electron-v45.1.0-win32-x64.zip `
     --config.win.signAndEditExecutable=false
```

```
  • building        target=portable file=dist\CursorBridge-0.1.0-portable.exe archs=x64
  • no code signing certificate configured, signing is skipped  path=dist\CursorBridge-0.1.0-portable.exe
PACKAGE_UNPIPE_EXIT=0 elapsed=303.6s
PORTABLE: 115892637 bytes (110.5 MB)
```

产物清单：

| 产物 | 大小 |
|---|---|
| `dist/CursorBridge-0.1.0-portable.exe` | 115,892,637 B（110.5 MB） |
| `dist/win-unpacked/CursorBridge.exe` | 249,799,168 B（238.2 MB） |
| `dist/win-unpacked/resources/app.asar` | 24,474,018 B（888 条目） |
| `dist/win-unpacked/resources/gateway/`（staged runtime） | 38.5 MB / 1966 条目，含 `@cursor/sdk-win32-x64/bin/rg.exe`(5,344,768 B)、`cursorsandbox.exe`(3,364,352 B)、两枚 tree-sitter `binding.node` |
| `app.asar.unpacked/` | `dist-node/{electron,gateway,shared}` + `node_modules/@cursor`（N-API/dlopen 需真实文件） |

### 3.3 portable exe 冷启动（mock 模式）

脚本：`.tmp_run/verify/portable-coldstart-t3.mjs`（不依赖产品 smoke 代码；自行轮询 `gateway-ready.json` + `/health`）。
启动参数：`--single-process --disable-gpu --no-sandbox --disable-dev-shm-usage --user-data-dir=<工作区临时目录>`，环境 `CURSOR_BRIDGE_MOCK=1`、`CURSOR_BRIDGE_CHILD_INHERIT_STDIO=1`（产品自带的受限会话开关）、`CURSOR_API_KEY=sk-t3-packaged-sentinel-DO-NOT-LEAK-7c1d`。

```powershell
node .tmp_run\verify\portable-coldstart-t3.mjs
```

```
PASS  portable exe exists — …\dist\CursorBridge-0.1.0-portable.exe — 115892637 bytes (110.5 MB)
[t3] launching … --single-process --disable-gpu --no-sandbox --disable-dev-shm-usage --user-data-dir=…
PASS  portable exe started and spawned the gateway child — exit=null
PASS  cold start wrote a ready file — {"port":53697,"host":"127.0.0.1","mode":"mock","defaultModel":"cursor-composer-2","version":"0.1.0",…} — 35.3s after launch
PASS  /health reachable over HTTP — {"status":"ok","mode":"mock","port":53697} — 35.4s total
PASS  /v1/models served from the packaged app — ids=cursor-composer-2,cursor-auto
PASS  chat completion works through the packaged app — content="MOCKuser:40b58ddc"
PASS  SSE streaming works through the packaged app — chunks=6
FAIL  app process still running 4s after boot (UI event loop alive) — exited code=2147483651 signal=null   ← E2，见 §3.4
PASS  packaged app writes its own log file — …\userdata\logs\cursor-bridge.log — 3397 bytes
PASS  packaged log never contains the API key sentinel — sentinel=false
PASS  no sentinel key in the packaged app stdout/stderr either — 3399 bytes scanned

[t3] cold start timings: ready=35.34s health=35.4s
[summary] checks=11 pass=10 fail=1
```

同一脚本对 `dist/win-unpacked/CursorBridge.exe` 复跑（排除自解压开销）：

```
PASS  cold start wrote a ready file — … — 0.5s after launch
PASS  /health reachable over HTTP — {"status":"ok","mode":"mock","port":53785} — 0.5s total
PASS  chat completion works through the packaged app — content="MOCKuser:40b58ddc"
PASS  SSE streaming works through the packaged app — chunks=6
FAIL  app process still running 4s after boot — exited code=2147483651
[summary] checks=11 pass=10 fail=1
```

结论：**portable exe 真实可用**——自解压 → Electron 壳 → 用 `process.execPath`（打包后的 `CursorBridge.exe`）+ `ELECTRON_RUN_AS_NODE=1` 启动网关子进程 → 真实 HTTP/SSE 全通。冷启动到 gateway ready：**portable 35.3s**（其中约 34.8s 是 110MB 自解压），**win-unpacked 0.46–0.5s**。进程已全部清理（`Get-Process CursorBridge*` 剩余 0）。

补充（实现者的打包自检脚本，独立复跑）：`node scripts/smoke-packaged.mjs` → `ok=true checks=16 baseUrl=http://127.0.0.1:54110`，`SMOKE_PACKAGED_EXIT=0`。

### 3.4 窗口/界面：沙箱不可用（E2，原文照贴）

```powershell
$env:CURSOR_BRIDGE_MOCK='1'; $env:CURSOR_BRIDGE_SMOKE='1'
node .tmp_run\verify\run-exe.mjs dist\win-unpacked\CursorBridge.exe 60000 <logDir> `
     --single-process --disable-gpu --no-sandbox --user-data-dir=…
```

```
[run-exe] exit code=2147483651 signal=null timedOut=false elapsed=0.46s
CBLOG … "message":"Cursor Bridge starting","detail":"{…\"packaged\":true,…\"electron\":\"45.1.0\",\"node\":\"24.22.1\"}"
CBLOG … "message":"starting gateway child","detail":"{\"entry\":\"…\\resources\\gateway\\dist-node\\gateway\\server.js\",…}"
CURSOR_BRIDGE_READY {"port":53868,"host":"127.0.0.1","mode":"mock",…}
CBLOG … "message":"gateway running","detail":"{\"reason\":\"startup\",\"port\":53868}"
exit code = 2147483651 = 0x80000003；未生成 smoke-result.json
```

即：**打包版启动到网关就绪完全正常，崩溃发生在创建 Chromium 窗口时**（与实现者 T2 记录的沙箱限制一致）。界面断言（`#app` 挂载、状态灯「运行中」、截图）需要在普通 Windows 会话执行，命令见 §5。

## 4. 安全底线

### 4.1 打包产物不含源码/密钥/`.env`

脚本 `.tmp_run/verify/security-scan-t3.mjs`（遍历 `dist/win-unpacked/resources`，文本扫描 asar + staged gateway + renderer）：

```
[scan] 888 files … text-scanned 711 packaged files
[scan] findings: secrets=0 sourceLeaks=960 privateKeys=0 envFiles=0
[scan] renderer uses masked key state: true
[scan] staged gateway entries: 1966
[summary] securityScan=FAIL（仅因统计口径把 node_modules 里第三方自带的 .ts/map 计为 sourceLeak）
```

人工复核结论：
- **secrets=0**：打包产物中没有 `sk-…`(≥24 字符) 形态的真实 key、没有 `CURSOR_API_KEY=…` 赋值、没有 `-----BEGIN … PRIVATE KEY-----`、没有 `.env*`、没有 `secrets.bin`；
- **sourceLeaks 960 条全部在 `resources/gateway/dist-node/node_modules/**` 内**（zod 自带的 `src/**/*.ts`/测试、`@cursor/sdk` 的 `.d.ts.map`、`@statsig` 的 `src`），属于 npm 包自带内容，**不是本项目源码**（我们自己的 `gateway/`、`electron/`、`shared/`、`src/`、`test/`、`scripts/`、`docs/` 一个都没有进包；`grep` 过滤后 outside-node_modules 计数 = 0）；
- `app.asar` 清单 888 条目只有 `dist/renderer` + `dist-node`（编译产物）+ 生产依赖，没有 `.ts`/`.map`/test/docs；
- 整个工作区（排除 `node_modules`）没有 `.env`、`secrets.bin`、`.pem`；`.gitignore` 覆盖 `node_modules/`、`dist/`、`dist-node/`、`build/gateway/`、`.env*`、`secret*.json`。

### 4.2 日志与界面不出现完整 key

脚本 `.tmp_run/verify/redaction-t3.mjs`：8/8 通过（exit 0）。

```
PASS  redact() scrubs sk-* keys and bearer tokens — using key sk-*** and header Authorization: Bearer ***
PASS  redact() removes a known secret verbatim — custom secret ***
PASS  maskKey() keeps only prefix + last 4 chars — sk-…klmn
PASS  redact() scrubs secrets inside JSON detail — {"apiKey":"***","note":"ok"}
PASS  real (non-mock) gateway starts with an API key configured — {"port":54019,…,"mode":"cursor",…}
[t3] real-backend response: 500 {"error":{"message":"EPERM: operation not permitted, mkdir 'C:\\Users\\LAPTOP177\\.cursor\\…sdk-agent-store\\…'",…}}
PASS  real-mode gateway wrote a log file — 1368 bytes
PASS  sentinel key absent from the real-mode gateway log — sentinel=false
PASS  sentinel key absent from the HTTP response and stderr — response=301B stderr=1577B
```

- 用**真实（非 mock）网关** + 哨兵 key 触发一次上游错误，日志/响应/stderr 都没有哨兵值（`Logger` 的 `secrets` 精确替换 + 静态规则都生效）；
- 打包版冷启动日志（§3.3）同样只出现 `sentinel=false`；
- 界面侧静态核查：`OverviewView.vue` 只渲染 `state.key.masked`（形如 `sk-…1234`），输入框是 `type="password"`，主进程 `setApiKey` 只记录 `tail: value.slice(-4)`；`AppState.key` 结构里没有明文字段（`masked`/`configured`/`storageAvailable`/`error`）；
- 网关按会话/sessionKey 记日志，不落 key；`secrets.bin` 仅在 `userData` 且是 DPAPI 密文（T1 已实测往返，T2 单测覆盖）。

## 5. 需要在普通 Windows 会话补做的两项

沙箱无法绕过，建议在真机会话按下面命令补齐（约 2 分钟）：

```powershell
cd D:\work\Universal_plug-in\cursor_bridge
npm run build
$env:CURSOR_BRIDGE_MOCK='1'
$env:CURSOR_BRIDGE_SMOKE='1'
$env:CURSOR_BRIDGE_SMOKE_OUT="$PWD\..\.tmp_run\smoke-ui"
npm start        # 产物：.tmp_run\smoke-ui\ui.png + smoke-result.json（含 "renderer mounted"/"ui shows running gateway"/"screenshot captured"）
```

1. **窗口/界面**（E2）：确认窗口出现、概览状态灯与端口、模型页、测试对话流式渲染、日志页脱敏可复制、接入 DSH 页一键复制；截图即为验收证据。
2. **真实 Cursor 后端**（观察 4）：保存真实 Cursor API Key → 「模型列表」拉到真实模型 → 「测试对话」问一句 → DSH 里填 `baseURL` + 占位 key 验证。
   本沙箱里非 mock 后端会因 `~/.cursor` 不可写直接 `EPERM mkdir`（§4.2 原文），属 AppData/家目录不可写的沙箱限制，无法在此结论。

## 6. 非阻塞观察（建议，不阻塞验收）

1. **asar 内重复携带 `@cursor/sdk`**：`app.asar` 的 `node_modules/` 有 859 条目（`@cursor`、`@connectrpc`、`@bufbuild`、`@statsig`、`zod`），`app.asar.unpacked/node_modules/@cursor` 又是一份；但运行时网关用的是 `resources/gateway/dist-node/node_modules`（`electron/gateway-host.ts` 的 `process.resourcesPath` 分支）。三份里只有一份在用，portable 体积可省约 30–60MB。建议 `electron-builder.yml` 的 `files` 里排除 `!node_modules/**`（或把 `@cursor/sdk`、`zod` 移到 `devDependencies`，仅由 `stage-gateway` 负责 staging）。
2. **staged gateway 含第三方源码/测试**：`build/gateway` 1966 条目 / 38.5MB，包含 zod 的 `src/**/*.ts` 与测试、`@cursor/sdk` 的 `.d.ts.map`、`@statsig` 的 `src`。建议 `stage-gateway.mjs` 收窄白名单（`dist/`、`bin/`、`vendor/`、`package.json`、`LICENSE`）。
3. **便携版冷启动 35.3s**（110MB 自解压到 `%TEMP%`）：win-unpacked 只要 0.46s。若在意「双击即用」体感，可在 README 注明首次启动较慢，或降低 `compression`/考虑 asar 体积优化（与观察 1 联动）。
4. **构建链路与标准 Vite 不同**：`vite.config.mjs` 常驻 `esbuild: false` + TypeScript compiler API 转译 + 自写 define 插件，`scripts/build-ui.mjs` 还无条件替换 `child_process.exec/execFile`（用于 Vite 的 `net use` realpath 探测）。当前产物正确（define 无残留、typecheck 全绿），但这条路径在普通会话里也会生效，建议后续在能正常跑 esbuild 的机器上做一次「标准 vite 构建」对比，避免 `isolatedModules` 边界差异长期无人校验。

## 7. 验证脚本与原始日志（临时目录，不入库）

| 脚本 / 日志 | 用途 |
|---|---|
| `.tmp_run/verify/gw-contract-t3.mjs` + `gw-contract.log` | §2 mock 网关 34 项契约 |
| `.tmp_run/verify/security-scan-t3.mjs` + `security-scan.log` | §4.1 打包产物密钥/源码扫描 |
| `.tmp_run/verify/redaction-t3.mjs` + `redaction.log` | §4.2 脱敏与真实模式日志 |
| `.tmp_run/verify/portable-coldstart-t3.mjs` + `portable-coldstart.log` / `winunpacked-coldstart.log` | §3.3 打包产物冷启动 |
| `.tmp_run/verify/unpipe.mjs` + `package-unpipe3.log` | §3.2 受限会话产出 portable（stdio→文件 shim） |
| `.tmp_run/verify/run-exe.mjs` + `ui-smoke-run.log` | §3.4 窗口 smoke 尝试 |
| `.tmp_run/verify/{typecheck,test,build,package-portable,npm-ci,npm-ci-ignorescripts}.log` | §1、§3.1 原始输出 |

清理确认：本轮启动过的 `CursorBridge*` 进程已全部结束（`remaining CursorBridge processes: 0`）；打包/冷启动用的 userData 都在 `.tmp_run/verify/**`，未触碰用户真实 `AppData`。

---

## 8. T7 补充（2026-10-29）：开窗证据与运行位置

本节修正 T3 结论中关于「界面/窗口」的部分，避免把受限冒烟当成真机证据。

1. **`smoke:packaged` 不能证明「双击能开窗」**：该脚本为了在受限会话里启动 Electron 会附加
   `--single-process --no-sandbox --disable-gpu`，并且它执行的是 **headless** 自检（`CURSOR_BRIDGE_SMOKE_HEADLESS=1`，
   根本不创建 `BrowserWindow`）。它证明的是「壳能启动 + 网关子进程 + HTTP/SSE + 打包布局」，不是窗口。
2. **真正的开窗自检**：`npm run smoke:plain`（不传任何 Chromium 开关）。它断言窗口可见、`#app` 挂载、
   页面显示「运行中」、`capturePage` 截图、且没有 `did-fail-load`。该命令必须满足两个前提：
   - **普通桌面会话**（DSH 沙箱禁止 Chromium 的 IPC 管道，窗口起不来，脚本会以退出码 2 明确说明）；
   - **程序放在 DSH 工作区之外**（工作区 ACL 阻止 Chromium 建 AppContainer/缓存，会 `0x80000003`，
     详见 `docs/packaging.md` §2.4）。
3. 本环境实测（工作区内）：`npm run smoke:plain` → `exit 2`，
   `[smoke:plain] no smoke-result.json (exit code=2147483651 = 0x80000003)`，
   与最小 Electron 程序在同一目录下的表现一致（`docs/fixes.md` §9 有 A/B 证据）。
4. T7 之后打包产物里 `app.asar` 一定包含 `dist-renderer/index.html`（P0-2 修复），
   `smoke:packaged` 新增断言 `renderer entry readable via app.getAppPath`，当前为 17/17 通过。
