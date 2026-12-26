# 雷柏鼠标 DeskBox 原生实时卡片 (Rapoo Mouse Widget)

适用于 **DeskBox**（支持 `.dbxwidget` 模板包的版本，1.6.3+）的雷柏鼠标原生桌面状态卡片。

> ### 📦 DeskBox 官方地址
> - **官方网站 / 下载**：https://deskbox.fun/
> - **GitHub 开源仓库**：https://github.com/Tianyu199509/DeskBox
> - **最新版本发布页**：https://github.com/Tianyu199509/DeskBox/releases
>
> 尚未安装 DeskBox 的朋友，先从上方官网或 GitHub Releases 下载安装 DeskBox 1.6.3 或更新版本，再导入本卡片。

![卡片效果预览](preview/mouse_card.png)

## ✨ 功能特性

- **77 款雷柏鼠标自动识别**：自动识别型号、有线 / 2.4G 连接方式并切换对应产品图。
- **实时关键状态**：电量百分比、充电状态（`⚡`）、DPI、回报率、当前配置名称；DPI 与回报率按数值自动变色。
- **原生精简卡片**：320 × 188 紧凑尺寸，点击卡片直接打开雷柏官方网页驱动 [RAPOO HUB](https://hub.rapoo.cn/)（可在卡片设置中修改）。
- **纯本地图片**：产品图由守护程序自动复制到卡片目录，不依赖任何外网图床。
- **低耗后台运行**：监听接收器主动广播的状态帧（约每 3 秒一帧），数据变化时才推送；检测到官方桌面驱动 A_HUB 运行时自动让出 HID 状态通道。

## 📦 快速安装（两步搞定，无需安装 Python）

> ⚠️ **重要说明**：DeskBox 的 `.dbxwidget` 模板包本身不包含图片和后台读取逻辑。卡片上的型号、图片、电量、DPI 数据**必须配合本仓库的守护程序 `rapoo-daemon.exe` 才能显示**。只导入模板而不运行守护程序，卡片会停留在「雷柏鼠标 / 等待守护程序」占位界面。

### 方法一：只下载 2 个文件（最简单，推荐）

前往 [**Releases 下载页**](https://github.com/jiohao-dev/deskbox-rapoo-mouse-widget/releases/latest)，下载这两个文件放到同一个文件夹里：

1. `rapoo-mouse.dbxwidget` —— 卡片模板包
2. `rapoo-daemon.exe` —— 数据守护程序（已内嵌全部 77 款型号表与产品图，**无需 Python**）

**使用步骤：**
1. **双击 `rapoo-daemon.exe`** 运行一次（没有任何弹窗属正常现象，它会在后台静默工作）。
2. **双击 `rapoo-mouse.dbxwidget`**，在弹出的 DeskBox「格子工坊」预览窗口中点击 **【添加】/【安装】**。
3. 等待约 **10 秒**：守护程序会自动把产品图复制进卡片目录并推送你的鼠标型号、电量、DPI、回报率和配置名称。
   - *如果卡片是在守护程序已运行时新添加的，最多等 10 秒即可自动同步图片。*

### 方法二：运行一键脚本（带开机自启）

1. 下载本仓库 ZIP 并解压（或 `git clone`）。
2. 在该文件夹内打开 PowerShell，运行：
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install.ps1
   ```
3. 脚本会自动部署 `rapoo-daemon.exe` 到 `%LOCALAPPDATA%\RapooDeskBoxWidget\`、添加开机自启、立即启动它并帮你打开模板包导入。

## ⚙️ 常见问题排查

| 现象 | 原因与解决方法 |
| :--- | :--- |
| 卡片显示「雷柏鼠标 / 等待同步 / 请先运行 rapoo-daemon.exe」 | 守护程序还没运行或没找到卡片。请双击运行 `rapoo-daemon.exe`，并确认模板是导入的**本仓库最新版 `rapoo-mouse.dbxwidget`**。 |
| 型号正确但 DPI/回报率/配置显示 `--` | 该鼠标属于非 `VT_nrf54L` 协议（如老款 `VT9 Pro`、部分 MT/SE 型号），设备固件不开放这套 EEPROM 参数通道，卡片会显示**真实型号、产品图、连接方式和广播电量**，参数栏安全显示 `--` 而不再显示错误的假数据。 |
| 型号显示「雷柏鼠标 (0xXXXX)」 | 你的鼠标未收录进 77 款型号库。请把这个 PID 编号（如 `0x185A`）发到仓库 **Issues**，我们会补充对应型号和产品图。 |
| 型号显示「未检测到雷柏鼠标」 | 检查鼠标 2.4G 接收器是否插好；如果正在使用有线模式，请确认插的是鼠标原配线材或已连接接收器。 |
| 怎么确认守护程序在运行？ | 打开任务管理器，查看是否有 `rapoo-daemon.exe` 进程；或查看 `%LOCALAPPDATA%\RapooDeskBoxWidget\daemon.log` 日志。 |
| 如何设置开机自动运行守护程序？ | 双击运行一次 `rapoo-daemon.exe --autostart`（或在 PowerShell 中执行 `.\rapoo-daemon.exe --autostart`），它会把自己复制到 `%LOCALAPPDATA%\RapooDeskBoxWidget\` 并写入开机启动项。 |

## ⚙️ 卡片设置项

在卡片上右键 → **设置**：

| 设置项 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `官方驱动面板地址` (`officialDriverUrl`) | `https://hub.rapoo.cn/` | 点击卡片横幅或产品图时打开的地址。 |

## 🖱️ 协议支持说明

- 型号库收录 77 款雷柏鼠标（VT0 / VT1 / VT2 / VT3 / VT7 / VT9、V 系列、MT 系列等）的双 PID（有线 + 2.4G 接收器）映射。
- **完整参数协议（`VT_nrf54L`，69 款）**：显示型号、产品图、连接方式、电量、充电状态、DPI、回报率、配置名称。
- **仅电量协议（Legacy / Telink / CH584 / LM20RT 等 8 款）**：显示真实型号、产品图、连接方式与广播电量；DPI / 回报率 / 配置显示 `--`。
- **未收录型号**：显示 `雷柏鼠标 (0xXXXX)` 占位与可读取的广播电量，方便反馈补录。

## 🛠️ 开发者：自行从源码运行

如果不想用打包好的 exe，也可以运行 Python 脚本（Python 3.10+）：

```powershell
pip install hidapi psutil
python .\deskbox_daemon.py
```

## 📄 许可

MIT License。产品型号名称与外观图版权归雷柏（RAPOO）所有，仅用于桌面卡片展示识别。
