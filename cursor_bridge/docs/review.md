# Cursor Bridge 独立代码审查（T4）

- **审查对象**：`cursor_bridge/`（T2 实现的工作区快照，v0.1.0）
- **审查人**：reviewer（T4），只审不改；本文件是本次审查唯一的产出，未修改任何产品源码
- **方式**：静态阅读全部 50 个源文件 + 进程内黑盒探针（`.tmp_run/review/*.mjs`，不入库）+ 复用 T1/T2/T3 的证据 + 独立复跑现有测试（21/21）
- **结论**：**SHIP**（代码层面可发布；无 blocker / high 代码缺陷）。附带 5 条建议在 v0.1.1 前处理的高优先级改进，以及 1 条「发布门禁」——真实 Cursor Key 的一次冒烟（见 §8 R1）

---

## 0. 结论速览

| 维度 | 结论 | 说明 |
|---|---|---|
| 安全（key 存储/回显/脱敏） | 通过 | 只有 DPAPI 密文落盘；明文不进渲染进程、不进日志；`redact` 有三层清洗；mock 模式确实不读 key |
| 安全（网络面） | 有改进项 | 只绑 127.0.0.1 已实测；但**默认无本地令牌 + CORS `*`**，且 SDK 自带 analytics/Statsig 外发面未披露 |
| 协议正确性 | 基本通过，1 个真实竞态 | SSE/usage/finish_reason/tool_calls/错误形状/中止 均实测符合；**取消后立刻续聊会串到上一轮**（P1，已用确定性探针复现） |
| 可打包性 | 通过，1 个冗余项 | asar/extraResources 路径解析、原生二进制、端口回退、单实例均正确；`app.asar` 重复打进生产依赖约 23 MB（K1） |
| 可维护性 | 有改进项 | 模块边界清楚、错误分类集中；**CursorBackend 零覆盖且无注入接缝**（M1），mock 不模拟 409（M2） |
| 测试覆盖 | 通过（mock 契约） | 21/21 复跑通过；但真实后端路径完全没有运行证据 |

---

## 1. 审查方法与证据

1. **静态阅读**：`shared/*`、`gateway/*`（9 个模块）、`electron/*`（7 个）、`src/views/*`、`test/gateway.test.mjs`、`scripts/*`、`electron-builder.yml`、`package.json`、`README.md`、`docs/API.md`。
2. **黑盒探针**（对编译后的 `dist-node/gateway/*.js`，不联网、不读 key）：
   - `.tmp_run/review/probe.mjs` — 17 项 HTTP/协议/安全探针，**15 通过 / 2 失败**
   - `.tmp_run/review/cancel-window.mjs` — 用手工构造的 session 复现「取消后立刻续聊」的状态机（不依赖真实 SDK）
   - `.tmp_run/review/asar.mjs` — 解析打包后的 `app.asar` 头部（在 `dist` 被另一个任务重建前采集）
3. **独立复跑**：`node test/gateway.test.mjs`（不重新构建，避免干扰并行打包）→ **21/21 pass**，用时 0.71s。
4. **依赖取证**：`package-lock.json` + `node_modules/@cursor/sdk/dist/esm/*`。

> 审查期间 `cursor_bridge/dist/` 被并行任务重建（17:56 起），asar 证据采集于重建之前（`app.asar` 24,474,018 B）；下列数字均来自该次采集。

---

## 2. 安全

### 2.1 通过项（逐条核对，非采信自测）

| 检查 | 结论 | 证据 |
|---|---|---|
| key 只以 DPAPI 密文落盘 | 通过 | `electron/secrets.ts:27-35` 只写 `safeStorage.encryptStringAsync` 结果；全仓库无第二处明文落盘（`grep` 确认） |
| key 不回显 | 通过 | `buildState()` 只回 `configured/storageAvailable/masked/error`（`electron/main.ts:191-217`）；`maskKey` 只保留末 4 位（`shared/redact.ts:50-55`）；渲染层只拿到 `sk-…abcd` |
| 渲染进程隔离 | 通过 | `sandbox:true` + `contextIsolation:true` + `nodeIntegration:false`（`electron/main.ts:122-128`）；preload 只暴露 15 个通道（`electron/preload.cjs:34-64`），并有测试防止漂移（`test/gateway.test.mjs:538-545`） |
| 日志/错误/SSE 脱敏 | 通过 | `Logger.log` 对所有 message/detail 先 `redact`（`gateway/log.ts:42-52`）；壳侧再清洗一次子进程日志（`electron/log-store.ts:57-63`）；探针 B1 确认 401 响应体不含配置的令牌 |
| 只绑 loopback | 通过 | `http-server.ts:132-135` 非 loopback 抛错；探针 E1（`host=0.0.0.0` 拒绝启动）；T3 已用 netstat + 局域网探测复核 |
| 无静默外发（壳/网关自身） | 通过 | 壳只 `fetch` `http://127.0.0.1:<port>`（`electron/gateway-host.ts:374`）；网关无任何出站 HTTP；渲染层 CSP `connect-src` 只允许 `127.0.0.1`（`index.html:6-9`）。**SDK 自身除外，见 S7** |
| mock 模式不读 key、不联网 | 通过 | `gateway/config.ts:31-32` 短路；`test/gateway.test.mjs:470-493` 用 env Proxy 断言 + 静态扫描 |
| 工具桥不给 shell/文件权限 | 设计成立（未端到端验证） | `CursorBackend.createAgent` 只传 `tools:['mcp']` + `settingSources:[]` + 空 workspace（`gateway/cursor-backend.ts:278-288`）；`customTools` 只包 `execute`（`:345-363`）。运行时是否被 SDK 完全强制，需真实后端验证 |
| 控制令牌 | 通过 | 每次启动随机 `randomUUID`（`electron/gateway-host.ts:127`），控制端点校验（`http-server.ts:584-592`）；探针确认无令牌时 401 |

### 2.2 问题

**S1 [medium] 默认没有本地令牌，同时 `Access-Control-Allow-Origin: *`**

- 位置：`gateway/http-server.ts:574-582`（`requireApiToken` 在 `apiToken` 为空时直接放行）、`gateway/http-server.ts:604-612`（`applyCors` 回 `*`）、`electron/gateway-host.ts:147-156`（壳从不设置 `CURSOR_BRIDGE_API_TOKEN`）。
- 影响：本机任意进程可免认证调用网关；更关键的是**任意网页**都能用「简单请求」（`Content-Type: text/plain`，无预检）POST 到 `127.0.0.1:<port>/v1/chat/completions` 并读取响应，消耗用户的 Cursor 额度、向用户账号投递提示词。默认端口随机（`electron/config.ts:13` + `--port 0`）显著降低了命中概率，但 UI/README 又建议用户固定端口（`src/views/DshView.vue:72-74`），固定后该面会变得可枚举。
- 已验证：探针 A1（`/v1/models` 200 + `ACAO:*`）、A2（带 `Origin: https://evil.example` 的简单 POST 返回 200 并带内容）。
- 修复建议（任一即可，成本都很低）：
  1. 壳在 `start()` 里生成一次性随机令牌（与 `controlToken` 同法）→ `CURSOR_BRIDGE_API_TOKEN`，并在「接入 DSH」页把它当作 API Key 显示/一键复制（现有 UI 只需要把占位值换成真实值）；
  2. 或把 CORS 从 `*` 改白名单：仅当请求无 `Origin`（curl/DSH 原生客户端）或 `Origin` 属于 `file://`/`app://` 时回显；`*` 至少不能与「无令牌」同时出现。

**S2 [low] CORS 未暴露自定义响应头**

- 位置：`gateway/http-server.ts:604-612`（缺 `Access-Control-Expose-Headers`）。
- 影响：浏览器里的客户端读不到 `X-Cursor-Bridge-Code` / `Retry-After`（它们在 `sendError` 里设置，`http-server.ts:625-636`），错误处理只能看 body。
- 修复：`res.setHeader('Access-Control-Expose-Headers', 'X-Cursor-Bridge-Code, Retry-After')`。

**S3 [low] 脱敏规则只覆盖 `sk-` 前缀，未覆盖 Cursor 常见的 `key_` 前缀**

- 位置：`shared/redact.ts:10-21`（静态规则）、`shared/redact.ts:50-55`（`maskKey` 只识别 `sk-`）。
- 影响：当前配置的 key 会被「已知 secret 精确替换」（`:37-41`）兜住，但任何**非当前配置**的 `key_...`（旧 key、用户粘贴到日志里的另一把 key、SDK 报错里回显的 key）不会被 `sk-` 规则命中；UI 自己的占位文案就写着 `sk-... / key_...`（`src/views/OverviewView.vue:213`），规则与文案不一致。
- 修复：加一条 `/\bkey_[A-Za-z0-9_-]{8,}/g → 'key_***'`；`maskKey` 同时识别 `key_` 前缀。

**S4 [low] 无控制令牌时 `/internal/*` 完全开放；令牌可用 `?token=` 传递**

- 位置：`gateway/http-server.ts:584-592`。
- 影响：独立 CLI 跑法（`node dist-node/gateway/server.js`，不设 `CURSOR_BRIDGE_CONTROL_TOKEN`）下任何本机进程可 `POST /internal/shutdown` 停网关、`/internal/config` 改默认模型（探针 A5 返回 200）。另外 `?token=` 会把令牌写进 URL，容易进浏览器历史/代理日志。
- 修复：控制端点默认拒绝（未配置令牌时只允许 `127.0.0.1` + 无 `Origin`），或干脆去掉 query 令牌通道只留 header；文档补一句"独立运行时必须设置控制令牌"。

**S5 [low] API key 通过子进程环境变量传递**

- 位置：`electron/gateway-host.ts:147-156`。
- 影响：同用户进程可读取子进程环境块（Windows 上可枚举），网关崩溃转储里也会带上。DPAPI 是用户作用域，所以这不算实质性降级，但 README 的说法（"明文只存在于主进程内存与网关子进程环境变量"）已经如实披露。
- 修复（可选）：改用 stdin 一次性握手或本地命名管道/文件描述符传 key，子进程读完即从 `process.env` 删除。

**S6 [low] 本地绝对路径进入日志/UI**

- 位置：`gateway/http-server.ts:111-116`（4xx 也把 `error.stack` 写进日志）、`electron/gateway-host.ts:313-316`（stderr 尾巴拼进 UI 错误文案）。
- 影响：`file:///D:/work/.../dist-node/gateway/http-server.js:...` 这类路径会出现在日志文件与 UI；打包后是 `app.asar` 内路径。不含密钥，属低风险；但用户把日志贴到公开 issue 时会暴露本机用户名/目录。
- 修复：4xx 只记录 `code + message`（stack 只在 `level==='error'` 且非客户端错误时记录）；UI 上的路径做一次 `%USERPROFILE%` 替换。

**S7 [medium, 披露类] `@cursor/sdk` 自带 analytics + Statsig 特征开关，可能产生 Cursor 之外的域名流量**

- 位置（依赖树）：`package-lock.json` → `node_modules/@cursor/sdk` 的 `dependencies` 含 `@statsig/js-client@3.31.0`、`@connectrpc/connect-web`；`cursor_bridge/node_modules/@cursor/sdk/dist/esm/587.js` 内含 `@statsig/client-core` 的默认端点：`https://featureassets.org/v1`（initialize）、`https://prodregistryv2.org/v1`（rgstr）、`https://api.statsigcdn.com/v1`（config specs）、`https://statsigapi.net/v1/sdk_exception`（异常上报）。
- 另一半是 Cursor 自己的 `aiserver.v1.AnalyticsService`（`dist/esm/index.js`：`trackEvents/batch/bootstrapStatsig/submitLogs/ingestConversation…`），即 SDK 会主动上报 **run 创建/结束、耗时、错误码、模型 id、`prompt_length` 与 `prompt_hash`（SHA-256，非原文）**（`dist/esm/analytics.d.ts`、`analytics-prompt-hash.d.ts`）。
- 影响：这些流量来自 SDK，不是本项目代码；但 README §4 的表述"发往 Cursor 时只走 HTTPS 头"会让读者以为只有 Cursor API 一个出口。实际存在「Cursor 自家 analytics」和「Statsig 特征开关」两个面（后者是否真正直连 Statsig CDN 取决于 SDK 内部走 `bootstrapStatsig` RPC 还是本地 Statsig client，静态代码无法完全确定）。
- 修复建议：
  1. 文档如实补一句："网关自身不发任何请求；`@cursor/sdk` 内置 Cursor analytics 与 Statsig 特征开关，可能产生 Cursor 及其基础设施（Statsig CDN）的流量，其中包含 prompt 的哈希与长度，不含 prompt 原文"；
  2. 下一次普通会话用 Fiddler/`Get-NetTCPConnection` 粗测一遍真实出口，写进 `docs/verification.md`；
  3. 如果 SDK 暴露关闭开关（`configureCursorSdk` 目前只有 `local.*` 选项，未暴露 telemetry 关闭），在其出现后接入。

**S8 [info] `secrets.bin` 的 `mode: 0o600` 在 Windows 上不生效**

- 位置：`electron/secrets.ts:34`。
- 影响：文件权限靠 DPAPI 加密而非 ACL，可接受；但注释/文档别暗示权限位有保护作用。

---

## 3. 协议正确性

### 3.1 已实测通过（探针 + 复跑测试，均对真实 HTTP 服务器）

| 项 | 结果 |
|---|---|
| SSE 分块格式（`data: ` 前缀、`\n\n` 分隔、`id` 恒定、`object=chat.completion.chunk`、首块 `role:assistant`、末块 `finish_reason:stop`、`[DONE]` 收尾） | 通过 |
| `stream_options.include_usage`：有→usage 块在 finish 之后、`choices: []`；无→不出现 usage 块 | 通过（探针 A8） |
| usage 字段（prompt/completion/total 自洽，mock 公式可独立重算） | 通过（T2 测试 + 本次 21/21） |
| `finish_reason: tool_calls` + `delta.tool_calls[index]`（含 `id/type/function.name/function.arguments` 合法 JSON） | 通过（探针 A10 断言 arguments 可解析） |
| `role:"tool"` 续聊（mock 下按文本返回；真实后端走 `resumeHeldTool`） | mock 通过；真实路径见 R1 |
| OpenAI 错误形状 `{error:{message,type,param,code}}` + `X-Cursor-Bridge-Code` + `Retry-After`（429） | 通过（探针 A12、B1；测试 230-252） |
| 未实现端点 501、未知路径 404、`n>1`/强制 `tool_choice` 501、`tool_choice:"none"` 抑制工具调用 | 通过（探针 A7；测试 271-299） |
| 会话写入提示（header/body/metadata）→ 同一 key 只建一个 session | 通过（探针 A11：3 次请求 → 2 个 session） |
| 客户端断开 → `abort` + `backend.cancel` + `stats.cancelledRuns+1` | 通过（测试 400-431） |
| 入站 body 上限 32 MB、200 KB 消息不截断 | 通过（测试 457-466） |
| 并发隔离（不同 session 的 SSE 不串 id） | 通过（测试 433-455）；**但 409 SESSION_BUSY 未被任何测试覆盖，见 M2** |
| 错误路径不泄露 key / 配置令牌 | 通过（探针 B1） |

### 3.2 问题

**P1 [medium] `cancel()` 之后未清 `session.run`：下一轮会接在「已作废」的 channel 上，可能收到上一轮残留文本或阻塞**

- 位置：`gateway/cursor-backend.ts:157-172`（`cancel` 只 `pending.reject` + `run.cancel()` + `channel.reset()`，**没有把 `session.run` 置空**，也没有等待取消完成）；`gateway/cursor-backend.ts:174-202`（`run()` 的分支是 `if (session.pending) resume… else if (!session.run) startRun…`，`run` 非空时直接进入 `channel.iterate()`）；`gateway/cursor-backend.ts:456-518`（`pump` 只判断 `session.closed`，不判断「我这一轮还是不是当前 run」，`:467` 照旧 `channel.push`）。
- 触发路径：客户端中止 → `http-server.ts:371-380` 调 `backend.cancel(sessionKey)`（`run.cancel()` 是异步 RPC，未 await）→ 用户在同一个会话上立刻重发（UI 的「停止」按钮 + 再发送，或 DSH 重试）。
- 后果：`channel.reset()` 把 `ended` 置 true，但新的一轮 `startTurn()` 又把它置回 false；此后旧 pump 推来的 text/usage 会被**新一轮的 HTTP 响应**当成自己的内容发出（串话），或旧 pump 结束后新请求拿到的是一段残缺文本 `finish_reason:"stop"`；若旧 pump 迟迟不结束，新请求会一直等到它结束为止。
- 复现（确定性，不依赖真实 SDK）：`.tmp_run/review/cancel-window.mjs`
  ```
  run still non-null right after cancel(): true
  new turn received leftover text from the aborted run: true
  leftover payload: {"type":"text","text":"LEFTOVER-FROM-ABORTED-RUN"}
  ```
- 修复建议（3 行以内，语义明确）：
  1. `cancel()` 里在 `run.cancel()` 之后把 `session.run = null`，并给 channel 加一个「代次」；
  2. `pump()` 每次 push 前校验 `session.run === run`，不匹配就 `break`（旧 run 的残留事件直接丢弃）；
  3. 更稳妥的版本：`cancel()` 变 `async` 并 `await` 取消完成后才清 `run`，`http-server` 的 `onClose` 里 `void backend.cancel()`（现在是同步调用），同时 `run()` 在「既无 pending 又无活 run」时才 attach。

**P2 [medium] 内置「测试对话」页无法回答 tool_calls，会把真实会话卡在 400/300s**

- 位置：`src/views/ChatView.vue:58-72`（把历史里的 `tool_calls` 放回 assistant 消息，但**从不追加 `role:"tool"` 的结果**）、`src/views/ChatView.vue:133-141`（只展示 tool_call 文本）；对应后端 `gateway/cursor-backend.ts:429-445`（pending 存在时，若最后一条不是 `role:"tool"` → 400 `INVALID_REQUEST`，且 `pending` 不会被清除，要等 300s `toolHoldTimeoutMs` 超时才释放）。
- 后果：用真实 Cursor 模型测试对话时，只要模型发起一次工具调用，之后该会话的每条新消息都会 400，直到超时或去概览页「清空会话」。DSH 侧不受影响（DSH 会回 `role:"tool"`）。
- 修复建议：ChatView 检测到 `tool_calls` 时给出「需要工具结果」输入框（或直接回一个 `role:"tool"` 的占位结果，例如 `{"error":"tool execution is not available in the built-in test chat"}`），并在 UI 上提示会话已被挂起；另外后端在 `resumeHeldTool` 400 时可以考虑清掉 pending 并重建 agent，避免 300s 的「会话僵死」。

**P3 [low] `HEAD /v1/models`（及 `/v1/models/{id}`）返回 404**

- 位置：`gateway/http-server.ts:218`、`:225`（只匹配 `GET`）。
- 证据：探针 A4 → `status=404`，并在日志里留下一条 `HEAD /v1/models is not supported` 的 error。
- 影响：部分客户端/探活工具用 HEAD；DSH 不用。修复：路由判断改成 `GET`/`HEAD` 都接受（`respondJson` 对 HEAD 会自动丢弃 body）。

**P4 [low] 未实现参数被静默忽略（`max_tokens`、`temperature`、`top_p`、`response_format`、`stop`、图片输入）**

- 位置：`gateway/http-server.ts:308-356`（只校验 `n`/`tool_choice`）；`gateway/backend.ts:48-57`（`normalizeContent` 只取 `text` 片段，`image_url` 等被丢弃）。
- 影响：调用方以为限制了长度/格式，实际无效；多模态输入被静默丢图。README §9.6 已声明"模型参数未实现"，但 `max_tokens`/`response_format` 这类会改变语义的参数建议显式 501（和 `n>1` 的做法一致），图片输入建议显式 400 或至少在日志里 warn 一次。

**P5 [low] SSE 没有心跳，冷启动首 token 可能长时间静默**

- 位置：`gateway/http-server.ts:390-408`（只有拿到第一个事件或结束时才 `writeHead`）。
- 影响：真实 Cursor 冷启动（首次建 agent + 扫码加载模型目录）可能 10-40s 才开始出字；中间若隔着系统代理/杀软/客户端 idle 超时，请求会被掐断，且首字节前连 SSE 头都没有，客户端只能干等。
- 修复：收到请求后立刻 `ensureHeaders()`（先发 `role` 块），并每 15s 写一行 SSE 注释（`: ping\n\n`）；ChatView 的解析器（`src/views/ChatView.vue:118`）已经会忽略非 `data:` 行。

**P6 [low] `MODEL_NOT_FOUND` 用 400，而 OpenAI 用 404**

- 位置：`gateway/errors.ts:16`；`docs/API.md:152` 已如实声明。
- 影响：按 OpenAI 语义判断"模型不存在"的客户端（部分 SDK 会重试/降级）可能归类错误。建议对齐 404（保留 `code:"MODEL_NOT_FOUND"` 的兼容期可加 `param:"model"`），或至少在文档里给 DSH 侧的说明。

**P7 [low] `/v1/models` 失败时 `stats.errors` 被 +2**

- 位置：`gateway/http-server.ts:530-542`（`listModels` 内部先 `recordError` 再抛）+ `gateway/http-server.ts:110-117`（顶层 catch 再 `recordError`）。
- 证据：探针 C1 → 一次失败的 `/v1/models` 得到 `errors=2`。
- 修复：`listModels` 只转换不计数（把计数留给唯一的出口），或给 `GatewayError` 加 `recorded` 标记。

**P8 [low] 普通 4xx 以 `error` 级别 + 完整堆栈记录**

- 位置：`gateway/http-server.ts:111-116`。
- 影响：客户端发错请求（甚至登录失败）都会在 UI 日志里刷出堆栈；`stats.errors` 也把客户端错误计入，指标语义偏"总失败数"而非"网关故障"。建议 4xx 用 `warn` 且不带 stack，`errors` 拆 `clientErrors/serverErrors`。

**P9 [low] EventChannel 队列无上限；全局并发 run 无上限**

- 位置：`gateway/event-channel.ts:38-41`（`queue.push` 无界）；`gateway/http-server.ts:358-360`（只统计 `activeRuns`，不做限流）；`gateway/cursor-backend.ts:527-535` 只淘汰**空闲**会话。
- 影响：消费者变慢（或 P1 那种旧 pump 残留）时事件可无限堆积；大量并发会话会同时压到 Cursor 后端。建议给队列加软上限（如 4096，超出后丢弃/报错），并加一个全局信号量（例如最多 4 个并发 run，超出返回 429/409）。

**P10 [low] 非流式 tool_calls 响应的 `message.content` 是 `""` 而不是 `null`**

- 位置：`gateway/http-server.ts:482-483`。
- 影响：OpenAI 在 tool_calls 场景通常返回 `content: null`；`""` 兼容性更好但个别严格按 schema 校验的客户端可能不接受。低成本修正：`content: toolCalls.length > 0 ? null : text`。

---

## 4. 可打包性

### 4.1 通过项

| 检查 | 结论 | 证据 |
|---|---|---|
| 原生二进制覆盖 | 通过 | 网关整体落在 `resources/gateway`（asar 外），`@cursor/sdk-win32-x64/bin/{rg.exe,cursorsandbox.exe}` 与两枚 `binding.node` 是真实文件；`asarUnpack` 之外的自动解包也覆盖了 `app.asar.unpacked/node_modules/@cursor/sdk-win32-x64`（10 个文件 / 10.3 MB） |
| 生产路径解析 | 通过 | 打包：`process.resourcesPath/gateway/dist-node/gateway/server.js`（`electron/gateway-host.ts:104-110`）；渲染：`app.asar/dist/renderer/index.html`（`electron/main.ts:141`）；`resources/gateway` 内 `dist-node/node_modules` 让 Node 从 `server.js` 向上解析到依赖（`scripts/stage-gateway.mjs:112-125` 注释与实测一致） |
| devDependencies 未入产物 | 通过 | 打包产物 `node_modules` 下只有 `@cursor/*` 与 `zod`，无 `vue/naive-ui/vite/electron-builder` |
| 端口回退 | 通过 | `preferred → +1..+10 → 0`（`gateway/http-server.ts:136`），EADDRINUSE/EACCES 才继续（`:144-151`） |
| 单实例 | 通过 | `requestSingleInstanceLock` + `second-instance` 唤回窗口（`electron/main.ts:32-42`） |
| 端口握手双保险 | 通过 | ready-file 轮询 + `CURSOR_BRIDGE_READY` 行解析（`electron/gateway-host.ts:193-231`、`:290-299`），20s 超时后带 stderr 尾巴报错 |
| 孤儿进程 | 通过 | `/internal/shutdown` → 3s → kill（`electron/gateway-host.ts:419-450`）；子进程侧 `--parent-pid` 心跳 + `disconnect`（`gateway/server.ts:112-114`、`:134-149`） |
| 证据 | 通过 | T2/T3 已用真实 portable exe（115,892,637 B）跑通 mock 冷启动 + health/models/SSE；本次未重复打包（`dist` 正被并行任务重建） |

### 4.2 问题

**K1 [medium] `app.asar` 重复打进了生产依赖（约 23 MB 死重量）**

- 位置：`electron-builder.yml:13-20`（`files` 白名单只列了 `dist/renderer/**`、`dist-node/**`、`package.json`）+ `package.json:30-33`（`dependencies: @cursor/sdk, zod`）。
- 事实：electron-builder 会**额外**把 package.json 的生产依赖打进 asar，即使 `files` 是白名单。采集到的 `app.asar`（24,474,018 B）头部里含 `node_modules/@cursor/sdk` 与 `node_modules/zod`（以及 `app.asar.unpacked/node_modules/@cursor/sdk-win32-x64` 10.3 MB）；而网关真正用的是 `resources/gateway/dist-node/node_modules`（38.4 MB / 1954 文件）。壳进程从不 import 这两个包。
- 影响：portable exe 多约 20-30 MB（压缩后），包内出现「第二份可执行二进制」，后续排查"到底加载了哪一份"会浪费时间。
- 修复：`files` 末尾加 `- "!node_modules/**/*"`（`stage-gateway.mjs` 用 `createRequire` 从根 `node_modules` 取包，不受影响）；或把这俩移到 `devDependencies` 并显式加 `- node_modules/@cursor/sdk*`（不推荐，`npm ci --omit=dev` 会拆掉 staging 源）。

**K2 [low] `asarUnpack: dist-node/**` 过宽，且 `dist-node/gateway|shared` 在 asar 内又存了一份**

- 位置：`electron-builder.yml:27-28`。
- 影响：壳只需要 `dist-node/electron/*`（其中 main 是可执行入口，未解包也能跑），把整个 `dist-node` 解包没有必要；打包产物里 `dist-node/gateway|shared`（约 70 KB）同时存在于 asar 与 `resources/gateway`，属于双份维护。
- 修复：`asarUnpack` 收窄到 `dist-node/**/*.node` 之类（本项目壳根本没有原生模块，可整段删除），并在 `files` 里排除 `dist-node/gateway/**`、`dist-node/shared/**`（只留 `dist-node/electron/**`）—— 注意 `electron/**` 里 import 的 `../shared/protocol.js` 需要保留，或改成从 renderer 侧共享。

**K3 [low] `staging` 目录放在 `buildResources` 下**

- 位置：`scripts/stage-gateway.mjs:22`（`build/gateway`）+ `electron-builder.yml:6-7`（`directories.buildResources: build`）+ `:22-25`（`extraResources.from: build/gateway`）。
- 影响：把 38 MB 运行时塞进 electron-builder 的 buildResources 目录，语义混淆（buildResources 用于 icon/entitlements 等），也让"清 build 目录"这类操作可能误删 staging。
- 修复：挪到 `.staging/gateway`（或 `dist-staging/gateway`），`extraResources.from` 同步改。

**K4 [info] 没有应用图标与版本资源**

- 位置：`build/` 下只有 `gateway/`（无 `icon.ico`）。
- 影响：产物用 Electron 默认图标；`CURSOR_BRIDGE_SKIP_RCEDIT=1` 的限制也因此没有被"真图标"验证过。发布前补一枚 `build/icon.ico`。

---

## 5. 可维护性

**总体**：模块边界干净（`shared` 无依赖 / `gateway` 不 import electron / `electron` 不 import gateway 实现 / renderer 只走 preload + HTTP），`AgentBackend` 接口把 HTTP 层与后端解耦，`GatewayError` 集中了状态码与 OpenAI `type` 映射，注释质量高且与代码一致（这点在同类项目里少见）。以下为改进项。

**M1 [medium] `CursorBackend` 零测试覆盖，且没有注入接缝**

- 位置：`gateway/cursor-backend.ts:17-20`（直接 `import('@cursor/sdk')`，`private async sdk()` 不可替换）。
- 现状：21 个测试全部跑 `MockBackend`；`CursorBackend` 的 hold-tool 状态机、`SESSION_BUSY`、`toolHoldTimeout`、agent 重建（`:247-261`）、空闲会话淘汰（`:520-536`）**没有任何自动化证据**；本次也只能用手工构造 session 的探针间接验证状态机（P1）。
- 修复：把 SDK 加载抽成可注入的工厂（`sdkFactory?: () => Promise<Sdk>`，默认动态 import），用假 SDK 覆盖：①正常流 → 文本+usage；②tool_call → hold → resume；③`AgentBusyError` → 重建一次；④hold 超时 → `TIMEOUT`；⑤cancel → 干净结束（正好也把 P1 变成回归测试）。

**M2 [medium] mock 不模拟 409 `SESSION_BUSY`，该契约无测试**

- 位置：`gateway/mock-backend.ts:97-151`（`run()` 直接产出，无"同会话并发"检查）；`test/gateway.test.mjs:433-455` 的"isolates concurrent streams"只断言两次并发（不同开场 → 不同 session）不串 id。
- 影响：`docs/API.md:153`、`README.md:177` 都把 409 作为产品行为承诺，但代码里唯一实现它的 `CursorBackend.run`（`gateway/cursor-backend.ts:176-182`）没有测试；`EventChannel.startTurn` 的 `channel busy`（`gateway/event-channel.ts:21-28`）同样没有被触发路径覆盖。
- 修复：mock 侧加一个 `sessions: Map<key, boolean>` 的"进行中"标记（或 `CURSOR_BRIDGE_MOCK_BUSY=1` 开关），补一条 409 契约测试。

**M3 [medium] 默认端口 0：每次重启端口都变，DSH 配置必然失效**

- 位置：`electron/config.ts:13`（`DEFAULTS.portPreference = 0`）、`electron/gateway-host.ts:158-174`（`--port 0`）。
- 影响：产品目标之一是"能在 DSH 设置里接入使用"，但默认每次重启都要回 UI 复制新 baseURL（`src/views/DshView.vue:72-74` 已提示）。这属于可用性缺陷而非 bug，但直接影响主场景。
- 修复：默认给一个固定端口（例如 `8787`），被占用时走既有 +1..+10 回退；UI 显示"实际端口"，并提示固定端口更适合 DSH。

**M4 [low] 死代码 / 未使用配置**

- `Session.toolNames`（`gateway/cursor-backend.ts:37` 写入 `:352`，从不读取）→ 删除；
- `Session.lastError`（`:40` 写入 `:507`，从不读取）→ 删除或接进 `/health`；
- `CursorBackendOptions.defaultModel`、`runTimeoutMs`（`:46`、`:53`）被 `Required<>` 强制但从未使用（`:73-89`）→ 删除，避免"以为有 run 级超时"的误解（当前只有 tool hold 300s 与客户端断开两种终止）；
- `scripts/stage-gateway.mjs:5` 的 `basename` 只有一个 `void basename`（`:154`）→ 删除。

**M5 [low] `toGatewayError` 把 SDK 的 400/404 一律归为 `INVALID_REQUEST`**

- 位置：`gateway/errors.ts:92-94`。
- 影响：SDK 的"模型不存在"、参数错误与本地校验失败在客户端看起来一样（400 同一 code）；`ConfigurationError` 与 HTTP 400/404 混在一起也会让 `param` 丢失。
- 修复：按 SDK 错误 `code`（`invalid_argument` / `not_found` / `unauthenticated` …）细分映射，模型相关 404 → `MODEL_NOT_FOUND`。

**M6 [low] `--host ::1` 时会 500**

- 位置：`gateway/http-server.ts:199`、`:588`（`new URL(req.url, 'http://::1')` 不是合法 base）；`isLoopback` 却允许 `::1`（`:751-753`）。
- 修复：用 `new URL(req.url, 'http://localhost')`（只解析 path/query，不依赖真实 host）。

**M7 [low] 关闭窗口 = 网关停止，没有托盘/后台模式**

- 位置：`electron/main.ts:355-357`（`window-all-closed → app.quit()`）。
- 影响：用户以为"关掉小工具，DSH 还能用"，结果 DSH 直接掉线；README 没有明确写这一点（只写了会话不持久）。建议：加托盘/最小化到托盘，或在 README §6 明写"窗口关闭即停止网关"。

---

## 6. 问题总表

| ID | 严重度 | 文件:行 | 问题 | 修复 |
|---|---|---|---|---|
| S1 | medium | `gateway/http-server.ts:574-582,604-612`；`electron/gateway-host.ts:147-156` | 默认无令牌 + `ACAO:*`，任意网页可驱动本机网关 | 壳生成一次性令牌并显示给 DSH；或 CORS 收紧 |
| P1 | medium | `gateway/cursor-backend.ts:157-172,189-193,467` | 取消后未清 `session.run`，下一轮可能收到上一轮残留/被阻塞 | cancel 清 run + pump 校验代次 + await 取消 |
| P2 | medium | `src/views/ChatView.vue:58-72,133-141`；`gateway/cursor-backend.ts:429-445` | 内置测试对话无法回答 tool_calls，会话卡 400/300s | 补 tool 结果输入或自动回占位结果；400 时清 pending |
| K1 | medium | `electron-builder.yml:13-20`；`package.json:30-33` | 生产依赖重复打进 asar（~23 MB） | `files` 加 `!node_modules/**/*` |
| S7 | medium | `package-lock.json`（@statsig/js-client）；`node_modules/@cursor/sdk/dist/esm/{index,587}.js`；`README.md:111-113` | SDK 自带 analytics/Statsig 外发面未披露 | 文档补充 + 一次真实网络观测 |
| M1 | medium | `gateway/cursor-backend.ts:17-20` | 真实后端零覆盖且无注入接缝 | 注入 sdkFactory，补 5 类用例 |
| M2 | medium | `gateway/mock-backend.ts:97-151`；`test/gateway.test.mjs:433-455` | 409 SESSION_BUSY 无测试 | mock 加并发锁 + 契约测试 |
| M3 | medium | `electron/config.ts:13` | 默认端口 0，重启后 DSH 配置失效 | 默认固定端口 + 回退 |
| S2 | low | `gateway/http-server.ts:604-612` | 未暴露 `X-Cursor-Bridge-Code`/`Retry-After` 给浏览器 | 加 `Access-Control-Expose-Headers` |
| S3 | low | `shared/redact.ts:10-21,50-55` | 未覆盖 `key_` 前缀 | 加 `key_***` 规则 |
| S4 | low | `gateway/http-server.ts:584-592` | 无控制令牌时 `/internal/*` 全开；`?token=` 可泄露 | 默认拒绝 / 仅 header |
| S5 | low | `electron/gateway-host.ts:156` | key 经子进程环境变量 | 可选：stdin/管道传递 |
| S6 | low | `gateway/http-server.ts:111-116`；`electron/gateway-host.ts:313-316` | 本地路径进日志/UI | 4xx 不记 stack；路径替换 |
| P3 | low | `gateway/http-server.ts:218,225` | HEAD `/v1/models` → 404 | 接受 HEAD |
| P4 | low | `gateway/http-server.ts:308-356`；`gateway/backend.ts:48-57` | 未实现参数/图片输入静默忽略 | 显式 501/400 或 warn |
| P5 | low | `gateway/http-server.ts:390-408` | SSE 无心跳，冷启动静默 | 立即发头 + 15s `: ping` |
| P6 | low | `gateway/errors.ts:16` | 模型不存在用 400（OpenAI 用 404） | 对齐 404 |
| P7 | low | `gateway/http-server.ts:530-542,110-117` | `/v1/models` 失败 errors +2 | 只在一处计数 |
| P8 | low | `gateway/http-server.ts:111-116` | 4xx 记 error+堆栈 | 降级为 warn、拆指标 |
| P9 | low | `gateway/event-channel.ts:38-41`；`gateway/http-server.ts:358-360` | 队列无界 / 全局并发无上限 | 队列上限 + 并发信号量 |
| P10 | low | `gateway/http-server.ts:482-483` | tool_calls 时 `content:""` | 改 `null` |
| K2 | low | `electron-builder.yml:27-28` | `asarUnpack` 过宽 + dist-node 双份 | 收窄解包范围 |
| K3 | low | `scripts/stage-gateway.mjs:22`；`electron-builder.yml:6-7,22-25` | staging 放在 buildResources 下 | 改 `.staging/gateway` |
| M4 | low | `gateway/cursor-backend.ts:37,40,46,53,352,507`；`scripts/stage-gateway.mjs:5,154` | 死代码/未用配置 | 删除 |
| M5 | low | `gateway/errors.ts:92-94` | SDK 400/404 语义被压平 | 按 code 细分 |
| M6 | low | `gateway/http-server.ts:199,588,751-753` | `--host ::1` 会 500 | URL base 用 localhost |
| M7 | low | `electron/main.ts:355-357` | 关窗口即停网关 | 托盘或文档写明 |
| S8 | info | `electron/secrets.ts:34` | Windows 上 `0o600` 无效 | 文档措辞 |
| K4 | info | `build/`（无 icon.ico） | 无应用图标/版本资源 | 补图标 |

**无 blocker / high 级代码缺陷。**

---

## 7. 复现命令

```powershell
# 1) 独立复跑现有契约测试（不重新构建，避免干扰并行打包）
cd cursor_bridge
node test/gateway.test.mjs            # 21/21 pass

# 2) 协议/安全探针（15/17，失败两项即 P7 与 P3）
cd ..
node .tmp_run/review/probe.mjs

# 3) 取消窗口状态机（P1）
node .tmp_run/review/cancel-window.mjs

# 4) asar 内容检查（需先 package:dir）
node .tmp_run/review/asar.mjs
```

> 探针脚本位于 `.tmp_run/review/`（临时目录，不入库，不修改任何产品代码）。

---

## 8. 无法验证 / 环境限制

**R1 [发布门禁] 真实后端（`@cursor/sdk`）一次运行证据都没有**

- 这是本次审查最大的风险点，但它不是"代码缺陷"，而是"验证缺口"：T2/T3 全部验证都在 `CURSOR_BRIDGE_MOCK=1` 下完成，`CursorBackend` 的每个 SDK 交互点只经过 TypeScript 类型检查。需要在有真实 Key 的普通会话里跑一次最小冒烟，逐项确认：
  1. `Cursor.models.list({apiKey})` 返回的 `id/displayName/aliases` 形状；
  2. `Agent.create({model:{id}, apiKey, tools:['mcp'], local:{cwd, settingSources:[]}})` 是否被接受（`systemPrompt` 需账号白名单，代码已规避）；
  3. `agent.send(text, {model:{id}, local:{customTools}})` 与 `local.customTools` 的 `execute(args, {toolCallId})` 是否真被调用、`args` 是否已是对象；
  4. `run.stream()` 的消息类型是否就是代码假设的 `assistant/tool_call/usage/status`（`gateway/cursor-backend.ts:456-518`），尤其 `message.message.content[].type==='text'`；
  5. `run.cancel()` 的时延（决定 P1 的实际窗口大小）；
  6. `AgentBusyError` 的 `name`（`gateway/errors.ts:89` 依赖它映射 409）；
  7. `tools:['mcp']` 是否真的把 shell/文件工具从执行器里排除（README 的安全承诺）。

**其他受限项**

- 窗口/UI 的真实渲染：本沙箱 Chromium 0x80000003 崩溃（T3 已记录）。本次审查只做了静态阅读 + `preload` 通道一致性测试，未看到截图。
- `npm run package`（portable 归档）：沙箱内 spawn EPERM（T2/T3 已记录），本次未重跑；`dist` 在审查期间被并行任务重建，`app.asar` 证据为重建前采集。
- 未做 fuzz/压力测试（超长 SSE、大量并发会话、断开重连风暴）；P9 的结论来自代码推断而非实测。

---

## 9. 发布建议（按优先级）

1. **发布门禁**：用真实 Cursor Key 跑一遍 §8 R1 的 7 项清单，结果写进 `docs/verification.md`（这一步同时决定 P1 的实际影响面）。
2. **v0.1.1 前修**（都很小）：
   - P1 取消窗口（3 行级修复 + 回归测试）；
   - S1 一次性本地令牌 / CORS 收紧（同时把 DSH 的 API Key 从"占位值"改成"真实值"，安全性和体验都更好）；
   - K1 asar 排除 node_modules（-23 MB）；
   - M3 默认固定端口（DSH 一次配置长期可用）；
   - P2 测试对话页的工具结果回路（或在 UI 明示"该页不支持工具调用"）。
3. **补测试**：M1（`sdkFactory` 注入 + 5 类 CursorBackend 用例）、M2（mock 409）——这两条做完，P1 一类问题以后不会再漏。
4. **文档**：S7（SDK analytics/Statsig）、S4（独立运行必须设控制令牌）、M7（关窗口即停网关）、P4/P6 的语义差异，写进 README/API.md。

**最终结论：SHIP。** 代码质量、安全基线（DPAPI、loopback、脱敏、渲染隔离）与 mock 契约都达到了可发布的水准；上述 medium 项属于健壮性与体验改进，不构成"必须修复才能发布"的阻塞，但 P1 与 S1 建议在下一个版本前处理，R1 的实机冒烟必须作为发布前的最后一道门。
