# 码工箱

仿 [sojson.com](https://www.sojson.com/) 的本地开发工具箱：JSON 格式化、编码加密、代码美化、时间戳、正则、二维码等。数据只在本机处理。

## 网页开发

```bash
npm install
npm run dev
```

浏览器打开 `http://127.0.0.1:5177`。

## 打包成 exe

需要本机已安装 Python 3 和 Node.js。

双击根目录 `build.bat` / `打包.bat`（或 `scripts\build.bat`），或在项目根目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

完成后生成：

`dist\DevToolbox.exe`

双击即可打开桌面窗口。已有实例在运行时，再次打开会提示，不会重复启动。
