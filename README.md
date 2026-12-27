# 雷柏鼠标 DeskBox 原生实时卡片 (Rapoo Mouse Widget)

适用于 **DeskBox**（支持 `.dbxwidget` 模板包的版本，1.6.3+）的雷柏鼠标原生桌面状态卡片。

> ### 📦 DeskBox 官方地址
> - **官方网站 / 下载**：https://deskbox.fun/
> - **GitHub 开源仓库**：https://github.com/Tianyu199509/DeskBox
> - **最新版本发布页**：https://github.com/Tianyu199509/DeskBox/releases

![卡片效果预览](preview/mouse_card.png)

## ✨ 功能特性

- **77 款雷柏鼠标自动识别**：自动识别型号、有线 / 2.4G 连接方式。
- **产品图直接调用雷柏官网 CDN**：图片地址为雷柏官方服务器（`https://hid.rapoo.cn/AHUB_WEB/dist/manifests/...`）上的官方产品图，不占用本地空间、加载快且随官网同步更新。
- **实时关键状态**：电量百分比、充电状态（`⚡`）、DPI、回报率、性能模式、当前配置名称；数值按大小自动变色。
- **一键切换性能模式（图标 + 短文字）**：底部「性能」磁贴显示当前性能模式，点击弹出列表即可切换：
  - `🚀狂暴` — 狂暴竞技模式（≥20K 引擎速率，极致性能）
  - `⚡竞技` — 竞技超核模式（≥13K FPS 引擎扫描，全速竞技）
  - `🔥超核` — 超核模式（超核电竞，微秒响应）
  - `🎮火力` — 火力模式（High Performance，电竞游戏）
  - `⚖️均衡` — 均衡模式（Low Power，均衡省电）
  - `🍃节能` — 办公节能模式（Office，最低功耗长效续航）
  - 遵循雷柏官方规则：性能模式按配置和回报率独立保存，不同回报率允许的模式范围不同（如 8000Hz 仅支持超核及以上，125/250Hz 仅支持均衡/节能），列表会自动高亮可用项并标注限制原因。
- **点击磁贴弹出列表选择参数（秒开 + 即时反馈）**：
  - 选项列表由后台轮询提前预读并缓存在卡片中，点击 **DPI** / **回报率** / **配置名称** 磁贴时**零等待立即弹出**，不再现场读取鼠标寄存器；
  - DPI 列表只显示当前配置已启用的档位；回报率支持 `125 / 250 / 500 / 1000 / 2000 / 4000 / 8000 Hz`；配置列表完整显示中文名称（如「游戏」）；
  - 当前项自动高亮「✓ 当前使用」；点选后**立即关闭浮层、立即更新界面数值**，后台在约 1 秒内完成硬件写入并自动校准为鼠标真实状态。
- **配置名称完整支持中文**：按雷柏官方驱动的 UTF-8 编码读取配置名称（兼容旧版 GBK），中文配置名不再乱码。
- **DeskBox 原生轮询自动刷新**：由 DeskBox 原生 `command` 数据源每隔几秒调用一次轻量 `rapoo-probe.exe --poll`（优先读取状态广播帧），自动把型号、电量、DPI、回报率、配置名及选项列表同步到卡片；无需后台常驻守护进程，关闭卡片或 DeskBox 后无任何残留进程。
- **原生精简卡片**：320 × 188 紧凑尺寸，文字与鼠标图整体居中，点击横幅或鼠标图直接打开雷柏官方网页驱动 [RAPOO HUB](https://hub.rapoo.cn/)（可在卡片设置中修改）。

## 📦 快速安装（无需安装 Python）

前往 [**Releases 最新版下载页**](https://github.com/jiohao-dev/deskbox-rapoo-mouse-widget/releases/latest)，下载这两个文件：

1. `rapoo-probe.exe` —— 状态读取与参数切换工具（约 7.5 MB，由 DeskBox 自动调用）
2. `rapoo-mouse.dbxwidget` —— 卡片模板

**使用步骤：**

1. **双击 `rapoo-mouse.dbxwidget`**，在弹出的 DeskBox「格子工坊」窗口中点击顶部的 **【放到桌面】** 按钮（弹出确认框时点「允许」）。
2. **在卡片设置里选择 `rapoo-probe.exe` 的路径**：在桌面卡片上右键 → **设置** → 找到「数据读取器 `rapoo-probe.exe` 路径」，选择你下载/放置的 `rapoo-probe.exe`。
3. **允许一次「命令执行」权限**：DeskBox 出于安全考虑，执行本地命令的卡片需要你手动授权一次。到 DeskBox 的权限设置中为「雷柏鼠标」卡片打开 **命令执行（Command Execution）** 开关。
4. 授权后卡片会立即显示数据，之后 DPI、电量、配置名等变化会自动刷新（首次会在几秒内自动预取好可选列表）；点击底部 DPI / 回报率 / 配置磁贴即可秒开列表选择参数。

### 一键脚本安装（可选）

下载本仓库源码 ZIP 解压后，在文件夹中运行 PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

脚本会把 `rapoo-probe.exe` 放到 `%LOCALAPPDATA%\RapooDeskBoxWidget\` 并打开卡片模板。导入后仍请按上面第 2、3 步在卡片设置里选择该路径并开启「命令执行」权限。

## ⚙️ 常见问题排查

| 现象 | 原因与解决方法 |
| :--- | :--- |
| 卡片一直显示「等待读取数据」/「首次需在权限中允许命令执行」 | ① 打开 DeskBox 权限设置，为「雷柏鼠标」卡片打开 **命令执行** 开关；② 在卡片右键 → 设置中确认 `rapoo-probe.exe` 路径已经选中。 |
| 点击磁贴后数值没变化 | 确认鼠标已唤醒（未休眠）、接收器连接正常；点击底部磁贴会弹出选择浮层，需在浮层中点选具体档位后才会写入。部分旧款/非 `VT_nrf54L` 协议鼠标不支持写入 DPI、回报率等参数。 |
| 卡片显示「未连接」或型号为「未检测到雷柏鼠标」 | 鼠标接收器未插好或鼠标处于休眠/关机。唤醒鼠标或重新插拔接收器后会自动恢复。 |
| 图片区域空白或只有图标 | 请确认**联网正常**，能访问雷柏官网 CDN `https://hid.rapoo.cn`（例如浏览器能打开 `https://hub.rapoo.cn` 一般即可）。 |
| DPI / 回报率 / 配置显示 `--` | 非 `VT_nrf54L` 协议的鼠标（如老款 VT9 Pro、部分 MT/SE 型号）固件不开放参数读取接口，卡片会显示真实型号、官网图与电量，DPI 等安全显示 `--`。 |
| 型号显示「雷柏鼠标 (0xXXXX)」 | 该 PID 尚未收录进型号库。欢迎在仓库 **Issues** 提供该 `0xXXXX` 编号和鼠标全名，方便补录。 |

## ⚙️ 卡片设置项

在卡片上右键 → **设置**：

| 设置项 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `官方驱动面板地址` (`officialDriverUrl`) | `https://hub.rapoo.cn/` | 点击卡片横幅/图片时打开的官方驱动面板地址。 |
| `数据读取器 rapoo-probe.exe 路径` (`probePath`) | 空 | 选择 `rapoo-probe.exe` 的位置；DeskBox 定期用 `--poll` 读取状态和预取列表，并在点选选项时调用 `--set-dpi` / `--set-rate` / `--set-config` 写入参数。 |

## 🛠️ 开发者：从源码运行 / 打包

```powershell
pip install hidapi
python .\rapoo_probe.py                  # 单次完整读取，输出一行 JSON 后退出
python .\rapoo_probe.py --poll           # 轻量快速读取（供卡片后台定时轮询，附带预取列表）
python .\rapoo_probe.py --watch          # 命令行常驻监听模式（供开发者调试）
python .\rapoo_probe.py --options        # 读取可选 DPI / 回报率 / 配置列表 JSON
python .\rapoo_probe.py --set-dpi 2      # 直接切换到指定 DPI 档位序号（0 起）
python .\rapoo_probe.py --set-rate 1     # 直接切换到指定回报率编码（8/4/2/1/132/130/129）
python .\rapoo_probe.py --set-config 0   # 直接切换到指定配置槽位（0~7）
python .\rapoo_probe.py --set-sensor-mode 5   # 切换性能模式：5狂暴 4竞技 3超核 2火力 1均衡 0节能
python .\rapoo_probe.py --cycle-dpi      # 兼容旧版：切换到下一个 DPI 档位
python .\rapoo_probe.py --cycle-rate     # 兼容旧版：切换到下一个回报率档位
python .\rapoo_probe.py --cycle-config   # 兼容旧版：切换到下一个配置
```

`--watch` 模式监听接收器 `report 7` 状态广播帧（DPI、回报率、配置槽位、电量、充电状态），
无广播帧时回退到 EEPROM 轮询；由 DeskBox 的 `logic.js` 接收 JSON 行并写入卡片状态。

打包成独立 exe：

```powershell
pip install pyinstaller
pyinstaller --onefile --name rapoo-probe --add-data "backend/rapoo_models.json;." --add-data "backend/rapoo.py;backend" --hidden-import hid --hidden-import rapoo .\rapoo_probe.py
```

产品图 URL 映射保存在 `backend/rapoo_models.json` 每个型号的 `imageUrl` 字段（来源为雷柏官方网页驱动清单）。

## 📄 许可

MIT License。产品型号名称与产品外观图版权归雷柏（RAPOO）所有，仅用于桌面状态展示。
