# 雷柏鼠标 DeskBox 原生实时卡片 (Rapoo Mouse Widget)

适用于 **DeskBox**（支持 `.dbxwidget` 模板包的版本，1.6.3+）的雷柏鼠标原生桌面状态卡片。

> ### 📦 DeskBox 官方地址
> - **官方网站 / 下载**：https://deskbox.fun/
> - **GitHub 开源仓库**：https://github.com/Tianyu199509/DeskBox
> - **最新版本发布页**：https://github.com/Tianyu199509/DeskBox/releases

![卡片效果预览](preview/mouse_card.png)

## ✨ 功能特性

- **77 款雷柏鼠标自动识别**：自动识别型号、有线 / 2.4G 连接方式。
- **产品图直接调用雷柏官网 CDN**：图片地址为雷柏官方服务器（`https://hid.rapoo.cn/AHUB_WEB/dist/manifests/...`）上的官方产品图，**守护程序不再释放任何图片文件到本地**，不占本地空间、无缓存堆积、加载快且随官网同步更新。
- **实时关键状态**：电量百分比、充电状态（`⚡`）、DPI、回报率、当前配置名称；数值按大小自动变色。
- **原生精简卡片**：320 × 188 紧凑尺寸，点击卡片直接打开雷柏官方网页驱动 [RAPOO HUB](https://hub.rapoo.cn/)（可在卡片设置中修改）。
- **低耗后台运行**：监听接收器主动广播的状态帧（约 3 秒一帧），变化时才推送；官方桌面驱动 A_HUB 运行时自动让出 HID 状态通道。

## 📦 快速安装（两步搞定，无需安装 Python）

> ⚠️ **说明**：鼠标型号、电量、DPI 等实时数据需要读取鼠标硬件（HID），必须由后台守护程序推送，因此仍需同时运行 `rapoo-daemon.exe`；但**图片已经完全交给卡片直接从雷柏官网加载**，不再需要守护程序释放图片。

前往 [**Releases 最新版下载页**](https://github.com/jiohao-dev/deskbox-rapoo-mouse-widget/releases/latest)，下载这两个文件到同一文件夹：

1. `rapoo-daemon.exe` —— 数据守护程序（免安装 Python，约 7.4 MB）
2. `rapoo-mouse.dbxwidget` —— 卡片模板

**使用步骤：**
1. **双击运行 `rapoo-daemon.exe`**  
   - 程序在后台静默运行（没有弹窗、黑框或图标属正常现象，可在任务管理器看到 `rapoo-daemon.exe`）。
   - 若已在运行，重复双击会因为单实例保护自动退出，属于正常设计。
2. **双击 `rapoo-mouse.dbxwidget`**，在弹出的 DeskBox「格子工坊」窗口中点击顶部的 **【放到桌面】** 按钮。
   - 若弹出「允许外部工具更改桌面格子？」确认框，点击 **「允许」**。
3. 卡片添加后约 **10 秒内**自动显示你的鼠标型号、雷柏官网产品图、连接方式、电量、DPI、回报率和配置名称。

### 一键脚本安装（可选，自动配置开机自启）

下载本仓库源码 ZIP 解压后，在文件夹中运行 PowerShell：
```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```
或者在终端执行 `rapoo-daemon.exe --autostart` 为守护程序添加开机自启。

## ⚙️ 常见问题排查

| 现象 | 原因与解决方法 |
| :--- | :--- |
| 双击 `rapoo-daemon.exe` 没反应 | **它是后台无窗口程序**，双击后不会弹窗。看任务管理器是否有 `rapoo-daemon.exe` 进程即可。重复双击会触发防多开保护自动退出。 |
| 卡片显示「请先运行 rapoo-daemon.exe」 | 守护程序没运行。双击 `rapoo-daemon.exe` 后等 10 秒；或检查卡片「启用」开关是否打开。 |
| 图片区域空白或只有图标 | 请确认**联网正常**，能访问雷柏官网 CDN `https://hid.rapoo.cn`（例如浏览器能打开 `https://hub.rapoo.cn` 一般即可）。若网络受限，可把守护进程升级到最新版。 |
| DPI / 回报率 / 配置显示 `--` | 非 `VT_nrf54L` 协议的鼠标（如老款 VT9 Pro、部分 MT/SE 型号）固件不开放参数读取接口，卡片会显示真实型号、官网图与电量，DPI 等安全显示 `--`。 |
| 型号显示「雷柏鼠标 (0xXXXX)」 | 该 PID 尚未收录进型号库。欢迎在仓库 **Issues** 提供该 `0xXXXX` 编号和鼠标全名，方便补录。 |

## ⚙️ 卡片设置项

在卡片上右键 → **设置**：

| 设置项 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `官方驱动面板地址` (`officialDriverUrl`) | `https://hub.rapoo.cn/` | 点击卡片时打开的官方驱动面板地址。 |

## 🛠️ 开发者：从源码运行守护程序

```powershell
pip install hidapi psutil
python .\deskbox_daemon.py
```
产品图 URL 映射保存在 `backend/rapoo_models.json` 每个型号的 `imageUrl` 字段（来源为雷柏官方网页驱动清单）。

## 📄 许可

MIT License。产品型号名称与产品外观图版权归雷柏（RAPOO）所有，仅用于桌面状态展示。
