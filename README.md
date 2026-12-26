# 雷柏鼠标 DeskBox 原生实时卡片 (Rapoo Mouse Widget)

适用于 [DeskBox](https://deskbox.fun/)（支持 `.dbxwidget` 模板包的版本，1.6.3+）的雷柏鼠标原生桌面状态卡片。

![卡片效果预览](preview/mouse_card.png)

## ✨ 功能特性

- **77 款雷柏鼠标自动识别**：基于官方网页驱动设备清单整理（含双 PID 有线/2.4G 接收器映射），插拔或切换接收器自动识别型号与对应产品图。
- **关键状态一目了然**：
  - 连接方式图标 + 徽标（`无线 2.4G` / `USB 有线`）
  - 实时电量百分比与电池图标（充电时琥珀色 + `⚡` 标识）
  - 底部三栏：DPI、回报率、配置名称；DPI 与回报率按数值大小自动分级变色
- **原生精简外观**：320 × 188 紧凑卡片，无冗余按钮和长进度条，融合 DeskBox Mica/Acrylic 质感。
- **点击直达官方驱动**：点击卡片横幅或图片打开雷柏官方网页驱动 [RAPOO HUB](https://hub.rapoo.cn/)（可在卡片设置中修改目标地址或本地驱动路径）。
- **低耗事件驱动刷新**：
  - 优先监听 2.4G 接收器主动广播的 `report 7` 状态帧（约 3 秒一帧），仅在数值变化时推送，零窗口依赖。
  - 检测到雷柏官方桌面驱动 A_HUB 运行时自动让出 HID 状态通道，切换为低频 EEPROM 读取，避免互相抢通道。
  - 独立后台守护进程 + 开机自启，无需保持主控软件打开。

## 📦 快速安装

### 方式一：一键脚本（推荐）

1. 安装并运行过 [DeskBox](https://deskbox.fun/)（建议 1.6.3 及以上版本）。
2. 安装 [Python 3.10+](https://www.python.org/downloads/)（安装时勾选 **Add python.exe to PATH**）。
3. 下载本仓库 ZIP 并解压（或 `git clone`），右键 `install.ps1` → **使用 PowerShell 运行**（若提示执行策略限制，以管理员身份打开 PowerShell 执行 `powershell -ExecutionPolicy Bypass -File .\install.ps1`）。
4. 脚本会自动：
   - 安装 Python 依赖（`hidapi`、`psutil`）
   - 将守护进程部署到 `%LOCALAPPDATA%\PeripheralHub-RapooWidget\` 并设置开机自启
   - 立即启动守护进程并用 DeskBox 打开模板包 `rapoo-mouse.dbxwidget`
5. 在 DeskBox 打开的预览窗口中点击 **添加/安装** 即可把卡片放到桌面。

### 方式二：手动安装

1. 双击根目录的 **`rapoo-mouse.dbxwidget`**，在弹出的 DeskBox「格子工坊」中确认添加。
2. 运行数据推送（二选一）：
   - **临时测试**：在 PowerShell 中执行一次（将 `<WIDGET_ID>` 替换为卡片实例 ID，或让守护进程自动查找）：
     ```powershell
     pip install hidapi psutil
     python .\deskbox_daemon.py
     ```
   - **长期后台运行**：将整个 `deskbox_daemon.py` 和 `backend/` 文件夹放在同一目录下运行 `pythonw.exe deskbox_daemon.py`（可参考 `install.ps1` 创建开机自启快捷方式）。

## ⚙️ 卡片设置项

在卡片上右键 → **设置**（或在 DeskBox 设置 → 功能格子 → 自定义格子中编辑）：

| 设置项 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `官方驱动面板地址` (`officialDriverUrl`) | `https://hub.rapoo.cn/` | 点击卡片时打开的地址。若本地装有雷柏桌面驱动，也可填入本地 `.exe` / `.lnk` 路径或换成其他 URL（如本地快捷方式请在卡片设置里按提示授权打开本地路径）。 |
| `产品图资源前缀` (`imageBaseUrl`) | `https://raw.githubusercontent.com/zjh20031027/deskbox-rapoo-mouse-widget/main/images/` | 产品图来源目录 URL（末尾需带 `/`）。卡片会将 `imageBaseUrl + m_img`（如 `vt3_max_v2.png`）拼接为图片地址。 |

> **完全离线使用产品图**：克隆本仓库后，`images/` 目录下有全部 77 张 PNG。将 `imageBaseUrl` 改为该目录的本地绝对路径并加 `/`，例如 `D:/Widgets/rapoo/images/`（部分 DeskBox 版本对相对文件名会直接读取组件目录，也可把对应 PNG 复制进组件目录并将前缀留空）。

## 🖱️ 支持型号与协议说明

- **型号库**：`backend/rapoo_models.json` 收录 77 款型号（VT1 / VT3 / VT7 / VT9 / VT10、V 系列、MT 系列等）的型号名、有线 PID、2.4G 接收器 PID 与产品图文件名。
- **新式协议（VT_nrf54L 系列，如 VT3 MAX V2）**：完整显示 **型号、产品图、连接方式、电量、充电状态、DPI、回报率、配置名称**。
- **旧式协议（Legacy，如部分老款 VT9 Pro，PID `0x185A` / `0x418A`）**：设备不开放 feature/EEPROM 配置通道，卡片显示 **型号、产品图、连接方式与广播电量**，DPI / 回报率 / 配置显示 `--`。
- 若你的雷柏鼠标未被识别（型号库缺失），欢迎提 Issue 并提供设备管理器中的 **VID/PID** 和产品全名。

## 🛠️ 仓库结构

```text
├── rapoo-mouse.dbxwidget     # DeskBox 模板包（manifest.json + logic.js）
├── install.ps1               # 一键安装依赖、部署守护进程、自启与导入模板
├── deskbox_daemon.py         # 雷柏鼠标实时数据后台推送守护进程
├── backend/
│   ├── rapoo.py              # 雷柏 HID 协议实现（识别 / 电量 / EEPROM / 配置名）
│   └── rapoo_models.json     # 77 款雷柏鼠标 PID 映射与默认配色表
├── images/                   # 77 张鼠标产品图 PNG
├── widget/                   # 模板未压缩源码（manifest.json + logic.js）
└── preview/mouse_card.png    # 效果预览图
```

## 📄 许可

MIT License。产品型号名称与外观图版权归雷柏（RAPOO）所有，仅用于桌面卡片展示识别。
