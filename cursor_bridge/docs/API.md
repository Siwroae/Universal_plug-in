# Cursor Bridge 网关 HTTP 契约

> 只监听 loopback（`127.0.0.1`，拒绝 `0.0.0.0`）。所有 JSON 响应均为 UTF-8；错误体统一为 OpenAI 形状。
> 桌面应用的网关默认端口为 **47821**（占用时 +1…+10 回退）；独立 CLI 跑法默认 `--port 0`（系统分配）。
> 启动顺序见 `gateway/server.ts`。

## 0. 启动参数与环境变量

| 参数 | 环境变量 | 默认 | 说明 |
|---|---|---|---|
| `--port <n>` | `CURSOR_BRIDGE_PORT` | `0` | 首选端口，0 = 系统分配；被占用时依次尝试 +1…+10，最后回退 0（壳固定传 47821） |
| `--host <h>` | `CURSOR_BRIDGE_HOST` | `127.0.0.1` | 只允许 loopback（`127.0.0.1` / `localhost` / `::1`） |
| `--default-model <id>` | `CURSOR_BRIDGE_DEFAULT_MODEL` | 空 | 请求未带 `model` 时使用；为空则取 `/v1/models` 第一个 |
| `--ready-file <path>` | — | — | 监听成功后写入 `{port,host,mode,defaultModel,version,pid,startedAt}` |
| `--log-file <path>` | — | — | JSONL 日志文件（同时写 stdout：`CBLOG {...}`） |
| `--parent-pid <n>` | — | — | 父进程心跳，父进程消失即退出 |
| `--workspace-dir <path>` | `CURSOR_BRIDGE_WORKSPACE` | `<cwd>/cursor-bridge-workspace` | 交给 Cursor 本地 agent 的空工作目录（不碰用户仓库） |
| `--mock` / — | `CURSOR_BRIDGE_MOCK` | 关 | mock 模式：不联网、不读 `CURSOR_API_KEY` |
| — | `CURSOR_API_KEY` | — | 真实模式必需；mock 模式**永不读取** |
| — | `CURSOR_BRIDGE_API_TOKEN` | 空 | 本地令牌；**桌面应用每次启动都会设置**，`/v1/*` 必须带 `Authorization: Bearer <token>`。未设置时默认拒绝 `/v1/*`（401），除非显式 `CURSOR_BRIDGE_ALLOW_ANONYMOUS=1`（仅测试/CLI） |
| — | `CURSOR_BRIDGE_ALLOW_ANONYMOUS` | 关 | 允许无令牌访问 `/v1/*`（网关自身的测试夹具用，桌面应用从不设置） |
| — | `CURSOR_BRIDGE_CONTROL_TOKEN` | 空 | 设置后 `/internal/*` 只认 `x-cursor-bridge-control: <token>`；未设置时仅允许「loopback + 无 Origin」（独立 CLI 场景） |
| — | `CURSOR_BRIDGE_TOOL_HOLD_TIMEOUT_MS` | `300000` | 挂起工具调用的最长等待 |
| — | `CURSOR_BRIDGE_MOCK_TIMEOUT_MS` | `30000` | `TRIGGER_TIMEOUT` 的静默时长 |
| — | `CURSOR_BRIDGE_MOCK_CHUNK_DELAY_MS` | `8` | mock 分片间隔 |
| — | `CURSOR_BRIDGE_MOCK_TOOL_CALLS` | 关 | 任意带 `tools` 的请求都返回一次 tool_call |

启动完成后 stdout 打印一行：`CURSOR_BRIDGE_READY {"port":...,...}`。

---

## 1. 端点总览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET/HEAD | `/`、`/health`、`/healthz` | 存活与统计（不需要令牌，且不返回 token/key） |
| GET/HEAD | `/v1/models` | OpenAI 模型列表（需要 Bearer） |
| GET/HEAD | `/v1/models/{id}` | 单个模型，未知 → 404（需要 Bearer） |
| POST | `/v1/chat/completions` | 核心入口（流式/非流式/tools，需要 Bearer） |
| POST | `/internal/shutdown` | 控制端点：优雅停止进程 |
| POST | `/internal/sessions/clear` | 控制端点：清空会话（下次请求重新建 agent） |
| POST | `/internal/config` | 控制端点：`{defaultModel}` 运行时更新默认模型 |
| OPTIONS | `*` | CORS 预检：本地 Origin → 204 + ACAO 回显；其它 Origin → 403 且无 ACAO |
| POST | `/v1/embeddings`、`/v1/completions`、`/v1/responses`、`/v1/images/generations`、`/v1/audio/*`、`/v1/moderations`、`/v1/files`、`/v1/batches` | **501** `NOT_SUPPORTED` + 说明文字 |
| * | 其它 | 404 `NOT_FOUND` |

**鉴权（S1）**：`/v1/*` 一律要求 `Authorization: Bearer <本地令牌>`（也接受 `x-api-key`）；缺失/错误 → 401 `AUTH`。
桌面应用首次启动生成 64 位十六进制令牌，DPAPI 加密保存在 `userData\gateway-token.bin`，可在「接入 DSH」页复制。
`/health` 不需要令牌，且 payload 不含令牌、Cursor key 或环境细节。

**CORS（S1）**：不再返回 `Access-Control-Allow-Origin: *`。只有 `http://127.0.0.1:<port>`、`http://localhost:<port>`
以及 `file://`（浏览器发送 `Origin: null`）会得到 ACAO 回显；其它 Origin 的请求直接 **403** 且不带任何 CORS 头，
预检同样处理。响应同时带 `Vary: Origin` 与 `Access-Control-Expose-Headers: X-Cursor-Bridge-Code, Retry-After`。

**HEAD**：`/v1/models`、`/v1/models/{id}`、`/health` 支持 HEAD（200 + 空 body，`Content-Length` 仍是 GET 的长度）。

---

## 2. `GET /health`

```json
{
  "status": "ok",              // 真实模式缺 key 时为 "degraded" + reason:"missing_api_key"
  "mode": "mock",              // mock | cursor
  "version": "0.1.0",
  "uptimeSec": 12,
  "host": "127.0.0.1",
  "port": 51234,
  "defaultModel": "cursor-composer-2",
  "modelsCached": false,
  "stats": {
    "requests": 5, "errors": 1, "activeRuns": 0, "peakActiveRuns": 2,
    "cancelledRuns": 0, "toolCalls": 1, "sessions": 2,
    "lastError": { "code": "RATE_LIMIT", "message": "...", "at": 1793264909000 }
  }
}
```

UI 每 2 秒轮询一次；子进程退出/无响应时壳会把状态置为 `error` 并显示原因。

---

## 3. `GET /v1/models`

```json
{ "object": "list", "data": [
  { "id": "cursor-composer-2", "object": "model", "created": 1793264900,
    "owned_by": "cursor", "display_name": "Composer 2", "description": "...", "aliases": ["composer-2"] }
]}
```

真实模式映射 `Cursor.models.list()`（缓存 5 分钟；失败 → 401/429/500 按错误映射）。mock 模式固定两个模型：`cursor-composer-2`、`cursor-auto`。

---

## 4. `POST /v1/chat/completions`

请求（OpenAI 兼容子集）：

```jsonc
{
  "model": "cursor-composer-2",          // 省略 → defaultModel；未知 → 400 MODEL_NOT_FOUND
  "messages": [{"role":"user","content":"hi"}],   // 必填、非空，最后一条不能是 assistant
  "stream": true,                         // true → SSE
  "stream_options": {"include_usage": true},
  "tools": [{"type":"function","function":{"name":"read_file","description":"...","parameters":{...}}}],
  "tool_choice": "auto",                  // 仅支持 auto / none；对象或 "required" → 501
  "session_id": "my-thread",              // 会话提示（可选，见 §7）
  "metadata": {"session_id": "..."}       // 同上
}
```

### 4.1 非流式

```json
{
  "id": "chatcmpl-…", "object": "chat.completion", "created": 1793264909, "model": "…",
  "choices": [{
    "index": 0,
    "message": { "role": "assistant", "content": "…" },
    "finish_reason": "stop",              // 有 tool_calls 时是 "tool_calls"
    "logprobs": null
  }],
  "usage": { "prompt_tokens": 12, "completion_tokens": 9, "total_tokens": 21 }
}
```

### 4.2 流式（SSE）

```
data: {"id":"chatcmpl-…","object":"chat.completion.chunk","created":…,"model":"…","choices":[{"index":0,"delta":{"role":"assistant","content":""},"finish_reason":null}]}

data: {"…","choices":[{"index":0,"delta":{"content":"…"},"finish_reason":null}]}
…
data: {"…","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}
data: {"id":"chatcmpl-…","object":"chat.completion.chunk","choices":[],"usage":{…}}    // 仅 include_usage
data: [DONE]
```

- 同一个响应内 `id` 恒定；分片按顺序到达；`[DONE]` 一定在最后。
- 首字节前若后端已失败（401/429/501…），直接返回对应 HTTP 状态 + JSON 错误；已开始推流后出错会写一个 `data: {"error":{…}}` 再补 `[DONE]`。

### 4.3 usage

优先用后端上报（`SDKUsageMessage.usage`），缺失时按字符数估算：`prompt_tokens = ceil(Σ消息字符/4)`、`completion_tokens = ceil(内容字符/4)`。mock 模式永远使用该公式，便于断言。

---

## 5. 错误码映射

```json
{ "error": { "message": "…", "type": "authentication_error", "param": null, "code": "AUTH" } }
```

| code | HTTP | type | 触发 |
|---|---|---|---|
| `AUTH` | 401 | `authentication_error` | Cursor key 无效/未配置；本地令牌不匹配 |
| `RATE_LIMIT` | 429（带 `Retry-After: 1`） | `rate_limit_error` | Cursor 限流；或全局并发已满（默认最多 4 路） |
| `TIMEOUT` | 504 | `timeout_error` | 运行超时 / 工具挂起超时 / mock `TRIGGER_TIMEOUT` |
| `SERVER` | 500 | `server_error` | 其它后端失败 |
| `INVALID_REQUEST` | 400 | `invalid_request_error` | 请求体不合法、消息形状错误、JSON 解析失败、非 text 的 content part |
| `MODEL_NOT_FOUND` | 404 | `not_found_error` | `model` 不在 `/v1/models` |
| `SESSION_BUSY` | 409 | `invalid_request_error` | 同一会话已有进行中的流 |
| `NOT_SUPPORTED` | 501 | `invalid_request_error` | 未实现的端点/参数（含 `max_tokens`/`temperature` 等） |
| `NOT_FOUND` | 404 | `not_found_error` | 未知路径 |

错误响应同时带 `X-Cursor-Bridge-Code: <code>`（限流另带 `Retry-After`）。

---

## 6. 工具调用桥（hold 模式）

```
客户端                         网关                                 Cursor agent
  │ POST tools=[read_file] ───▶ │
  │                             │ Agent.create(tools:['mcp'], customTools:{read_file})
  │                             │ run.stream() 泵读到模型发起工具调用
  │ ◀── SSE: delta.tool_calls ──│  execute(args) 被调用 → 记录 pending、结束本轮响应
  │      finish_reason=tool_calls│  （run 被挂起，不消耗 HTTP 连接）
  │ POST role:"tool" ─────────▶ │  resolve pending → 同一个 run 继续
  │ ◀── SSE: 剩余文本/结束 ──────│
```

约束（都会显式报错而不是卡死）：

- 同一会话同一时刻只允许 **一个** 挂起的工具调用；第二个 `execute` 立即失败。
- 挂起超时 `CURSOR_BRIDGE_TOOL_HOLD_TIMEOUT_MS`（默认 300s）→ 以 `TIMEOUT` 结束该 run。
- 客户端中途断开 → `run.cancel()`，`stats.cancelledRuns` +1。
- 工具结果缺失（下一轮最后一条不是 `role:"tool"`）→ 400 `INVALID_REQUEST`。
- 模型只会看到 `mcp` 工具族（自定义工具），没有 shell / 文件 / 网络工具权限。

---

## 7. 会话复用（agent 复用）与丢失

会话键解析优先级：

1. 请求头 `x-cursor-bridge-session-id`
2. body `session_id`
3. body `metadata.session_id` / `metadata.conversation_id`
4. 否则：`sha256(model + 前两条消息)` —— 会话开场不变，后续轮次自然命中同一个键

命中后复用同一个 Cursor agent：只把「最后一条 assistant 之后的新消息」发给 agent（客户端每轮都重发完整历史，网关只取增量）。系统提示在新建 agent 时内联进首条用户文本（Cursor 的 `systemPrompt` 选项需要账号级白名单，默认不用）。

**丢失规则**：会话表只在网关进程内存里。应用退出、网关重启、切换 API Key、清空会话、空闲 30 分钟或超过 64 个会话（LRU）都会丢弃会话——下一次请求会重新创建 agent（首轮更慢）。客户端改写历史不会被重放。

---

## 8. 控制端点

```powershell
# 停止（壳在退出时使用；3 秒后仍未退出会被强杀）
curl -X POST -H "x-cursor-bridge-control: $CTL" http://127.0.0.1:<port>/internal/shutdown

# 清空会话
curl -X POST -H "x-cursor-bridge-control: $CTL" http://127.0.0.1:<port>/internal/sessions/clear

# 运行时切换默认模型（不重启网关，不动已有会话）
curl -X POST -H "content-type: application/json" -H "x-cursor-bridge-control: $CTL" `
  -d '{"defaultModel":"cursor-auto"}' http://127.0.0.1:<port>/internal/config
```

---

## 9. 示例

> T7 起 `/v1/*` 必须带本地令牌（`Authorization: Bearer <token>`）。桌面应用里从「接入 DSH」页复制；
> 独立 CLI 运行时用 `CURSOR_BRIDGE_API_TOKEN=<令牌>` 启动网关。
> 下面按 **PowerShell** 写（JSON 里的引号写成 `\"`，PowerShell 传参时正好还原）；cmd 里请改用 `--data-binary @body.json`。

```powershell
$token = "<本地令牌>"
$base  = "http://127.0.0.1:47821/v1"

# 非流式
curl.exe -s -X POST "$base/chat/completions" `
  -H "Authorization: Bearer $token" -H "content-type: application/json" `
  -d '{\"messages\":[{\"role\":\"user\",\"content\":\"你好\"}]}'

# 流式
curl.exe -N -X POST "$base/chat/completions" `
  -H "Authorization: Bearer $token" -H "content-type: application/json" `
  -d '{\"messages\":[{\"role\":\"user\",\"content\":\"你好\"}],\"stream\":true,\"stream_options\":{\"include_usage\":true}}'

# 测限流映射（mock 模式）
curl.exe -s -X POST "$base/chat/completions" `
  -H "Authorization: Bearer $token" -H "content-type: application/json" `
  -d '{\"messages\":[{\"role\":\"user\",\"content\":\"TRIGGER_429\"}]}'
```
