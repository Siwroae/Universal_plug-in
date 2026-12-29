# 打包产物、启动方式与常见问题

> 本文对应 Cursor Bridge v0.1.0 的三种 Windows 产物，以及两类现场问题：
> ①「双击 portable exe 弹出 `Error writing temporary file`」（NSIS 自解压写 `%TEMP%` 失败）；
> ②「双击 exe 没反应 / 立即退出、退出码 `0x80000003`」（**把程序放在 DSH 工作区里运行**时会出现，见 §2.4）。
> 生成的产物都未做代码签名（无证书），首次运行 Windows SmartScreen 会提示「未知发布者」，
> 选「更多信息 → 仍要运行」即可。

---

## 0. 一句话：产物请复制到工作区外再运行

从 `D:\work\Universal_plug-in\cursor_bridge\dist\...` 里**直接双击** exe，在装了 DSH 的机器上会失败：
DSH 给工作区加了拒绝 ACL（`Everyone:(CI)(DENY)(S,DC)`），Chromium 的沙箱进程无法在该目录创建
AppContainer/缓存，CHECK 失败 → 进程以 `0x80000003` 退出、窗口不出现。**把 exe（或解压后的目录）复制到
`C:\`、`%USERPROFILE%` 等普通目录再运行即可正常开窗**。详见 §2.4。

---

## 1. 产物清单（v0.1.0，本次构建）

| 产物 | 大小（字节） | SHA256 | 说明 |
|---|---:|---|---|
| `dist\CursorBridge-0.1.0-portable.exe` | 115,576,571 | `f6d6b64a89af1ad2d0837b6942f6e5d125c2c9fc01a07304886129f45355ab23` | 单文件便携版。**自解压**到 `%TEMP%\CursorBridge` 再运行，首启约 35 秒 |
| `dist\CursorBridge-0.1.0-win-x64.zip` | 173,399,522 | `f988c43a1428bc31213d86cfb35186deecb6706f9c2804f0dce6bb001185ef48` | **推荐分发**：绿色包，解压即用，不经过 NSIS，首启 1 秒内 |
| `dist\CursorBridge-Setup-0.1.0.exe` | 130,197,519 | `f0a6185f7154ecf86e4615342f8f685180ba531a8fe3a1746cf1211fef391198` | NSIS 安装包（可选安装目录、开始菜单/桌面快捷方式），安装后启动 |

> 本轮（T7）相比上一版的体积变化：`app.asar` 从 24.4 MB / 888 项降到 **102 KB / 28 项**——
> 生产依赖不再重复打进 asar（K1），渲染进程改到 `dist-renderer/` 后才真正进入 asar（P0-2）。
> 之前 asar 里既没有 UI（`dist` 被当作输出目录排除），又多塞了 23 MB 的 `node_modules`。

校验方式（cmd / PowerShell 均可）：

```bat
certutil -hashfile "dist\CursorBridge-0.1.0-portable.exe" SHA256
certutil -hashfile "dist\CursorBridge-0.1.0-win-x64.zip" SHA256
certutil -hashfile "dist\CursorBridge-Setup-0.1.0.exe" SHA256
```

> 版本号取自 `package.json`，下次构建会替换成新版本；以 `dist\` 里实际文件为准，
> 本文档的 hash 只对 v0.1.0 的这次构建有效（NSIS 会写入时间戳，重建后 hash 会变）。

---

## 2. 三种产物的启动方式与冷启动时间

### 2.1 绿色包 zip（最省事、最不容易被环境卡住）

```bat
:: 1) 解压（资源管理器右键「全部解压缩」，或命令行）
powershell -NoProfile -Command "Expand-Archive -Path dist\CursorBridge-0.1.0-win-x64.zip -DestinationPath D:\Apps\CursorBridge -Force"

:: 2) 直接运行
D:\Apps\CursorBridge\CursorBridge.exe
```

- 不写临时目录、不需要管理员权限、不受 NSIS 自解压策略影响。
- 冷启动：约 0.5 秒出窗口（`win-unpacked` 实测 0.46–0.5 s）。
- 卸载 = 删除整个目录（配置/日志在 `%APPDATA%\cursor-bridge`，即 Roaming；如需彻底清理由手动删除）。

### 2.2 安装包 `CursorBridge-Setup-0.1.0.exe`

```bat
dist\CursorBridge-Setup-0.1.0.exe
```

- 默认装到 `%LOCALAPPDATA%\Programs\CursorBridge`（当前用户，不需要管理员）；
- 可选「为所有用户安装」和自定义目录，装完自动创建开始菜单/桌面快捷方式；
- 卸载走「设置 → 应用 → Cursor Bridge」或安装目录里的 `Uninstall CursorBridge.exe`；
- 冷启动：与绿色包相同（0.5 秒级），安装本身约 10–20 秒。

### 2.3 单文件 portable exe

```bat
dist\CursorBridge-0.1.0-portable.exe
```

- 每次启动都会把内容自解压到 `%TEMP%\CursorBridge`，然后再拉起 `CursorBridge.exe`；
- **首启约 35 秒**（110 MB 解压 + 启动），之后同一次运行的后续启动仍会重新解压，看到「无窗口」的黑屏期是正常的，不要连续点两次；
- 如果解压阶段就报错（本文 §3），改用 zip 或安装包即可，产品功能完全一致。

### 2.4 必须放在工作区外运行（DSH 工作区 ACL，现场已确认）

**症状**：从 `D:\work\Universal_plug-in\...`（DSH 工作区）里双击产物，进程**立即退出**，退出码
`-2147483645`（十六进制 `0x80000003`，`STATUS_BREAKPOINT`），窗口不出现；`%APPDATA%\cursor-bridge`
（userData）甚至没有被创建。加 `--disable-gpu` 也一样。**把同一份 exe 复制到 `C:\Users\<你>\...` 后双击则正常出窗口。**

**根因**：DSH 给工作区目录加了拒绝 ACL，Chromium 的沙箱子进程在这个目录下无法创建
AppContainer / 写 GPU 缓存，触发内部 CHECK（stderr 可见 `Unable to move the cache: 拒绝访问 (0x5)`、
`Gpu Cache Creation failed`）→ 直接 abort。与本程序、与 Electron 45 都无关：
用**最小 Electron 窗口程序**做 A/B 也一样，例如把 Electron 43.3.0 解压到工作区目录运行同样 `0x80000003`，
解压到用户目录运行正常。

可以用 `icacls` 复现这条 ACL：

```bat
icacls "D:\work\Universal_plug-in" | findstr /i "DENY"
:: 典型的 DSH 工作区会看到 Everyone:(CI)(DENY)(S,DC) 之类条目
```

**解决办法（任选）**：

1. **推荐**：把产物复制/解压到工作区外再运行，例如

   ```bat
   mkdir "%USERPROFILE%\Apps\CursorBridge"
   powershell -NoProfile -Command "Expand-Archive -Path dist\CursorBridge-0.1.0-win-x64.zip -DestinationPath '%USERPROFILE%\Apps\CursorBridge' -Force"
   "%USERPROFILE%\Apps\CursorBridge\CursorBridge.exe"
   ```

   （安装包本身就装到 `%LOCALAPPDATA%\Programs`，天然在工作区外。）

2. 万不得已时可以加 `--no-sandbox` 直接在工作区内启动：

   ```bat
   dist\win-unpacked\CursorBridge.exe --no-sandbox
   ```

   **安全代价**：Chromium 的沙箱被关闭，恶意网页若能被渲染进程加载就少了一道隔离。本程序只加载
   本地打包页面、且渲染进程 `nodeIntegration:false` / `contextIsolation:true` / `sandbox:true`，
   风险有限；但仍建议只用它做临时排障，日常使用还是复制到外面。

3. 需要确认启动到底卡在哪一步时，看启动面包屑：

   ```bat
   type "%LOCALAPPDATA%\CursorBridge\boot.log"
   ```

   正常会依次出现 `main-loaded` → `single-instance-lock-acquired` → `waiting-for-ready` →
   `app-ready` → `userdata-ready` → `renderer-finished-load`；如果只有 `main-loaded` 就没了，
   说明崩在 Chromium 初始化（即上面这条 ACL/沙箱问题）；如果出现 `renderer-failed-load`，
   则是界面文件缺失（本轮 P0-2 已修，asar 内现在一定有 `dist-renderer/`）。

> 补充：`npm run smoke:packaged` 会带 `--single-process`（受限会话唯一能起来的方式），而且它跑的是
> **无窗口**的 headless 自检，所以**不能**用它证明「双击能开窗」。要验证开窗请在工作区外的普通桌面会话里用
> `npm run smoke:plain`（它不加任何 Chromium 开关，断言窗口可见、`#app` 挂载、`capturePage` 截图）。

---

## 3. 报错：`Error writing temporary file. Make sure your temp folder is valid.`

这是 **NSIS 自解压壳**（portable exe 的外壳）在写 `%TEMP%` 时失败，**不是 Cursor Bridge 本身崩溃**：
同一个 exe 在干净环境里可以正常启动（本仓库 `scripts/smoke-packaged.mjs` 用它跑过 17/17 项 headless 自检），
所以问题出在「解压这一步」与那台机器的临时目录/安全软件之间。若报的是「双击无反应 / 0x80000003」而不是
本节的临时文件错误，请看 §2.4（工作区 ACL）。

### 3.1 五分钟定位（在报错的那台机器上，用 cmd 逐条执行）

```bat
:: 1) 看临时目录是否有效（必须有输出且路径存在）
echo %TEMP%
echo %TMP%
if not exist "%TEMP%" echo [问题] TEMP 指向的目录不存在

:: 2) 看能不能写文件（这一步失败就是根因）
echo t > "%TEMP%\cb-temp-test.txt"
type "%TEMP%\cb-temp-test.txt"
del "%TEMP%\cb-temp-test.txt"

:: 3) 看磁盘空间（TEMP 所在盘至少留 1 GB）
powershell -NoProfile -Command "Get-PSDrive C | Select-Object Name,@{n='FreeGB';e={[math]::Round($_.Free/1GB,1)}}"

:: 4) 看是否残留了上次解压的目录 / 进程占着文件
dir "%TEMP%\CursorBridge"
tasklist | findstr /i CursorBridge
```

判定：

| 现象 | 结论 | 处理 |
|---|---|---|
| 第 1 条路径不存在 / 指向已卸载盘符 / 是 UNC 或超长路径 | `%TEMP%` 被改坏了 | 见 §3.3「修复临时目录」 |
| 第 2 条写入失败（拒绝访问） | 权限或安全软件拦截 | 见 §3.4「杀软/受控文件夹」 |
| 第 3 条可用空间 < 300 MB | 磁盘满 | 清理磁盘或把 TEMP 指到大盘 |
| 第 4 条里已有 `CursorBridge` 目录且有 `CursorBridge.exe` 在跑 | 上一次解压的实例还活着 | 结束进程、删掉 `%TEMP%\CursorBridge` 再启动 |
| 以上都正常 | 可能是安全软件在解压过程中删文件 | 见 §3.4，或直接用 zip/安装包 |

### 3.2 直接绕开（推荐给最终用户）

**不需要修任何环境**，把产物换成不用自解压的两种之一：

1. 发 `CursorBridge-0.1.0-win-x64.zip`，用户解压后运行 `CursorBridge.exe`；
2. 或发 `CursorBridge-Setup-0.1.0.exe` 安装包。

两者与 portable exe 功能完全一致，只是不经过 NSIS 的解压步骤。

### 3.3 修复临时目录（如果 TEMP 真的坏了）

```bat
:: 以当前用户重建一个干净的临时目录（不需要管理员）
mkdir "C:\Temp"
setx TEMP "C:\Temp"
setx TMP  "C:\Temp"
:: 关掉并重新打开 cmd / 资源管理器，让新变量生效后再次运行 exe
```

如果 `setx` 后依然报错，检查注册表 `HKCU\Environment` 里的 `TEMP`/`TMP` 是否被其它软件（老版本
清理工具、某些同步盘客户端）反复改回无效路径。

### 3.4 安全软件 / 受控文件夹

- Windows Defender「受控文件夹访问」开启时，未签名程序写 `%TEMP%` 可能被拦：
  「Windows 安全中心 → 病毒和威胁防护 → 勒索软件防护 → 受控文件夹访问」，把 `%TEMP%` 或该 exe 加入允许列表；
- 第三方杀软（360、火绒、卡巴斯基等）经常在解压时把 `CursorBridge.exe` 或 `rg.exe` 隔离：
  在隔离区恢复并把解压目录/`%TEMP%\CursorBridge` 加入排除项；
- 企业环境（AppLocker/SRP）可能禁止从 `%TEMP%` 执行 exe —— 这种情况下 portable 一定失败，
  请用 zip 解压到 `D:\Apps\...` 或安装包装到 `%LOCALAPPDATA%\Programs`。

### 3.5 其它常见触发条件

- 从**压缩包预览窗口**（WinRAR/7-Zip 双击 exe）直接运行 —— 先解压到本地磁盘；
- 从**网络共享 / U 盘 / 只读介质**运行 —— 复制到本地磁盘；
- 同时点了两次 portable exe —— 第二次会在同一 `%TEMP%\CursorBridge` 目录上冲突，等第一次启动完或结束残留进程；
- 系统盘剩余空间不足 300 MB —— NSIS 解压需要约 430 MB 的临时空间。

> 小提示：`unpackDirName: CursorBridge` 定义在 `electron-builder.yml`，
> 想换成别的目录名可以改它后重新 `npm run package`。

---

## 4. 重新构建这些产物

前置：`npm install`（受限会话用 `npm.cmd install --ignore-scripts --cache <dir>`）、Node 22.13+。

```bat
:: 一键（默认 = portable + 顺手产出 zip）
pack.bat

:: 只出绿色包（最快、最稳定）
pack.bat zip

:: 只出安装包
pack.bat nsis

:: 只出未压缩目录（调试用）
pack.bat dir

:: 打包 + UI 自检（mock 模式，不需要真实 key）
pack.bat smoke
```

等价的 npm 命令：

```powershell
npm run package        # → dist\CursorBridge-<version>-portable.exe
npm run package:zip    # → dist\CursorBridge-<version>-win-x64.zip（要求先有 dist\win-unpacked）
npm run package:nsis   # → dist\CursorBridge-Setup-<version>.exe
npm run package:dir    # → dist\win-unpacked\

# 冒烟（mock 模式，不需要真实 key）
npm run smoke:headless # 壳 + 网关子进程的 headless 自检（不建窗口，沙箱可跑）
npm run smoke:packaged # 对打包后的 exe 跑同一套 headless 自检（仍不建窗口）
npm run smoke:plain    # 真正开窗自检（不加任何 Chromium 开关；需普通桌面会话 + 工作区外运行）
```

### 4.1 受限/离线会话的开关

electron-builder 会派生子进程（7za、makensis）并下载 electron/NSIS 工具，在「禁止管道子进程」或离线
的会话里需要：

```powershell
$env:ELECTRON_DIST='D:\cache\electron-v45.1.0-win32-x64.zip'   # 不联网重下 electron
$env:ELECTRON_BUILDER_CACHE='D:\cache\eb'                       # NSIS/7zip 工具缓存（含 nsis-3.0.4.1、nsis-resources-3.4.1、7zip@1.0.0）
$env:CURSOR_BRIDGE_SKIP_RCEDIT='1'                              # 跳过 exe 图标/版本资源编辑（无签名证书时也可省这一步）
npm run package
```

`scripts/package.mjs` 会**自动探测**本会话是否禁止管道子进程（用一个 `spawnSync(..., {stdio:'pipe'})`
探针），命中时自动加 `--import scripts/unpipe-child-stdio.mjs`，把 7za/makensis 的 stdio 重定向到文件，
从而在沙箱里也能产出真实的 portable / 安装包。强制开关：

```powershell
$env:CURSOR_BRIDGE_UNPIPE_STDIO='1'   # 强制启用
$env:CURSOR_BRIDGE_UNPIPE_STDIO='0'   # 强制关闭（普通机器默认即可）
```

### 4.2 zip 是怎么来的

`scripts/make-zip.mjs` 用 Node 自带 `zlib` 直接写 ZIP（CRC32 + deflate，无第三方依赖、不派生子进程），
所以「禁止管道子进程」的会话也能生成：

```powershell
npm run package:dir    # 先产出 dist\win-unpacked\
npm run package:zip    # 打 dist\CursorBridge-<version>-win-x64.zip
```

解压验证（会得到 2069 个文件、439 MB）：

```powershell
Expand-Archive -Path dist\CursorBridge-0.1.0-win-x64.zip -DestinationPath D:\tmp\cb -Force
node scripts\smoke-packaged.mjs "D:\tmp\cb\CursorBridge.exe"     # mock 模式 headless 自检
```

---

## 5. 本次构建的验证记录（T7，含 P0/P0-2 修复）

| 检查 | 命令 | 结果 |
|---|---|---|
| portable 真实产出 | `npm run package`（unpipe 自动启用） | exit 0，115,576,571 B，SHA256 `f6d6b64a…` |
| zip 真实产出 | `npm run package:zip` | exit 0，173,399,522 B，2059 条目，SHA256 `f988c43a…` |
| 安装包真实产出 | `npm run package:nsis` | exit 0，130,197,519 B，SHA256 `f0a6185f…` |
| app.asar 修正 | `@electron/asar listPackage` | 102,409 B / 28 项，含 `dist-renderer/{index.html,assets/*}`，`node_modules` 条目 **0**（K1） |
| 打包后 renderer 可解析 | `npm run smoke:packaged` | 17/17，`renderer entry readable via app.getAppPath — …\resources\app.asar\dist-renderer\index.html` |
| zip 解压后可启动 | `Expand-Archive` → `node scripts\smoke-packaged.mjs <解压目录>\CursorBridge.exe` | 17/17，exit 0，renderer 同样指向 `resources\app.asar\dist-renderer\index.html` |
| 默认端口固定 | 同一 smoke 的 baseUrl | `http://127.0.0.1:47821`（M3） |
| 启动面包屑 | `type %LOCALAPPDATA%\CursorBridge\boot.log` | `main-loaded` → `single-instance-lock-acquired` → `waiting-for-ready` → `app-ready` → `userdata-ready` |
| 开窗验证 | `npm run smoke:plain`（不加任何 Chromium 开关） | **需普通桌面会话且在工作区外运行**；沙箱/工作区内会以退出码 2 提示（见 §2.4） |

> 为什么 `smoke:packaged` 不能证明开窗：它跑的是 headless 自检（根本不创建窗口），而且为了在受限会话
> 里能启动还加了 `--single-process --no-sandbox`。真正的开窗证据必须来自 `smoke:plain` 或用户手动双击。

