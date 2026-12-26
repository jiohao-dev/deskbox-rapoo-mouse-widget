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

- **77 款雷柏鼠标自动识别**：基于官方网页驱动设备清单整理（含双 PID 有线/2.4G 接收器映射），切换设备或连接方式自动识别型号并切换对应产品图。
- **关键状态一目了然**：
  - 连接方式图标 + 徽标（`无线 2.4G` / `USB 有线`）
  - 实时电量百分比与电池图标（充电时琥珀色 + `⚡` 标识）
  - 底部三栏：DPI、回报率、配置名称；DPI 与回报率按数值大小自动分级变色
- **原生精简外观**：320 × 188 紧凑卡片，无冗余按钮和长进度条，融合 DeskBox Mica/Acrylic 质感。
- **点击直达官方驱动**：点击卡片横幅或产品图打开雷柏官方网页驱动 [RAPOO HUB](https://hub.rapoo.cn/)（可在卡片设置中修改目标地址）。
- **纯本地图片、零外网依赖**：所有 77 张产品图随仓库分发，由守护进程自动同步到卡片目录，不依赖任何图床或 CDN。
- **低耗事件驱动刷新**：
  - 优先监听 2.4G 接收器主动广播的 `report 7` 状态帧（约 3 秒一帧），仅在数值变化时推送，无需任何窗口运行。
  - 检测到雷柏官方桌面驱动 A_HUB 运行时自动让出 HID 状态通道，切换为低频 EEPROM 读取，避免互相抢占。
  - 独立后台守护进程 + 开机自启。

## 📦 快速安装

### 方式一：一键脚本（推荐）

1. 安装并运行过 [DeskBox](https://deskbox.fun/)（[GitHub 下载页](https://github.com/Tianyu199509/DeskBox/releases)，建议 1.6.3 及以上版本）。
2. 安装 [Python 3.10+](https://www.python.org/downloads/)（安装时勾选 **Add python.exe to PATH**）。
3. 下载本仓库 ZIP 并解压（或 `git clone`），右键 `install.ps1` → **使用 PowerShell 运行**（若提示执行策略限制，以管理员身份打开 PowerShell 执行 `powershell -ExecutionPolicy Bypass -File .\install.ps1`）。
4. 脚本会自动：
   - 安装 Python 依赖（`hidapi`、`psutil`）
   - 将守护进程与 77 张产品图部署到 `%LOCALAPPDATA%\PeripheralHub-RapooWidget\` 并设置开机自启
   - 立即启动守护进程（自动把产品图复制到已安装的卡片目录）
   - 用 DeskBox 打开模板包 `rapoo-mouse.dbxwidget`
5. 在 DeskBox 弹出的预览窗口中点击 **添加/安装** 把卡片放到桌面，守护进程会在 10 秒内自动识别并推送数据（也可重启守护进程或重新打开卡片立即同步图片）。

### 方式二：手动安装

1. 双击根目录的 **`rapoo-mouse.dbxwidget`**，在弹出的 DeskBox「格子工坊」中确认添加卡片。
2. 把 `images/` 里的所有 `.png` 文件复制到卡片组件目录：
   `%LOCALAPPDATA%\DeskBox\data\custom-widgets\<卡片实例ID>\`
3. 运行数据推送：
   ```powershell
   pip install hidapi psutil
   python .\deskbox_daemon.py
   ```

## ⚙️ 卡片设置项

在卡片上右键 → **设置**：

| 设置项 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `官方驱动面板地址` (`officialDriverUrl`) | `https://hub.rapoo.cn/` | 点击卡片时打开的地址。 |

## 🖱️ 支持型号与协议说明

- **型号库**：`backend/rapoo_models.json` 收录 77 款型号（VT1 / VT3 / VT7 / VT9 / VT10、V 系列、MT 系列等）的型号名、有线 PID、2.4G 接收器 PID 与产品图文件名。
- **新式协议（VT_nrf54L 系列，如 VT3 MAX V2）**：完整显示 **型号、产品图、连接方式、电量、充电状态、DPI、回报率、配置名称**。
- **旧式协议（Legacy，如部分老款 VT9 Pro，PID `0x185A` / `0x418A`）**：设备不开放 feature/EEPROM 配置通道，卡片显示 **型号、产品图、连接方式与广播电量**，DPI / 回报率 / 配置显示 `--`。
- 若你的雷柏鼠标未被识别（型号库缺失），欢迎提 Issue 并提供设备管理器中的 **VID/PID** 和产品全名。

## 🛠️ 仓库结构

```text
├── rapoo-mouse.dbxwidget     # DeskBox 模板包（manifest.json + logic.js）
├── install.ps1               # 一键安装依赖、部署守护进程、自启与导入模板
├── deskbox_daemon.py         # 雷柏鼠标实时数据后台推送守护进程（自动同步产品图到卡片目录）
├── backend/
│   ├── rapoo.py              # 雷柏 HID 协议实现（识别 / 电量 / EEPROM / 配置名）
│   └── rapoo_models.json     # 77 款雷柏鼠标 PID 映射与默认配色表
├── images/                   # 77 张鼠标产品图 PNG (RGBA)
├── widget/                   # 模板未压缩源码（manifest.json + logic.js）
└── preview/mouse_card.png    # 效果预览图
```

## 📄 许可

MIT License。产品型号名称与外观图版权归雷柏（RAPOO）所有，仅用于桌面卡片展示识别。
