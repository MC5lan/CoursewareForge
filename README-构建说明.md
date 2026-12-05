# 课件离线放映包 · 构建说明

把 PowerPoint（.pptx）和希沃白板（.enbx）课件转成**单个离线 HTML** 的桌面软件。
面向教室场景：没装 Office、希沃一体机打不开别人的课件、要发给学生但不能装软件。

- 目标系统：**Windows 7 SP1 及以上**（32/64 位）
- 不做安装包：解压即用，双击 exe
- 无需 Python / Office / .NET 4 / VC++ 运行库

---

## 目录结构

```
├── src/CoursewareForge/
│   ├── MainForm.cs     主窗口（布局、拖放、列表、进度、批量）
│   ├── Theme.cs        界面主题（白底墨字、DPI 缩放、圆角与字体缓存）
│   ├── Controls.cs     自绘控件（胶囊按钮 / 分段控件 / 复选框 / 卡片列表 / 投放区）
│   ├── app.ico         程序图标（编译进 exe，同时供界面读取）
│   ├── Bundle.cs       单文件版的解压缓存策略
│   ├── Payload.cs      CFPK1 归档读写（单文件版与安装器共用）
│   ├── Splash.cs       首次解压的进度窗口
│   ├── Installer/       安装器（独立 exe，复用 Theme/Controls/Payload）
│   │   ├── InstallerForm.cs   安装界面
│   │   ├── Silent.cs          静默安装
│   │   ├── Uninstaller.cs     卸载程序
│   │   └── Shortcut.cs        .lnk 创建
│   ├── Engine.cs       转换引擎（调 Python 子进程，GUI/CLI 共用）
│   └── Cli.cs          命令行模式（批量、递归、脚本集成）
├── build/
│   ├── py38/           内置 Python 3.8.10 32 位（含依赖与 Win7 UCRT）
│   ├── engine/         转换引擎脚本与放映器资源
│   ├── icon/           图标多尺寸导出（app.ico 与各尺寸 png）
│   ├── wheels/         cp38-win32 离线 wheels
│   ├── kbcab/          KB2999226 解包后的 Win7 UCRT 组件
│   ├── py38win32.zip   Python 3.8.10 embeddable 原始包
│   └── sample.pptx     演示课件
├── tools/
│   ├── make_icon.py    生成图标（app.ico + 全尺寸 png + 预览图）
│   ├── make_single.py  生成单文件分发版（内嵌运行时）
│   ├── make_installer.py  生成安装器（本机 / U 盘可选）
│   ├── installer-readme.txt  随安装包附带的说明
│   ├── icon_check.py   把小尺寸图标并排放大，核对可读性
│   └── ui_preview.py   离屏渲染控件外观（开发期核对像素）
├── prepare_runtime.bat ① 准备运行时
├── build_app.bat       ② 编译并组装 dist/
├── dist/               文件夹版产物
├── dist-single/        单文件版产物
└── dist-installer/     安装器版产物（Setup.exe + 免安装版 + 安装说明）
```

## 界面

白底墨字，参考 macOS 的克制感：自绘的圆角卡片、胶囊按钮与分段控件，
不使用系统控件的灰边框。所有尺寸都经 `Theme.S()` 按当前 DPI 换算，
并关闭 WinForms 自带的字体自动缩放（它会把手算好的尺寸再缩一次）。

改了界面后重新编译即可，不需要重跑 `prepare_runtime.bat`：

```cmd
build_app.bat
dist\CoursewareForge.exe --ui-shot shot.png build\sample.pptx   :: 离屏截一张界面图核对
```

## 图标

`tools/make_icon.py` 生成：墨黑圆角底 + 白色课件页 + 琥珀折角 + 页面中央的播放三角。
16 / 24 / 32 / 48 / 64 / 128 / 256 全尺寸写入 `app.ico`，编译时用 `/win32icon` 塞进 exe，
运行期再从 exe 资源读回来做窗口图标，因此换图标只需重跑脚本并重新编译。

```cmd
build\py38\python.exe tools\make_icon.py build\icon
copy build\icon\app.ico src\CoursewareForge\app.ico
build_app.bat
```

## 构建

```cmd
prepare_runtime.bat     :: 解压 Python、装 wheels、铺 UCRT
build_app.bat           :: 编译 exe、组装 dist
dist\CoursewareForge.exe --check
```

`prepare_runtime.bat` 只在首次或改动依赖后需要跑。

## 三种交付形态

| 产物 | 路径 | 用途 |
|---|---|---|
| 文件夹版 | `dist\` | 开发调试、内网共享目录直接运行 |
| 单文件版 | `dist-single\CoursewareForge.exe` | 发一个 exe 就能用，首次启动自解压 |
| 安装器版 | `dist-installer\CoursewareForge-Setup.exe` | 给别人正式安装，可选本机 / U 盘 |

```cmd
build_app.bat                                          :: ① 文件夹版
build\py38\python.exe tools\make_single.py             :: ② 单文件版
build\py38\python.exe tools\make_installer.py          :: ③ 安装器（顺带出 ②）
```

## 安装器

`dist-installer\CoursewareForge-Setup.exe`（约 13.8 MB）是本仓库自己写的安装器，
不依赖 Inno Setup / NSIS（机器上也不一定有）。

两种安装目标：

- **安装到本机** —— 默认 `%LOCALAPPDATA%\Programs\CoursewareForge`。
  不写 Program Files、不请求管理员权限，教室机器没有管理员账号也能装。
- **安装到 U 盘** —— 选任意可写盘符，装成绿色版：程序与运行时都在 U 盘里，
  换机器插上就能用，不写注册表、不装服务。

安装位置可以完全自定义，只拒绝「磁盘根目录」和「Windows 目录」。
布局与主程序共用 `Theme.cs` / `Controls.cs`，所以观感与主程序一致。

源码在 `src/CoursewareForge/Installer/`：

```
InstallerForm.cs   安装界面（模式切换、路径选择、进度、快捷方式）
Silent.cs          静默安装 /S /D=... /PORTABLE /NODESKTOP
Uninstaller.cs     卸载程序（会把自己搬到临时目录再删原目录）
Shortcut.cs        创建 .lnk（WScript.Shell 晚期绑定，不带 COM 互操作 dll）
```

安装内容与单文件版是同一份归档：`Payload.cs` 负责解包，两边共用，
改归档格式只要动这一处。

静默安装 / 卸载：

```cmd
CoursewareForge-Setup.exe /S /D=D:\CoursewareForge
CoursewareForge-Setup.exe /S /PORTABLE /D=E:\CoursewareForge
Uninstall.exe /S "D:\CoursewareForge"
```

## 单文件分发版

`dist-single\CoursewareForge.exe` 是自包含的单个 exe，可直接发给别人：

```cmd
build\py38\python.exe tools\make_single.py
```

它把 `dist\` 里的 `runtime\` 与 `engine\` 压成自定义归档（CFPK1 + gzip，约 13.7 MB）
作为清单资源嵌进 exe。首次运行时解压到 `%LOCALAPPDATA%\CoursewareForge\rt-<指纹>`，
之后直接复用。指纹 = 归档长度 + exe 修改时间，换 exe 就换目录并清掉旧缓存。

为什么不用 zip：.NET 3.5 没有 `ZipArchive`（4.5 才加），而 Win7 只保证 3.5.1。
`GZipStream` 从 2.0 就有，所以归档格式是自己定义的，生成端是
`tools/make_single.py`，读取端是 `src/CoursewareForge/Bundle.cs`，两边格式必须同步改。

分发只需一个文件；若对方机器装不了额外运行库也不受影响（Python 已在 exe 内）。

## 验收

```cmd
dist\CoursewareForge.exe --check           :: 运行时完整性
dist\CoursewareForge.exe -i demo.pptx      :: 单文件转换
dist\CoursewareForge.exe -i 目录 -r        :: 批量递归
```

退出码：`0` 全部成功 / `1` 有文件失败 / `2` 参数或输入有误 / `3` 运行时缺失

## Win7 兼容的三个关键决定

1. **外壳用 .NET 3.5**，不是 4.0。Win7 自带 .NET 3.5.1，4.0 需要用户另装。
   代价是只能用 C# 3 语法，`Path.Combine` 不能传 3 个以上参数。

2. **Python 用 3.8.10 32 位**。3.9+ 不支持 Win7。32 位在任何 Win7 上都能跑。

3. **UCRT 用 KB2999226 里的 Win7 版本做 app-local 部署**。
   Python 3.8 依赖 UCRT，Win7 SP1 默认没有。
   - 正确来源：`Windows6.1-KB2999226-x86.msu` 解包后的 `ucrtbase.dll` 和
     `api-ms-win-*-win7_*` 组件（6.1.7601 版本）
   - **错误来源**：`C:\Windows\SysWOW64\` 或 `downlevel\` 下的同名文件。
     那是 Win10/11 的版本，依赖 Win8+ 的 api-set，Win7 上加载失败。
   - 那些 `api-ms-win-crt-*.dll` 的 PE 子系统版本标着 10.0，看似不兼容，
     但 Windows 加载器只对 **EXE** 校验子系统版本，DLL 不校验，所以可以正常加载。

   若目标机仍缺 UCRT，程序启动时 `ProbeRuntime()` 会明确提示装 KB2999226。

## 设计取舍

- **引擎不重写**。转换逻辑沿用成熟的 pptx/enbx → IR → HTML 脚本，
  C# 只负责调进程、传参数、读退出码、翻译错误。
- **错误信息面向老师**，不是开发者。Python 堆栈翻译成
  「这个文件不是有效的课件，可能已损坏」这类句子，原始信息仍附在末尾。
- **输出 HTML 默认放在源文件旁边**，同名 `.html`，符合「拖进来就出结果」的直觉。
