# 把 Cursor Bridge 接入 DeepSeek Harness（DSH）

> 目标：在 DSH 里新增一个"提供商"，让它的模型走本机的 Cursor Bridge 网关。
> 全程只需要三个值：**API 地址**、**API 密钥（= Cursor Bridge 的本地令牌）**、**模型 ID**。
> 本文按 DSH 当前版本的界面文案写（`设置 → 模型 → 添加模型提供商 → 添加方式：自定义模型 API`）；个别版本的字段措辞可能略有差异，字段对应关系不变。

---

## 0. 先自查（30 秒）

在 Cursor Bridge 窗口里确认三件事，缺一件后面一定失败：

| 检查 | 位置 | 期望 |
|---|---|---|
| 网关在跑 | 概览 →「网关状态」 | 标签是「运行中」，右侧显示 `http://127.0.0.1:47821/v1`（端口可能不同） |
| Cursor Key 已保存 | 概览 →「Cursor API Key」 | 显示「已保存 sk-…abcd」；若是「未配置」，先粘贴 Key → 保存 |
| 拿到本地令牌 | 「接入 DSH」页 | 显示 64 位十六进制串，点「复制」（或「一键复制全部」） |

命令行旁证（可选，`<令牌>` 换成刚复制的串）：

```powershell
curl.exe -s http://127.0.0.1:47821/health
# → {"status":"ok","mode":"cursor","port":47821,...}

curl.exe -s -H "Authorization: Bearer <令牌>" http://127.0.0.1:47821/v1/models
# → {"object":"list","data":[{"id":"cursor-composer-2",...}]}
```

- `health` 返回 `"mode":"mock"` 说明你在 mock 模式下跑（不会有真实模型输出）。
- `/v1/models` 返回 `401` → 令牌不对；`curl` 报"无法连接" → 网关没启动或端口不是 47821（看窗口右上角）。

---

## 1. 逐步接入

1. 打开 **DeepSeek Harness → 设置 → 模型**。
2. 点 **「添加模型提供商」**。
3. 「添加方式」选 **「自定义模型 API」**
   （另一种「第三方模型提供商」是内置目录，Cursor 不在里面，选错就填不了地址）。
4. 按下面这张表填表单：

   | 表单字段 | 填什么 | 说明 |
   |---|---|---|
   | **Provider / 路由 ID** | `cursor-bridge` | 小写字母开头，只允许小写字母、数字、连字符（`^[a-z][a-z0-9]*(-[a-z0-9]+)*$`）。它同时也是本机保存凭证的名字，改它就等于新建一个提供商 |
   | 显示名称（可选） | `Cursor Bridge` | 只影响界面显示 |
   | **协议 / 类型** | **OpenAI**（OpenAI Chat Completions） | **不要选 Anthropic**：本网关实现的是 OpenAI Chat Completions，不是 Anthropic Messages |
   | **API 地址** | `http://127.0.0.1:47821/v1` | 必须以 `http://` 或 `https://` 开头，**结尾的 `/v1` 不能省**（DSH 会在后面拼 `/chat/completions`、`/models`） |
   | **API 密钥** | **「接入 DSH」页的本地令牌**（64 位十六进制） | ⚠️ 不是 Cursor Key（`sk-…`），也不是随便一个占位值。网关会校验它，填错一律 `401` |
   | **模型目录** | 见 §2 | 至少要有 1 个模型才能保存 |

5. 点 **「保存」**。保存成功后「模型」页会出现该提供商卡片，卡片上显示「API 密钥已配置」。
6. 回对话界面，在模型选择器里选 `cursor-composer-2`（或你加入的模型 id），发一条 `你好` 验证。

---

## 2. 模型目录：两种填法

**A. 让 DSH 自己拉（推荐，如果界面上有「列出模型/从端点获取」按钮）**
DSH 会带令牌请求 `GET {API 地址}/models`，本网关支持（返回 `/v1/models` 的内容），列表里会出现：

- `cursor-composer-2`（mock 模式也有）
- `cursor-auto`
- 真实模式下还有你账号可用的其它模型（来自 `Cursor.models.list()`，缓存 5 分钟）

**B. 手动「添加模型」**
只填 **模型 ID** 就能用（`cursor-composer-2`）。其余字段留空即用提供商默认值：

| 字段 | 建议 | 说明 |
|---|---|---|
| 模型 ID | `cursor-composer-2` | 必须是 `/v1/models` 里出现的 id，否则网关返回 `400 MODEL_NOT_FOUND` |
| 显示名称 | 留空 | 留空时显示模型 ID |
| 上下文窗口 | 留空 | 只影响 DSH 本地的上下文裁剪提示；Cursor 侧不接受该参数 |
| 最大输出 token 数 | 留空 | 同上——**本网关对 `max_tokens` 返回 501**（见 README §2） |
| 推理等级 / 模型选项 | 不要加 | 本网关不转发 `reasoning_effort`；加了只会让你以为生效 |

---

## 3. 验证接入成功

| 观察点 | 成功表现 |
|---|---|
| Cursor Bridge → 概览 →「计数」 | 「请求」数字 +1；「错误」保持 0；「会话」≥1 |
| Cursor Bridge → 日志 | 出现 `chat/completions` 相关条目，**没有任何 key/令牌明文**（日志已脱敏） |
| DSH 对话 | 正常出字；流式时逐字出现（SSE 生效） |
| 再发一条 | 变快（复用了同一个 Cursor agent 会话；会话只在内存里，重启网关会重新变慢） |

想先排除 DSH 的因素，就用 Cursor Bridge 的 **「测试对话」页**：它和 DSH 走**完全同一条** `POST /v1/chat/completions`（渲染进程直连网关，带同一个令牌）。那边能通、DSH 不通，问题就在 DSH 的字段填法上。

---

## 4. 排错对照表

| DSH 侧现象 | 网关实际返回 | 原因 | 处理 |
|---|---|---|---|
| 保存时提示密钥缺失/无效 | — | 密钥栏空着，或填成了 Cursor Key | 复制「接入 DSH」页的 64 位令牌重填 |
| 发消息报鉴权错误（401） | `401 {"error":{"code":"AUTH"}}` | ① 令牌填错/过期（重置过 `gateway-token.bin`）② 网关重启后令牌只存在于本次运行（页面提示「令牌未持久化」） | 重新复制令牌；若令牌文件被删过，回 DSH 更新 |
| 连接被拒绝 / 请求超时 | 无响应 | ① 网关没启动（概览灯不是「运行中」）② 端口变了（47821 被占用，回退到 47822…） | 启动网关；把 DSH 的 API 地址改成窗口右上角的实际端口 |
| 404 | `404 {"error":{"code":"NOT_FOUND"}}` | API 地址少了 `/v1`，或写成了 `/v1/chat/completions` | 只填到 `http://127.0.0.1:47821/v1` |
| 404 模型不存在 | `404 {"error":{"code":"MODEL_NOT_FOUND"}}` | 模型 ID 打错，或账号下没有该模型 | 用 `/v1/models` 里的 id（注意大小写与连字符） |
| 429 | `429 {"error":{"code":"RATE_LIMIT"}}` + `Retry-After` | Cursor 侧限流/额度 | 等一会儿再试；降低并发；检查 Cursor 套餐额度 |
| 504 / 长时间无输出 | `504 {"error":{"code":"TIMEOUT"}}` | 任务太长、工具挂起超时（默认 300s） | 拆小任务；先跑简单提示确认链路 |
| 409 | `409 {"error":{"code":"SESSION_BUSY"}}` | 同一会话并发了两条请求 | 串行发送；不要在同一个会话里并发提交 |
| 501 | `501 {"error":{"code":"NOT_SUPPORTED"}}` | DSH 发了 embeddings / responses / `n>1` / 强制 `tool_choice` | 改用 Chat Completions；关掉该功能的对应开关 |
| 403 且无 CORS 头 | `403` | 请求带了非本机 `Origin`（少见，通常是浏览器插件/代理转发） | 直连 `127.0.0.1`，不要经过第三方代理 |
| 有字但内容像模板 | `MOCK...` 开头 | 处在 mock 模式（`CURSOR_BRIDGE_MOCK=1`） | 正常启动程序（不带该环境变量）后重启网关 |

> 需要更底层的信息时，看 `%APPDATA%\cursor-bridge\logs\cursor-bridge.log`（已脱敏），或 Cursor Bridge 的「日志」页（可一键复制）。

---

## 5. 回滚 / 清理

| 想撤销什么 | 怎么做 |
|---|---|
| 只停用接入 | DSH「模型」页删除 `cursor-bridge` 提供商（或把它禁用）。不影响 Cursor Bridge |
| 换新令牌 | 关闭 Cursor Bridge → 删除 `%APPDATA%\cursor-bridge\gateway-token.bin` → 重启（生成新令牌）→ 回 DSH 更新 API Key |
| 换 Cursor Key | Cursor Bridge 概览 →「清除」→ 重新粘贴保存（网关会重启，**所有会话丢失**） |
| 完全卸载 | 删安装目录（或「设置 → 应用」卸载）→ 删 `%APPDATA%\cursor-bridge`（配置/密钥/日志）与 `%LOCALAPPDATA%\CursorBridge`（boot.log） |
| 临时排障把端口改坏了 | 删 `%APPDATA%\cursor-bridge\config.json` 里的 `portPreference`（或整个文件），重启回到 47821 |

---

## 6. 附：不经过 DSH 的直连验证（复制即用）

> 下面是 **PowerShell** 写法：JSON 里的双引号要写成 `\"`（PowerShell 传参给 `curl.exe` 时会把反斜杠吃掉，正好还原成合法 JSON）。
> 若你在 **cmd.exe** 里跑，请把 `-d '{\"...\"}'` 换成 JSON 文件：`--data-binary @body.json`（文件内容用不带 BOM 的 UTF-8）。

```powershell
# 0) 令牌（从「接入 DSH」页复制）
$token = "<粘贴本地令牌>"
$base  = "http://127.0.0.1:47821/v1"

# 1) 模型列表
curl.exe -s -H "Authorization: Bearer $token" "$base/models"

# 2) 非流式
curl.exe -s -X POST "$base/chat/completions" `
  -H "Authorization: Bearer $token" -H "content-type: application/json" `
  -d '{\"model\":\"cursor-composer-2\",\"messages\":[{\"role\":\"user\",\"content\":\"用一句话介绍你自己\"}]}'

# 3) 流式（逐块打印）
curl.exe -N -X POST "$base/chat/completions" `
  -H "Authorization: Bearer $token" -H "content-type: application/json" `
  -d '{\"model\":\"cursor-composer-2\",\"stream\":true,\"stream_options\":{\"include_usage\":true},\"messages\":[{\"role\":\"user\",\"content\":\"数到三\"}]}'
```

期望：① 返回模型列表；② 返回 `chat.completion`，`choices[0].message.content` 有内容；③ 一串 `data: {...}` 分片 + 末尾 `data: [DONE]`（15 秒内还会有 `: ping` 心跳）。

协议细节（错误码全集、会话键、工具挂起、CORS）见 [API.md](API.md)。
