# T8 复核报告（针对 T7 修复）

> 复核对象：`docs/fixes.md` 的声明 + `docs/review.md` 的编号（S1/S2/S3/S4、P1/P2/P3/P5/P7、M3、K1）。
> 复核方式：**不采信实现者自测**，全部用本轮新写的探针重跑；探针在 `.tmp_run/verify2/`（临时目录，不入库），**未改动任何产品源码**。
> 环境：Windows 10 19045 x64 / Node v26.3.0 / npm 11.16.0 / Electron 45.1.0（Node 24.22.1、Chromium 156）/ DSH 受限沙箱（禁止管道子进程；工作区不可开 Chromium 窗口）。
> 工作目录：`D:\work\Universal_plug-in\cursor_bridge`，npm 一律带 `--cache D:\work\Universal_plug-in\.tmp_run\npm-cache`。

## 0. 结论

**PASS** —— 7 个必验项全部通过，未发现阻塞项；`fixes.md` 的修复声明与实测行为一致。

| # | 必验项 | 结果 |
|---|---|---|
| 1 | 令牌鉴权（401/200/默认拒绝/持久化/UI 一致） | ✅ 26/26 探针通过（`.tmp_run/verify2/auth-cors.mjs`） |
| 2 | 跨源防护（review S1 探针 A1/A2 + 预检） | ✅ 原探针语义已反转：跨源 403 且无 ACAO；本机 Origin 回显 |
| 3 | abort 竞态 P1（3 次循环） | ✅ 15/15：无残留文本、不阻塞、send=2、cancel≥1 |
| 4 | 测试对话工具流 P2 | ✅ 10/10：工具结果回填→200、6ms，无 400/300s；UI 代码+产物断言齐 |
| 5 | 端口 M3（固定/重启稳定/占用回退/0.0.0.0） | ✅ 13/13：47821 固定、回退 47822、重启 baseURL 不变、非 loopback 拒绝 |
| 6 | 体积 K1 + 应用仍可启动 | ✅ asar 24,474,018 → **102,409 B**（28 项，node_modules 0），smoke 17/17 |
| 7 | 回归 + 心跳 + P7 + redact | ✅ typecheck 0 / test 30/30 / verify:mock 22 项全过；心跳 36ms 首帧 + `: ping`；errors=1；`key_` 已脱敏 |

**未覆盖项**（沙箱限制，非缺陷，见 §9）：真实窗口里的 UI 点击（90s 空闲中止、工具回填的渲染效果）只能做静态 + 构建产物断言；真实 Cursor SDK 的 hold/resume 用自写 fake SDK 驱动。

## 1. 值得注意的两个基线事实

1. 本轮先跑回归（§7）再跑探针，`dist-node` / `dist-renderer` 都是本轮重新构建的产物，探针读的是最新编译结果。
2. `npm run package:dir` 第一次执行因 `EBUSY: rmdir dist\win-unpacked` 失败（当时目录被占用，重试后消失），随后 exit 0；同时另起一份 `--config.directories.output=dist-t8` 的独立构建交叉对照，两次 asar 结果完全一致（§6）。

## 2. 必验项 1：令牌鉴权（S1）

脚本：`.tmp_run/verify2/auth-cors.mjs`（走真实 CLI/env 契约：`CURSOR_BRIDGE_API_TOKEN` / `CURSOR_BRIDGE_CONTROL_TOKEN` → 编译后的 `dist-node/gateway/server.js`）。

```powershell
node .tmp_run\verify2\auth-cors.mjs
# AUTH_CORS_EXIT=0，checks=26 pass=26 fail=0
```

关键输出：

```
PASS  /v1/models without Authorization -> 401 OpenAI error + AUTH — status=401
      body={"error":{"message":"invalid local gateway token — set the API key to the token shown in Cursor Bridge","type":"authentication_error","param":null,"code":"AUTH"}}
PASS  /v1/models with a wrong token -> 401 — status=401
PASS  /v1/models with the right Bearer token -> 200 list — ids=cursor-composer-2,cursor-auto
PASS  /v1/models accepts x-api-key as well — status=200
PASS  /v1/chat/completions without Authorization -> 401 (no run started) — status=401
PASS  rejected requests did not start a run (stats.requests unchanged) — before=0 after=0
PASS  /v1/chat/completions with the right token -> 200 completion — content="MOCKuser:b9bf8052"
PASS  /health stays open and never exposes the token value or a token field — bytes=350 tokenField=false
PASS  HEAD /v1/models -> 200 with an empty body — status=200 body=0B          # P3
PASS  gateway log never contains the local token or the control token — 6191 bytes scanned
PASS  no token configured -> /v1/* defaults to 401 (not open) — 401 "gateway token is not configured"
PASS  health still open without a token — status=200
PASS  standalone /internal/* still works for a loopback caller without Origin — status=200
PASS  standalone /internal/* refuses a browser-originated call — status=401   # S4
```

补充：控制端点 `?token=` 通道已移除（`POST /internal/sessions/clear?token=<正确值>` → **401**），只认 `x-cursor-bridge-control` 头（正确头 → 200，`defaultModel` 随之更新）。

### 令牌持久化 + UI 一致性（打包产物实跑）

脚本：`.tmp_run/verify2/port-probe.mjs` 的 C 段，用**打包后的 exe** 以同一 `--user-data-dir` 连续冷启动两次（mock + headless 自检）：

```
PASS  run 1: packaged app boots with the mock gateway (headless smoke) — exit=0 checks=17 baseUrl=http://127.0.0.1:47821
PASS  run 1: the shell persisted a local token blob in userData — …\userdata\gateway-token.bin — 95 bytes
PASS  run 2: packaged app restarts from the same profile — exit=0 checks=17 baseUrl=http://127.0.0.1:47821
PASS  the token blob is byte-identical after the restart (token reused, not regenerated)
      — b0f1bc7dbc143654… → b0f1bc7dbc143654…
PASS  run 2 authenticated /v1/* with the same token (17 smoke checks)
      — ✔ models list / ✔ sse done marker / …（17 项全 ✔）
```

一致性推导（有代码依据 + 实测支撑）：

- `electron/main.ts:175-178` 只生成一次 `gatewayToken`；同一变量既进 `gatewayRuntime().apiToken`（→ 子进程环境 `CURSOR_BRIDGE_API_TOKEN`，`electron/gateway-host.ts:157`），又进 UI 状态 `gateway: { ...host.state, token: gatewayToken }`（`main.ts:405`）；`DshView.vue:9` 直接展示 `state.gateway.token`，`ChatView.vue:67-68` 用它发 `Authorization: Bearer`。
- 因此「UI 展示的令牌」与「网关校验的令牌」是同一个值；两次 smoke 的 17 项检查（含 `/v1/models`、SSE）都带着这个值并全部通过，等于端到端证明它被网关接受。
- 持久性：DPAPI 加密是**随机化**的，重启后密文字节完全一致 ⇒ 没有再加密/没换令牌（若重新生成会得到不同密文）。

> 说明：我用 .NET DPAPI 从 Electron 外部解 `gateway-token.bin` **失败**（`v10` 前缀是 Chromium OSCrypt 包装，`ProtectedData.Unprotect` 报 `The data is invalid`），所以持久性证据用的是「密文字节一致 + 两次鉴权全通」，没有硬解明文。

## 3. 必验项 2：跨源防护（S1/S2）

同 `auth-cors.mjs`，直接复现 `docs/review.md` 的探针 A1/A2（原来 200 + `ACAO:*`）：

```
PASS  review probe A1: foreign Origin without a token -> 403, no ACAO (was 200 + ACAO:*) — status=403 acao=null
PASS  review probe A2: cross-origin simple POST without a token -> 403 (was 200 with content)
      — body={"error":{"message":"cross-origin requests are not allowed — only 127.0.0.1 / localhost / file:// cl…
PASS  cross-origin simple POST (text/plain) is rejected -> 403, no ACAO — status=403 acao=null
PASS  cross-origin preflight from a foreign origin -> 403, no ACAO — status=403 acao=null
PASS  local origin preflight -> 204 + echoed ACAO + expose-headers (S2)
      — acao=http://127.0.0.1:5173 expose=X-Cursor-Bridge-Code, Retry-After
PASS  same-origin (127.0.0.1) browser POST works and echoes ACAO — status=200 acao=http://127.0.0.1:5173
PASS  file:// renderer (Origin: null) is allowed — status=200 acao=null
```

即：非本机 Origin 在**路由之前**被 403 拒绝（简单请求、预检都一样），`ACAO` 不再回 `*`；本机 `127.0.0.1:port` / `null` 正常回显并带 `Vary: Origin`、`Access-Control-Expose-Headers`（S2）。

## 4. 必验项 3：abort 竞态（P1）

脚本：`.tmp_run/verify2/abort-race.mjs`。自写 fake SDK（`sdkLoader` 注入）复刻 reviewer 的最坏情况：**`cancel()` 立即返回，但旧 run 的 stream 继续吐字**；流程 = 首轮流式中途 `abort()` + `backend.cancel()`，关闭响应迭代器，然后**立刻**在同一 session 重发；连续 3 次。

```powershell
node .tmp_run\verify2\abort-race.mjs
# ABORT_RACE_EXIT=0，checks=15 pass=15 fail=0
```

```
[cycle 1] run=null pending=null attached=false sends=2 cancels=1 elapsed=247ms text="TURN2-ATAIL-2-0…"
[cycle 2] run=null pending=null attached=false sends=2 cancels=1 elapsed=241ms text="TURN2-ATAIL-2-0…"
[cycle 3] run=null pending=null attached=false sends=2 cancels=1 elapsed=256ms text="TURN2-ATAIL-2-0…"
PASS  cycle N: cancel() clears session.run + pending before the new turn
PASS  cycle N: no text from the aborted run leaks into the new turn        # 无 TAIL-1-*（旧 run 的内容）
PASS  cycle N: the new turn gets its own answer and finishes without blocking  # 自产 TURN2-A，<4s
PASS  cycle N: the SDK was asked to start exactly one new run (send=2, cancel>=1)
```

旧 run 会继续产出 `TAIL-1-0…TAIL-1-7`，但新 turn 的文本里一条都没有；同时没有出现「新 turn 被旧 pump 提前结束/阻塞」——3 次循环耗时 241–256ms，稳定。

## 5. 必验项 4：测试对话工具流（P2）

### 5.1 HTTP 契约（脚本 `.tmp_run/verify2/tools-flow.mjs`，10/10）

```
PASS  round 1: tools[] request returns finish_reason=tool_calls — status=200 finish=tool_calls name=read_file
PASS  round 2 (UI tool stub): 200 text answer, no 400 — finish=stop content="MOCKuserassistanttool:c7c2a9d6"
PASS  round 2 is fast: no 300s tool-hold wedge — 6ms
PASS  the tool result request did not raise an error in the gateway
```

round 2 的请求体与 `ChatView.vue` 完全一致：`assistant{content:"",tool_calls}` + `{role:"tool", content:"{\"ok\":false,\"error\":\"tool execution is not available in the built-in test chat\"}", tool_call_id}`。

### 5.2 后端「不会回工具结果就必须快速失败并复位」（自写 fake SDK，`abort-race.mjs` 后段）

```
PASS  P2: a plain message while a tool result is pending fails fast with INVALID_REQUEST — code=INVALID_REQUEST ms=1
PASS  P2: that failure resets the pending tool call and the run (no 300s wedge) — pending=null run=null rejected=true
PASS  P2: the very next request starts a fresh run and returns text — sends=1 elapsed=31ms
```

### 5.3 UI 代码与构建产物（静态断言）

```
PASS  ChatView: pushes a role:"tool" placeholder with tool_call_id
PASS  ChatView: caps the auto tool loop (MAX_TOOL_ROUNDS = 2)
PASS  ChatView: 90s idle abort is wired — IDLE_TIMEOUT_MS = 90_000
PASS  ChatView: every request carries Authorization: Bearer <token>
PASS  built renderer bundle contains the tool stub, the 90s idle timeout and the bearer header
      — stub=true idle=true bearer=true（dist-renderer/assets/index-GcK-au9x.js，92.61 kB）
```

> 说明：首版探针按未压缩的 `90000` 匹配超时常量，terser 压成了 `9e4`，断言失败（探针自身问题，产品行为无关）；改成接受 `90000|9e4` 后 10/10。除此之外本轮没有出现失败断言。
>
> 沙箱内不能开浏览器窗口，所以「点一次测试对话、看 UI 是否自动回填」只能做到 **请求级 + 代码/产物级**；真机点一次的步骤见 §9。

## 6. 必验项 5：端口（M3）

脚本：`.tmp_run/verify2/port-probe.mjs`，13/13。

```
PASS  occupied 127.0.0.1:47821 for the fallback probe — blocker listening
PASS  gateway falls back to the next port when 47821 is busy — port=47822
PASS  the fallback is logged (port unavailable, trying next)
PASS  the fallback listener actually serves /v1/models — status=200
PASS  gateway still refuses to bind 0.0.0.0 — exit=1 stderr=refusing to bind 0.0.0.0: o…
PASS  run 1: default port is 47821 and the base URL is loopback — baseUrl=http://127.0.0.1:47821
PASS  restart keeps the same baseURL (port stable across restarts) — run1=…47821 run2=…47821
```

「提示」部分：网关落日志 `port unavailable, trying next`；UI 侧 `App.vue:105` 顶栏显示 `端口 {{ appState.gateway.port }}`，`DshView.vue:87` 明确写「默认端口 47821；被占用时自动尝试 47822…47831。实际端口显示在窗口右上角和「概览」里」。

## 7. 必验项 6：体积（K1）

第一次 `npm run package:dir` 因 `EBUSY: rmdir dist\win-unpacked`（目录瞬时被占用）失败；等锁释放后重跑：

```
[package] done → dist/win-unpacked/
PACKAGE_DIR2_EXIT=0 elapsed=31.2s
app.asar = 102409 bytes, mtime 2026/10/29 19:13:08
```

另起独立构建交叉对照（`--config.directories.output=dist-t8`，同一份 `electron-builder.yml`）：`PKG_T8_EXIT=0`，`app.asar = 102409 bytes`。

asar 清单（脚本 `.tmp_run/verify2/asar-k1.mjs`，dist 与 dist-t8 各跑一次，均 7/7）：

```
[asar] 28 entries, 102409 bytes; unpacked: app.asar.unpacked\dist-node
PASS  app.asar carries no node_modules entries (K1) — node_modules entries=0
PASS  app.asar is much smaller than the review baseline — 102,409 B vs baseline 24,474,018 B (-99.6%)
PASS  the renderer really ships inside the archive (P0-2)
      — /dist-renderer/index.html, /dist-renderer/assets/index-GcK-au9x.js, index-DZO0ZvLB.css
PASS  the Electron entry point is inside the archive — /dist-node/electron/main.js, preload.cjs, …
PASS  resources/gateway still carries the real SDK runtime (rg.exe outside asar) — 5,344,768 B
PASS  resources/gateway has no duplicated app.asar.unpacked node_modules copy — absent
```

应用仍能启动（mock headless smoke，dist 与 dist-t8 各一次）：

```
[smoke:packaged] ok=true checks=17 baseUrl=http://127.0.0.1:47821
✔ renderer entry readable via app.getAppPath — …\resources\app.asar\dist-renderer\index.html
✔ health ping / models list / non-stream completion / sse …（17 项全 ✔）
SMOKE_DIST_EXIT=0
```

## 8. 必验项 7：回归与低成本项

| 检查 | 命令 | 结果 |
|---|---|---|
| 类型检查 | `npm run typecheck` | exit 0（tsc + vue-tsc + tsc preload） |
| 单测（网关 27 + CursorBackend 3） | `npm test` | **30/30 pass，fail 0**（`gateway contract` 27、`configuration and redaction`、`CursorBackend cancellation (P1)`、`CursorBackend tool hold (P2)` 均 ✔） |
| mock 契约 | `npm run verify:mock` | **22 项全 ✔**，`all checks passed`，exit 0 |
| 构建 | `npm run build` | exit 0，`dist-renderer` 92.61 kB JS + 2.99 kB CSS |
| 心跳 P5 | `.tmp_run/verify2/heartbeat-p7-redact.mjs` | 首帧 36ms（<2s）；20s 长流出现 `: ping`；仍以 `TIMEOUT` + `[DONE]` 收尾 |
| 失败计数 P7 | 同上 | 失败一次 `/v1/models` → `status=500 errors=1 listModelsCalls=1` |
| 脱敏 S3 | 同上 | `key_live_…` → `key_***`；`maskKey` → `key_…5678` / `sk-…1234` |
| HEAD P3 | `auth-cors.mjs` | `HEAD /v1/models` 200 且 body 0B |
| 控制端点 S4 | `auth-cors.mjs` | `?token=` 401；header 200；带 Origin 无令牌 401 |
| 日志不含令牌 | `auth-cors` + 打包 userData 扫描 | 网关日志 6191B 无令牌；打包后 userData 的 `*.log/*.json` 里 **64 位十六进制令牌串命中 0 次** |

心跳原始帧（P5 末段，来自探针输出，换行转义）：

```
…},"finish_reason":null}]}\n\n: ping\n\ndata: {"error":{"message":"mock: injected timeout",…,"code":"TIMEOUT"}}\n\ndata: [DONE]\n\n
```

## 9. 未覆盖 / 沙箱限制（不影响本结论）

1. **真实窗口交互**：DSH 工作区内创建 Chromium 窗口会 `0x80000003`（T3/T7 已记录，根因是工作区 ACL）。因此「90s 空闲中止的实际提示」「工具回填在界面上的呈现」只做了**请求级 + 代码/构建产物级**验证。普通桌面会话复跑（约 1 分钟）：
   ```powershell
   cd D:\work\Universal_plug-in\cursor_bridge
   npm run build
   $env:CURSOR_BRIDGE_MOCK='1'
   $env:CURSOR_BRIDGE_SMOKE='1'
   $env:CURSOR_BRIDGE_SMOKE_OUT="$env:TEMP\cb-smoke"
   npm start
   ```
   产物：`$env:TEMP\cb-smoke\ui.png` + `smoke-result.json`（含 `renderer loaded without did-fail-load` / `ui shows running gateway` / `screenshot captured`）。
2. **真实 Cursor SDK 的 hold/resume**：无真实 key，P1/P2 用**自写 fake SDK**（不是实现者的 `test/cursor-backend.test.mjs`）驱动同一状态机；真机建议按 R1 清单用真实 key 跑一次工具调用。
3. **令牌明文解密**：Chromium OSCrypt 包装导致外部 DPAPI 解密失败（§2），持久性用「密文字节一致 + 鉴权全通」证明。
4. **临时锁**：`npm run package:dir` 首次 `EBUSY rmdir dist\win-unpacked`，重试即 exit 0；独立输出目录（`dist-t8`）构建同样成功，说明与配置无关。

## 10. 探针与日志索引（均不入库）

| 文件 | 覆盖 |
|---|---|
| `.tmp_run/verify2/auth-cors.mjs` / `.log` | §2、§3、§8（401/200、默认拒绝、CORS、HEAD、S4） |
| `.tmp_run/verify2/abort-race.mjs` / `.log` | §4、§5.2（P1 三轮、P2 复位） |
| `.tmp_run/verify2/tools-flow.mjs` / `.log` | §5（工具流 HTTP + UI 代码/产物） |
| `.tmp_run/verify2/port-probe.mjs` / `.log` | §2 持久化、§6（端口/重启/回退/0.0.0.0） |
| `.tmp_run/verify2/heartbeat-p7-redact.mjs` / `.log` | §8（P5/P7/S3） |
| `.tmp_run/verify2/asar-k1.mjs` + `asar-k1{,-dist,-t8}.log` | §7（K1） |
| `.tmp_run/verify2/{typecheck,test,build,verify-mock,package-dir,package-dir2,package-dir-t8,smoke-packaged}.log` | §7/§7.前 原始输出 |
| `cursor_bridge/dist-t8/` | 本轮独立构建的对照产物（只为对照，可删） |

清理：本轮启动的 `CursorBridge*` 进程已全部结束（`remaining: 0`）；所有 userData 都在 `.tmp_run/verify2/**`，未触碰真实 `AppData`；未写入任何真实密钥。

## 11. 与 `docs/fixes.md` 的逐条对照

| 编号 | fixes.md 声明 | 本轮独立结论 |
|---|---|---|
| S1 | 令牌 + 默认拒绝 + CORS 收紧 | 证实（26/26；A1/A2 探针已反转） |
| S2 | 暴露 `X-Cursor-Bridge-Code`/`Retry-After` | 证实（预检与响应头均含） |
| S3 | `key_` 脱敏 | 证实 |
| S4 | 移除 `?token=`、无令牌仅 loopback+无 Origin | 证实 |
| P1 | cancel 先清 run + pump 校验身份 | 证实（3 轮无残留、不阻塞） |
| P2 | 测试页回填占位 + 后端快速复位 | 证实（HTTP 6ms；fake SDK 400 1ms + 复位 + 下一轮正常） |
| P3 | HEAD 支持 | 证实 |
| P5 | 1s 开流 + 15s ping | 证实（36ms 首帧、1 次 ping、正常收尾） |
| P7 | 失败只计一次 | 证实（errors=1） |
| M3 | 默认 47821 + 回退 + UI 显示实际端口 | 证实（47822 回退、重启不变） |
| K1 | asar 去掉 node_modules | 证实（102,409 B / 28 项 / node_modules 0，两份构建一致） |
| P0/P0-2 | renderer 进 asar + `app.getAppPath()` | 证实（asar 内有 `dist-renderer`；smoke 断言 17/17） |
