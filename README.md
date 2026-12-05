# 课件离线放映包 · CoursewareForge

把 **PowerPoint（.pptx）** 和 **希沃白板（.enbx）** 课件，转成一个可双击打开、
完全离线、按键盘就能讲的 **单个 HTML** 文件。

> 一个 exe，拖进去，出来一个网页。不需要 Office、不需要联网、不需要装任何运行库。

---

## 为什么做这个

教室里常见的三个麻烦：

| 场景 | 结果 |
|---|---|
| 教室电脑没装 Office，打不开 PPT | 用这个转成 HTML，双击就放映 |
| 一体机上打不开别人给的 .enbx | 直接解析希沃文件，不依赖希沃软件 |
| 课件要发给学生，但不能让他们装软件 | 产出是单个 HTML，微信/U 盘/班班通都能放 |

---

## 特性

- **单文件产出** —— 图片、视频、字体全部 base64 内嵌，拷到哪都能放
- **翻页笔可用** —— ← → / 空格 / 回车 / PgUp / PgDn，F 全屏，B 黑屏
- **保留分步动画** —— 原课件的点击逐步显示，按顺序还原
- **素材放大** —— 点击图片可全屏查看细节
- **课件保真** —— 连线路由、箭头、圆角、字体回退链都按源文件还原
- **两种课件格式** —— .pptx 走 pixel 高保真，.enbx 走 structured 可编辑
- **三种交付形态** —— 文件夹版 / 单文件版 / 安装器版

---

## 快速开始

### 给使用者

从 [Releases](https://github.com/MC5lan/CoursewareForge/releases/latest) 下载：

| 文件 | 说明 |
|---|---|
| **CoursewareForge-Setup.exe** | 推荐。安装器，可选装到本机或 U 盘，位置可自定义 |
| CoursewareForge.exe | 免安装单文件版，首次启动自解压运行时 |
| INSTALL-README.txt | 使用者说明（安装、快捷键、卸载、常见问题） |

安装器提供两种目标：

- **安装到本机** —— 默认 `%LOCALAPPDATA%\Programs\CoursewareForge`，
  不需要管理员权限，教室机器没有管理员账号也能装
- **安装到 U 盘** —— 装成绿色版，程序与运行时都在 U 盘里，
  换台机器插上就能用，不写注册表、不装服务

然后把课件拖进窗口 → 点「开始转换」→ 源文件旁边生成同名 `.html`。

### 命令行

```cmd
CoursewareForge.exe -i 课件.pptx                  转换单个文件
CoursewareForge.exe -i 目录 -r                    递归转换整个目录
CoursewareForge.exe -i 课件.pptx -o D:\输出       指定输出目录
CoursewareForge.exe -i 课件.pptx --mode pixel     指定解析模式
CoursewareForge.exe -i 课件.pptx --compress       压缩视频与图片
CoursewareForge.exe --check                       检查运行时是否完整
```

退出码：`0` 全部成功 / `1` 有文件失败 / `2` 参数或输入有误 / `3` 运行时缺失

---

## 技术设计

核心链路只有一条：**源文件 → IR（结构化中间表示）→ 单文件 HTML**。

IR 让所有能力都变成字段级修改：调字号、换配色、批量替换图片，都不需要
重新生成整页，也不需要重新解析源文件。

```
┌──────────┐   ┌──────────┐   ┌───────────┐   ┌─────────┐
│ .pptx    │──▶│          │──▶│           │──▶│ 单个    │
│ .enbx    │   │   IR     │   │ build_html│   │ .html   │
└──────────┘   └──────────┘   └───────────┘   └─────────┘
     parse_pptx.py / parse_enbx.py     verify.py 自检
```

### 为什么 C# 外壳 + Python 引擎

- 外壳用 **.NET Framework 3.5**（Win7 自带），代价是只能用 C# 3 语法
- 引擎用 **Python 3.8.10 32 位**（3.9+ 不支持 Win7），32 位在任何 Win7 上都能跑
- UCRT 用 KB2999226 里的 Win7 版本做 **app-local 部署**，不要求用户装补丁

### 单文件版怎么塞进一个 exe

.NET 3.5 **没有** `ZipArchive`（4.5 才加），所以自定义了一个极简归档格式：

```
"CFPK1" | uint32 文件数 | uint64 解压总字节
重复 { uint16 名长 | uint64 数据长 | 文件名 | 数据 }
                  整体外层再用 gzip 压一层
```

首次运行时解压到 `%LOCALAPPDATA%\CoursewareForge\rt-<指纹>`，之后直接复用。
指纹 = 归档长度 + exe 修改时间，换 exe 就换目录并清掉旧缓存。

生成端 `tools/make_single.py`，读取端 `src/CoursewareForge/Payload.cs`，
**改格式必须两边同步**。

---

## 目录结构

```
├── src/CoursewareForge/
│   ├── MainForm.cs          主窗口（拖放、卡片列表、进度、批量）
│   ├── Theme.cs             界面主题（白底墨字、DPI 缩放、字体缓存）
│   ├── Controls.cs          自绘控件（胶囊按钮/分段控件/复选框/卡片列表/投放区）
│   ├── Bundle.cs            单文件版的解压缓存策略
│   ├── Payload.cs           CFPK1 归档读写（单文件版与安装器共用）
│   ├── Splash.cs            首次解压的进度窗口
│   ├── Engine.cs            转换引擎（调 Python 子进程）
│   ├── Cli.cs               命令行模式
│   ├── Installer/           安装器（独立 exe，复用 Theme/Controls/Payload）
│   │   ├── InstallerForm.cs     安装界面
│   │   ├── Silent.cs            静默安装
│   │   ├── Uninstaller.cs       卸载程序
│   │   └── Shortcut.cs          .lnk 创建
│   └── app.ico              程序图标
├── build/
│   ├── engine/              Python 转换引擎（scripts + assets）
│   ├── wheels/              离线 wheel 包（cp38-win32）
│   ├── kbcab/ kbext/        KB2999226 解包后的 Win7 UCRT 组件
│   ├── py38win32.zip        Python 3.8.10 embeddable 原始包
│   └── icon/                多尺寸图标
├── tools/
│   ├── make_icon.py         生成图标
│   ├── make_single.py       生成单文件分发版
│   ├── make_installer.py    生成安装器
│   └── ui_preview.py        离屏渲染控件外观（开发期核对像素）
├── prepare_runtime.bat      ① 准备运行时
├── build_app.bat            ② 编译并组装 dist/
├── dist/                    文件夹版产物
├── dist-single/             单文件版产物
└── dist-installer/          安装器版产物
```

---

## 从源码构建

需要 Windows + .NET Framework 3.5（Win7 自带；Win10/11 在「启用或关闭 Windows 功能」
里勾选）。

```cmd
prepare_runtime.bat                          :: 解压 Python、装 wheels、铺 UCRT
build_app.bat                                :: 编译 exe、组装 dist\
dist\CoursewareForge.exe --check             :: 自检

build\py38\python.exe tools\make_single.py   :: 单文件版
build\py38\python.exe tools\make_installer.py :: 安装器（顺带出单文件版）
```

`prepare_runtime.bat` 只在首次或改动依赖后需要跑。

---

## 相关文档

- [README-构建说明.md](README-构建说明.md) —— 构建细节、界面与图标的实现、Win7 兼容的三个关键决定
- [build/engine/scripts/](build/engine/scripts/) —— 转换引擎源码，每个脚本头部都有用法与设计取舍说明

---

## 已知限制

- **转换不可能无损**。字体度量、行距、aa 叠层透视在不同渲染器下必然有差异，
  引擎对常见问题（文本溢出、连线错位、叠层透明）做了针对性修正，但极端版式仍需目视检查
- **希沃在线资源无法离线** —— 云端题库、直播等会跳过；拖拽匹配、翻牌这类本地互动可以还原
- **Win7 需要 KB2999226** —— 正常情况已内置 UCRT 无需操作；若提示「内置运行时无法启动」，
  装该微软官方补丁即可

---

## 许可

转换引擎基于 AI 辅助开发的 PPT / 希沃转网页工具。
内置 Python 遵循 PSF 许可；Pillow、lxml、python-pptx 遵循各自开源许可。
