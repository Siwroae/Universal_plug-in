# Cursor Bridge 技术可行性验证报告

> 任务：T1 — Electron + `@cursor/sdk` + portable 打包链路可行性验证
> 验证日期：2026-10-29　验证环境：Windows 10 (19045) x64 / Node v26.3.0 / npm 11.16.0
> 验证产物：`D:\work\Universal_plug-in\.tmp_run\spike\`（一次性 spike，可随时删除）
> 本报告不包含、也没有写入任何真实 `CURSOR_API_KEY`；所有探针用的都是假 key `sk-probe-not-a-real-key`。

---

## 0. 结论速览

| # | 问题 | 结论 | 置信度 |
|---|---|---|---|
| 1 | 依赖可安装性 | ✅ 可安装。`electron@45.1.0` + `electron-builder@26.18.0` + `@cursor/sdk@1.2.0` + `vue3` + `naive-ui` + `vite` 全部装成功：340 包 / 22 s / node_modules 581 MB（其中手动补齐的 electron dist 356.8 MB） | 实测 |
| 2 | `@cursor/sdk` 本地 runtime | ✅ 包内 4 个 win32-x64 原生资产（2 个 `.node` 是 **N-API**，跨 ABI 稳定）；**在 Electron 主进程内 import + 加载原生模块 + `safeStorage` 全部实测通过**。SDK 不走 node fork，只 fork 外部 exe（`rg.exe`/`cursorsandbox.exe`/`git`） | 实测 |
| 3 | 打包链路 | ⚠️ 链路成立但**本沙箱内无法跑到最后一步**：GitHub 产物下载实测可达（electron 158 MB 下载成功、7zip 工具下载成功、winCodeSign/nsis 返回 200），但 electron-builder 的 `npm` 依赖收集与 `7za.exe` 归档都是「子进程 + 管道」，被 DSH 沙箱以 `spawn EPERM` 拦下。**在普通 Windows 会话里可完成**，命令与配置见 §3 | 实测 + 边界定位 |
| 4 | 密钥安全 | ✅ `safeStorage`（Windows DPAPI）可用，往返加解密实测通过；Electron 45 起 sync API 已废弃，需用 `encryptStringAsync` / `decryptStringAsync`（返回值是 `{ result, shouldReEncrypt }`） | 实测 |
| 5 | 无 key 验证方案 | ✅ 给出了完整 mock 设计（`CURSOR_BRIDGE_MOCK=1`）：接口清单 + 可断言行为 + 注入故障 + CI 脚本契约，见 §5 | 设计 |

**架构推荐：B —— Electron 壳 + 独立 node 子进程承载网关**（A 也实测可行，作为降级方案保留）。理由与风险见 §2.4。

---

## 1. 依赖可安装性（Q1）

### 1.1 复现命令

```powershell
# 1) 目录
New-Item -ItemType Directory -Force D:\work\Universal_plug-in\.tmp_run\spike

# 2) package.json 关键字段（type=module，@cursor/sdk 是双入口 ESM/CJS）
#    dependencies:    @cursor/sdk 1.2.0, vue ^3.5.0, naive-ui ^2.40.0
#    devDependencies: electron 45.1.0, electron-builder ^26.0.0, vite ^7.0.0

# 3) 安装（本沙箱必须带 --ignore-scripts 与 --cache）
npm.cmd install --ignore-scripts --cache D:\work\Universal_plug-in\.tmp_run\npm-cache --no-audit --no-fund
```

**关键环境事实（后续所有脚本都必须遵守）**

| 现象 | 原因 | 处理 |
|---|---|---|
| `npm.ps1` 被禁 | 执行策略 | 一律用 `npm.cmd` |
| `EPERM mkdir ...AppData\Local\npm-cache` | 沙箱只允许写工作区 | 加 `--cache D:\work\Universal_plug-in\.tmp_run\npm-cache` |
| `npm error code EPERM syscall spawn`（普通 install 失败） | npm 生命周期脚本用**管道** stdio 起子进程，沙箱禁止 | 加 `--ignore-scripts`；electron 二进制手动补（见 1.3）。**普通机器上不需要这一步**，直接 `npm.cmd install` 即可 |
| `ELECTRON_RUN_AS_NODE=1` 被环境预设 | 沙箱预设 | 启动 electron.exe 前必须 `Remove-Item Env:ELECTRON_RUN_AS_NODE`，否则 electron 会退化成纯 node，`require('electron').app` 为 `undefined` |
| GUI 子系统 exe 不阻塞 PowerShell | electron.exe 无控制台 | 用 `node` 的 `spawn(..., { stdio: 'inherit' })` 启动（`Start-Process` 在本机还会因环境里 `NO_PROXY`/`no_proxy` 大小写重复键直接抛异常） |

### 1.2 实测结果

| 指标 | 数值 |
|---|---|
| 安装耗时（`--ignore-scripts`，命中本地 cache 后重跑） | **23.5 s**（首次全量 62.7 s 时在 rebuild 阶段 EPERM 中断） |
| 包数量 | **340 packages** |
| node_modules 体积 | **581.3 MB**（含 electron dist 356.8 MB，含 24 560 文件） |
| `@cursor/sdk` + `@cursor/sdk-win32-x64` | **29.3 MB** / 439 文件 |
| npm cache 体积 | 206.3 MB |
| 安装版本 | electron 45.1.0（内置 Node 24.22.1 / Chromium 156.0.8078.49 / ABI 150）、electron-builder 26.18.0、@cursor/sdk 1.2.0、zod 4.6.7（peer 自动安装）、vue 3.5.44、naive-ui 2.45.3、vite 7.3.7 |

> ⚠️ 只在 `node_modules/@cursor/` 下装了 `sdk` 与 `sdk-win32-x64`，darwin/linux 平台包被 npm 的 `os`/`cpu` 字段自动跳过 —— 打包体积天然收敛，无需额外裁剪规则。

### 1.3 electron 二进制手动补齐（沙箱专用，普通机器跳过）

```powershell
node fetch-electron.mjs 45.1.0       # spike 内脚本：node fetch 拉 GitHub Release（158 224 448 B / 123.6 s）
Expand-Archive .tmp_run_download\electron-v45.1.0-win32-x64.zip -DestinationPath node_modules\electron\dist -Force   # 8 s / 356.8 MB / 73 文件
Set-Content node_modules\electron\path.txt -NoNewline -Value 'electron.exe'
node -p "require('./node_modules/electron')"   # → ...\electron.exe，说明 npm 包已就绪
```

---

## 2. `@cursor/sdk` 的本地 runtime 要求（Q2）

### 2.1 包结构与 win32-x64 原生资产

`@cursor/sdk@1.2.0`（18.9 MB / 425 文件）是 **纯 JS 打包产物**（`dist/esm`、`dist/cjs`、`dist/bundled`），无 postinstall、无需本地编译。原生资产全部在可选依赖 `@cursor/sdk-win32-x64@1.2.0`（10.8 MB / 11 文件）：

| 文件 | 大小 | 类型 | 作用 |
|---|---|---|---|
| `bin/rg.exe` | 5.1 MB | 独立可执行文件 | 内置 ripgrep（`grep`/`glob` 工具） |
| `bin/cursorsandbox.exe` | 0.21 MB | 独立可执行文件 | Windows 沙箱辅助程序（shell 工具隔离） |
| `vendor/tree-sitter/binding.node` | 0.45 MB | **N-API** 原生插件 | shell 命令语法分析 |
| `vendor/tree-sitter-bash/binding.node` | 1.5 MB | **N-API** 原生插件 | bash 语法 |

`binding.node` 里能查到 `napi_register_module_v1` / `node_api_*` 符号 → 走的是 **Node-API**，ABI 稳定，**不需要 `electron-rebuild` 重编译**。

包声明 `engines.node >= 22.13`；依赖 `@connectrpc/connect(-web)`、`@bufbuild/protobuf`、`@statsig/js-client`，peer 依赖 `zod ^3.25 || ^4`（务必显式写进 `dependencies`）。

### 2.2 三种宿主下的 import 冒烟（全部实测通过）

| 宿主 | Node / ABI | `import('@cursor/sdk')` | N-API `dlopen` | `@cursor/sdk/sqlite` |
|---|---|---|---|---|
| 系统 node v26.3.0 | 26.3.0 / ABI 147 | ✅ 96 exports，434 ms | ✅ tree-sitter + tree-sitter-bash | ✅ |
| **Electron 45.1.0 主进程** | 24.22.1 / ABI 150 | ✅ 96 exports，397 ms | ✅ | ✅ |
| electron.exe 以 `ELECTRON_RUN_AS_NODE=1` 运行 | 24.22.1 / ABI 150 | ✅ | ✅ | ✅ |

Electron 主进程探针原始输出（`spike/electron-test/electron-probe-result.txt`）：

```
ELECTRON_OK {"electron":"45.1.0","node":"24.22.1","chrome":"156.0.8078.49","modules":"150","napi":"10",...}
SDK_ESM_IMPORT_OK exports=96 ms=397 Agent=function
DLOPEN_OK tree-sitter pointTransferArray,nodeTransferArray,NodeMethods,getNodeTypeNamesById,getNodeFieldNamesById
DLOPEN_OK tree-sitter-bash name,language
SDK_CJS_REQUIRE_OK exports=96
```

复现：

```powershell
cd D:\work\Universal_plug-in\.tmp_run\spike
node -e "import('@cursor/sdk').then(m=>console.log('OK',Object.keys(m).length))"   # 纯 node
node launch-electron.mjs electron-test                                              # Electron 主进程探针
```

> 沙箱注意：本沙箱里 Electron 只能在 `--single-process` 下启动。默认多进程模式会在 `mojo\public\cpp\platform\platform_channel.cc` 处 `FATAL: 拒绝访问 (0x5)`——Chromium 用命名管道做 IPC，而沙箱禁止命名管道。**这是沙箱限制，与产品无关**（用户机器上正常多进程）。

### 2.3 SDK 的进程模型（决定 A/B 的关键）

对 `dist/esm/336.js`（local-executor）与 `dist/esm/index.js` 做符号扫描，可得：

- **不 fork node**：没有 `child_process.fork`，`process.execPath` 只出现在两处 —— ① 遥测信息（`execPath: process.execPath`）② 「命令是 `.js` 文件 → 用 `process.execPath` 执行它」的通用解析分支。
- **会 fork 外部 exe**：`execFile`/`spawn` 用于 shell 工具、git、`rg.exe`、`cursorsandbox.exe`，可通过 `CURSOR_RIPGREP_PATH` 覆盖 rg 路径。
- 平台包定位逻辑：`@cursor/sdk-${process.platform}-${process.arch}`，并 `nativeRequire(join(platformPkgDir,'vendor','tree-sitter'))` —— **依赖真实文件路径**，这直接决定了 §3.3 的 `asarUnpack` 要求。

**风险点（A 方案）**：Electron 主进程里 `process.execPath === electron.exe`。一旦 SDK 走到「用 execPath 执行 `.js`」那条分支，会在 Electron 里被当成 GUI 应用启动（除非子进程环境带 `ELECTRON_RUN_AS_NODE=1`，而 SDK 不负责设置）。这是一个**低概率但真实存在**的语义错位。

### 2.4 架构结论：推荐 B（Electron 壳 + 独立 node 子进程跑网关）

两条路都**技术可行**（A 已实测 import/原生/safeStorage 全通），但推荐 **B**：

```
Cursor Bridge.exe (Electron 壳, UI: vue3 + naive-ui)
  └─ 拉起子进程：electron.exe + ELECTRON_RUN_AS_NODE=1 + resources\gateway\server.mjs
        └─ 进程内 import @cursor/sdk  →  本地 HTTP 网关 (127.0.0.1:随机端口, OpenAI 兼容)
                                            └─ Cursor API (sk-... 来自 safeStorage 解密)
```

**选 B 的理由**

1. **崩溃隔离**：SDK 是 18.9 MB 巨型 bundle + 长连接 + protobuf 流；agent 侧异常不能把 UI 一起带走。子进程崩了，壳还能弹「网关已退出，点我重启」。
2. **主线程不卡**：Electron 主进程是单线程，UI IPC、托盘、窗口事件都在上面。流式推理 + 大量 JSON/proto 解析放在 main 里会和窗口抢线程。
3. **`process.execPath` 语义正确**：B 的子进程本身就是 `ELECTRON_RUN_AS_NODE=1` 的 node 环境，其 `execPath` 再被 SDK 拿去执行 `.js` 时行为与纯 node 一致（这一点已实测：`electron.exe` + `ELECTRON_RUN_AS_NODE=1` 下 SDK、sqlite、N-API 全部正常）。
4. **免装第二份 runtime**：不用打包 80 MB 的 `node.exe`，直接用 Electron 自带二进制当 node（§2.2 第三行实测）。
5. **可测试**：网关能脱离 UI 单跑（`CURSOR_BRIDGE_MOCK=1 electron.exe server.mjs`），CI 与本次 mock 验证都不需要桌面环境。
6. **可重启/可换端口**：端口占用、key 更换、SDK 升级、重载配置只动子进程。

**B 的风险与对策**

| 风险 | 对策 |
|---|---|
| 双进程与端口握手 | 子进程 `listen(0)` 后用 `process.send()`/stdout 一行 JSON 回报真实端口；壳侧 3 s 超时 → 报错面板 |
| 子进程成为孤儿 | 壳侧 `child.kill()` + 子进程 `process.on('disconnect')`/父 PID 心跳双向兜底 |
| 打包需同时产出两个入口 | 网关走 `extraResources`（不进 asar，见 §3.3），壳走 `files` + asar |
| 日志分散 | 子进程 stdout/stderr 由壳转发到统一日志文件 + UI 日志页 |

**A 方案保留为降级**（若 B 的双进程管理在实现阶段拖慢进度）：改回 main 内嵌时，必须额外处理 ①`.js` 工具分支的 execPath 语义（可设 `ELECTRON_RUN_AS_NODE` 到 SDK 子进程环境，但 SDK 不暴露该 hook，只能全进程设置——不建议）②UI 卡顿与崩溃风险。

---

## 3. 打包链路（Q3）

### 3.1 首次构建的外网依赖（实测可达）

electron-builder 首次构建需要从 GitHub 拉工具，逐个实测：

| 产物 | URL（GitHub Releases） | 大小 | 实测 |
|---|---|---|---|
| electron win32-x64 | `electron/electron/releases/download/v45.1.0/electron-v45.1.0-win32-x64.zip` | 158 224 448 B | ✅ `node fetch` 下载成功，123.6 s；解压 8 s → 356.8 MB / 73 文件 |
| winCodeSign | `electron-userland/electron-builder-binaries/releases/download/winCodeSign-2.6.0/winCodeSign-2.6.0.7z` | 5 635 384 B | ✅ HTTP 200（HEAD） |
| nsis | `.../nsis-3.0.4.1/nsis-3.0.4.1.7z` | 1 287 512 B | ✅ HTTP 200 |
| nsis-resources | `.../nsis-resources-3.4.1/nsis-resources-3.4.1.7z` | 730 800 B | ✅ HTTP 200 |
| 7zip（26.x 新增，归档用） | `electron-userland/electron-builder-binaries`（`7zip@1.0.0`） | — | ✅ **真实下载并落到 `ELECTRON_BUILDER_CACHE`**（构建日志 `downloaded label=7zip-win-x64.tar.gz progress=100%`） |

校验和（来自 `app-builder-lib@26.18.0` 的硬编码，可用于离线预置校验）：
`winCodeSign-2.6.0.7z: cdaec7154dda7cc31f88d886e2489379a0625a737d610b5ae7f62a12f16743a4`，
`nsis-3.0.4.1.7z: 9877df902530f96357d13a7a31ae2b9df67f48b11ffc9a1700a7c961574ec5fa`，
`nsis-resources-3.4.1.7z: 593a9a92ef958321293ac6a2ee61e64bf1bd543142a5bd6b3d310709cc924103`。

### 3.2 本沙箱内实际走到哪一步

```
[✔] 读取 build 配置（package.json 的 build 字段）
[✔] 使用本地 electronDist 压缩包，不联网重下 electron
[✔] 解压出 release\win-unpacked（electron.exe + resources + locales ...）
[✖] 收集 node_modules 依赖树 → spawn EPERM（electron-builder 用管道起 npm）
[✖] portable 归档 → 7za.exe execFile → spawn EPERM
```

结论：**打包链路本身没有问题，最后两步被沙箱的「禁止管道子进程」挡住**。在普通 Windows 会话（无沙箱）执行下述命令即可完成，这是 electron-builder 的标准用法，无需额外 hack。

```powershell
# 普通 Windows 会话
cd D:\work\Universal_plug-in\cursor_bridge
$env:ELECTRON_BUILDER_CACHE = "$env:LOCALAPPDATA\electron-builder\Cache"   # 或自定义可写目录
npm.cmd run build:win       # 目标脚本（待实现），等价于 npx electron-builder --win portable
```

可选：离线/弱网时用 `electronDist` 指定本地 electron zip 或解压目录（已在 spike 中实测生效）：

```jsonc
{ "build": { "electronDist": "D:/cache/electron-v45.1.0-win32-x64.zip" } }
```

### 3.3 `@cursor` 原生依赖的 asarUnpack 配置（必须）

原因：`.node` 只能从磁盘 `dlopen`，`rg.exe`/`cursorsandbox.exe` 必须以真实文件存在并可执行；asar 是封装归档，`dlopen`/`execFile` 无法直接读。SDK 自己就是按「真实目录 + `join(platformPkgDir,'vendor','tree-sitter')`」拼路径的。

```jsonc
{
  "build": {
    "appId": "com.cursorbridge.app",
    "productName": "CursorBridge",
    "asar": true,
    "asarUnpack": [
      "node_modules/@cursor/sdk-win32-x64/**",       // rg.exe + cursorsandbox.exe + 两个 .node
      "node_modules/@cursor/sdk/**"                  // 兜底：SDK 若按路径读自身资源也不会踩 asar
    ],
    "npmRebuild": false,                             // N-API，无需 rebuild；也能省掉一次 node-gyp
    "win": { "target": [{ "target": "portable", "arch": ["x64"] }] },
    "portable": { "artifactName": "CursorBridge-${version}-portable.exe" }
  }
}
```

若采用 §2.4 的 B 方案，网关代码更推荐**不进 asar**：

```jsonc
{
  "files": ["dist/**", "dist-electron/**", "package.json"],   // 壳（asar 内）
  "extraResources": [
    { "from": "gateway", "to": "gateway", "filter": ["**/*"] },                   // server.mjs 等
    { "from": "node_modules/@cursor", "to": "gateway/node_modules/@cursor" },      // 原生依赖真实路径
    { "from": "node_modules/@bufbuild", "to": "gateway/node_modules/@bufbuild" },
    { "from": "node_modules/@connectrpc", "to": "gateway/node_modules/@connectrpc" },
    { "from": "node_modules/@statsig", "to": "gateway/node_modules/@statsig" },
    { "from": "node_modules/zod", "to": "gateway/node_modules/zod" }
  ]
}
```

这样 `extraResources/gateway` 是纯文件树，子进程解析 `require` 与 `dlopen` 都不会经过 asar。**注意**：`extraResources` 的 from 需在打包前用 `npm ci --omit=dev` 的产物，避免把 devDependencies 带进去。

预期体积：electron dist 356.8 MB（未压缩）→ portable 单文件通常 95–150 MB；`@cursor` 依赖仅 +29.3 MB。可再通过 `"files"` 排除 `dist/cjs`（若只用 ESM）省下约 9 MB。

---

## 4. 密钥安全：safeStorage / DPAPI（Q4）

### 4.1 实测结果

| 项 | 结果 |
|---|---|
| `safeStorage.isAsyncEncryptionAvailable()` | `true`（Windows：`app.ready` 之后可用，底层 DPAPI，用户级作用域） |
| `encryptStringAsync('sk-probe-not-a-real-key')` | 返回 `Uint8Array/Buffer`，**54 字节**，前缀 `76 31 30` = ASCII `v10` + DPAPI blob |
| `decryptStringAsync(cipher)` | 返回 **`{ result, shouldReEncrypt }`**，`result === 原文` ✅，`shouldReEncrypt === false` |
| 同明文两次加密 | 密文**不同**（随机 IV）→ 不能用密文做相等比较 |
| 同步 API | `encryptString`/`decryptString` 在 Electron 45 **已废弃**（运行时报 deprecation），仍可用；sync 能解开 async 密文（格式一致） |
| `getSelectedStorageBackend()` | Windows 上 **不存在**（仅 Linux） |

### 4.2 调用方式（推荐写法）

```js
// main process, after app.whenReady()
import { app, safeStorage } from 'electron';
import fs from 'node:fs';
import path from 'node:path';

const file = path.join(app.getPath('userData'), 'secrets.bin');

async function saveKey(apiKey) {
  if (!(await safeStorage.isAsyncEncryptionAvailable())) throw new Error('本机不可用安全存储');
  const enc = await safeStorage.encryptStringAsync(apiKey);          // Buffer / Uint8Array
  fs.writeFileSync(file, enc, { mode: 0o600 });                      // 只落密文
}

async function loadKey() {
  if (!fs.existsSync(file)) return null;
  if (!(await safeStorage.isAsyncEncryptionAvailable())) return null;
  const { result, shouldReEncrypt } = await safeStorage.decryptStringAsync(fs.readFileSync(file));
  if (shouldReEncrypt) await saveKey(result);                        // key 轮换时自动重加密
  return result;
}
```

安全要点（写进实现规范）：
- 密文绑定 **Windows 用户账户**（DPAPI user scope）：换用户/换机器解不开——这是期望行为，UI 应提示「需重新输入 API Key」而不是报崩溃。
- 明文只允许出现在内存与发往 Cursor 的 HTTPS 请求头里；**禁止**写日志、禁止出现在渲染进程（渲染进程只要「是否已配置」布尔值 + 掩码 `sk-…abcd`）。
- 渲染进程与主进程之间只走 IPC，且渲染进程开 `contextIsolation: true` / `nodeIntegration: false` / `sandbox: true`。
- 网关若同时对外提供 HTTP，需要**独立的本地访问令牌**（随机 32 字节，同样 safeStorage 保存），而不复用 Cursor key。

---

## 5. 无 key 验证方案：`CURSOR_BRIDGE_MOCK=1`（Q5）

### 5.1 设计原则

1. **同一个接口两套实现**：网关只依赖抽象 `AgentBackend`（`listModels()` / `createRun({messages, model, tools})` → `AsyncIterable<Delta>` + `finalUsage`）；`RealCursorBackend` 包 `@cursor/sdk`，`MockBackend` 纯内存。这样 mock 覆盖的是**真实数据通路**，不是另写一套假服务器。
2. **mock 模式绝不碰真 key**：进程启动时若 `CURSOR_BRIDGE_MOCK=1`，则 key 读取函数直接短路（并可断言 `CURSOR_API_KEY` 从未被读取/从未发起外网请求）。
3. **可断言而非"看着像"**：mock 的输出由输入**确定性**推导，CI 可做字符串/结构断言。

### 5.2 必须覆盖的接口

| 方法/路径 | 说明 | mock 行为 |
|---|---|---|
| `GET /healthz` | 存活探针 | `{ status:"ok", mode:"mock", version:"x.y.z", uptimeSec }` |
| `GET /v1/models` | OpenAI 模型列表 | 固定返回 ≥2 个模型（如 `cursor-composer-2`、`cursor-auto`），字段含 `id/object:"model"/owned_by:"cursor"`；真实现由 `Cursor.models.list()` 映射 |
| `POST /v1/chat/completions` | 核心入口，`stream` true/false | 见 5.3 |
| `POST /v1/chat/completions`（带 `tools`） | 工具调用透传 | 以 env 开关返回 tool_calls 分片 |
| `GET /v1/models/{id}` | 详情（可选） | 200 / 404 |
| `OPTIONS *` | CORS 预检（DSH 侧可能非同源） | 204 |

### 5.3 可断言行为清单（每一条都写进 `scripts/verify-mock.mjs`）

**基础映射**

1. 非流式：响应 `object:"chat.completion"`、`choices[0].message.role==="assistant"`，且 `choices[0].message.content === "MOCK<roleSeq>:<sha256(lastUserMsg)[:8]>"`，其中 `roleSeq` 由请求里的 `messages[].role` 拼接（用于断言系统提示/多轮上下文被正确保留、顺序未乱）。
2. 流式（`stream:true`）：SSE 分片依次为 ≥3 个 `chat.completion.chunk`（`delta.content` 逐段拼接后等于非流式 content）、一个 `finish_reason:"stop"` 分片、`data: [DONE]`；分片 `id` 全程一致，`index` 递增。
3. 用量：请求带 `stream_options:{include_usage:true}`（或非流式）时，末尾含 `usage:{prompt_tokens,completion_tokens,total_tokens}` 且 `prompt_tokens ≈ Σ消息字符/4`（mock 用固定公式，便于断言）；真实现由 `SDKUsageMessage.usage` / `RunResult.usage`（`TokenUsage`）映射。
4. 模型选择：`model` 不在列表 → `400` + `{"error":{"type":"invalid_request_error","code":"model_not_found"}}`；`model` 缺失 → 用 `CURSOR_BRIDGE_DEFAULT_MODEL`。
5. 鉴权：网关自身令牌不匹配 → `401` + `{"error":{"code":"invalid_api_key"}}`；未配置网关令牌时（默认本机绑定）放行。

**故障与边界（全部用 HTTP 状态 + OpenAI 形状统一）**

6. `messages` 最后一条以 `TRIGGER_429` 结尾 → `429` + `Retry-After: 1`；`TRIGGER_500` → `500`；`TRIGGER_TIMEOUT` → 先发 1 个 chunk 再 30 s（可由 env 缩短）静默后断开，用于验证壳侧超时/重试策略。
7. 客户端中途 `abort`（关闭 SSE 连接）→ mock 记录一次 `RUN_CANCELLED` 到内存指标，且后续 `GET /healthz` 的 `cancelledRuns` 递增 → 断言真实后端调用了 `run.cancel()`。
8. 并发：同时发起 2 个请求，断言 `activeRuns` 峰值为 2、两条流的 `id` 不串、各自用量独立。
9. 空 `messages` → `400`；`stream:true` 但 `Accept: application/json` → 仍按 SSE（与 OpenAI 一致），并断言不抛异常。
10. 超长输入（如 200 KB 的单条 user message）→ 正常返回，验证没有悄悄截断。

**工具调用（穿透测试用）**

11. `MOCK_TOOL_CALLS=1` 且请求含 `tools` → 流式返回 `delta.tool_calls[{index:0,id:"call_mock_1",type:"function",function:{name:<首个 tool 名>,arguments:"{\"path\":\"/tmp/x\"}"}}]`，`finish_reason:"tool_calls"`；下一轮请求带回 `role:"tool"` 消息时，mock 断言能读到该 tool 结果并把它计入 `roleSeq`。

**真后端契约（无 mock 时）**

12. `CURSOR_BRIDGE_MOCK=0` 且无 key：`GET /healthz` 返回 `{status:"degraded", reason:"missing_api_key"}`，`/v1/chat/completions` 返回 `401`，**不得**在无 key 情况下尝试联网。
13. `CURSOR_BRIDGE_MOCK=1` 时断言：模块加载后 `process.env.CURSOR_API_KEY` 未被读取（用 getter 陷阱替换 env，读取即抛错）。

### 5.4 CI / 验证脚本契约

```powershell
$env:CURSOR_BRIDGE_MOCK='1'
node gateway/server.mjs --port 0 --print-port        # 打印真实端口后保持运行
node scripts/verify-mock.mjs --port <port>           # 逐条断言 5.3 的 1-11、13，失败退出码 1
```

`verify-mock.mjs` 输出形如：

```
✔ models list (2 items)
✔ non-stream completion content=MOCKuser:3f1c2ab9
✔ stream chunks=4 finish=stop [DONE]
✔ usage mapping prompt=12 completion=9
✔ model_not_found -> 400
✔ TRIGGER_429 -> 429 Retry-After=1
✔ abort propagates cancel
✔ concurrency isolation
✔ tool_calls passthrough
✔ mock mode never reads CURSOR_API_KEY
```

结论：**只要 `CURSOR_BRIDGE_MOCK=1`，CI、打包后自检、DSH 侧接入联调都不需要真实 Cursor key**；真实 key 只在最后的人工联调环节使用。

---

## 6. 对后续实现的直接输入（建议）

1. **目录**：`cursor_bridge/{electron/{main,preload},gateway/,src/（vue3+naive-ui）,docs/,scripts/}`。
2. **运行时版本锁定**：`electron@45.1.0`（Node 24.22.1 / ABI 150）、`@cursor/sdk@1.2.0`、`electron-builder@26.18.0`。若升级 electron，只需复跑 §2.2 的 import/dlopen 探针。
3. **B 方案的启动参数**：子进程 = `process.execPath`（打包后即 `CursorBridge.exe`），env 加 `ELECTRON_RUN_AS_NODE=1`，argv 指向 `resources/gateway/server.mjs`。
4. **绑定地址**：`127.0.0.1`（严禁 `0.0.0.0`），随机端口 + `GET /healthz` 握手；DSH「设置→模型→自定义模型 API」按 OpenAI 兼容约定填 `http://127.0.0.1:<port>/v1`，模型 id 用 `/v1/models` 返回的第一个。⚠️ DSH 侧该表单的字段名/是否校验 `/v1/models` 仍需在接入任务里对着真实 UI 核对一次（本报告未验证 DSH 侧行为）。
5. **必须处理的 UI 状态**：未配置 key / DPAPI 解不开（换用户）/ 子进程退出 / 端口被占用 / mock 模式徽标。
6. **禁止**：把 key 写进日志、写进打包产物、写进 URL query（只走 `Authorization` 头）。

---

## 7. 证据文件索引（全部在 `.tmp_run/spike`）

| 文件 | 内容 |
|---|---|
| `package.json` / `npm-install.log` | 依赖清单与安装日志（340 包 / 22 s） |
| `probe-native.mjs` | N-API 标记扫描 + `process.dlopen` 冒烟 |
| `electron-test/` | Electron 主进程探针（SDK ESM import、dlopen、safeStorage、CJS require） |
| `electron-test-async/` | safeStorage 新版 async API 探针（54 字节密文、`{result,shouldReEncrypt}`） |
| `electron-as-node.mjs` | `ELECTRON_RUN_AS_NODE=1` 下 SDK/sqlite/N-API 冒烟 |
| `launch-electron.mjs` / `run-electron.mjs` | 沙箱内启动 Electron 的可靠方式（spawn + `--single-process`） |
| `fetch-electron.mjs` | 用 node fetch 从 GitHub 拉 electron zip |
| `build-test/` | electron-builder portable 最小工程（含 asarUnpack 配置） |
| `.tmp_run_download/eb-build*.log` | 四次打包尝试的完整日志（含 EPERM 边界定位） |
| `.tmp_run_download/eb-cache/` | electron-builder 缓存（可见 7zip 工具已从 GitHub 真实下载） |

> 清理：`Remove-Item -Recurse -Force D:\work\Universal_plug-in\.tmp_run\spike` 即可，仓库其他目录未被改动。
