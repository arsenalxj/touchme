# TouchMe · Windows 版

基于 `.NET 8 (WPF + WebView2CompositionControl)` 的原生透明桌面看板娘，与 macOS 版共用 [stage.html](../desktop/Resources/stage.html) 渲染/物理核心与 54 张透明件素材。

## 功能对齐

- 无边框真透明置顶窗口（不进任务栏、不抢焦点、`PerMonitorV2` 高 DPI 适配）
- 30Hz 零权限全局鼠标视线跟随 + WebGL Alpha 像素级点击穿透
- 5 姿态切换（抱胸站姿 / 高管坐姿 / 紫裙靠沙发 / 紫裙跪地 / 紫裙坐地）与每 3 分钟自动轮换
- 小/中/大三档底部锚定缩放、左键拖拽记忆位置、右键与系统托盘完整菜单
- Windows 原生 WinRT 中文女声语音合成与逐词进度口型同步
- 开机自动启动（写入 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`）

## 运行要求

- Windows 10 (19041+) / Windows 11 64 位
- Microsoft Edge WebView2 Runtime（Windows 11 默认内置）
- 绿色版已自包含 `.NET 8` 运行时，解压后双击 `TouchMe.exe` 即可运行

## 构建方式

### 1. GitHub Actions 自动出包（推荐）

推送到 `main`（或手动在 GitHub Actions 页面运行 **Build Windows Portable**），在 Workflow Artifacts 中下载 `TouchMe-win-x64.zip` 解压即用。

### 2. Windows 本机一键打包

需要安装 [.NET 8 SDK](https://dotnet.microsoft.com/download/dotnet/8.0)：

```powershell
pwsh -File .\desktop-win\build_win.ps1
```

产物输出至 `desktop-win\dist\TouchMe-win-x64.zip`（以及未压缩目录 `desktop-win\dist\TouchMe\`）。

## 配置与日志位置

- 用户设置：`%APPDATA%\TouchMe\settings.json`
- WebView2 缓存：`%LOCALAPPDATA%\TouchMe\WebView2\`
- 运行日志：`%TEMP%\touchme_runtime.log`
