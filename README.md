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
- **实时关键状态**：电量百分比、充电状态（`⚡`）、DPI、回报率、当前配置名称；数值按大小自动变色。
- **点击磁贴弹出列表选择参数（无需打开驱动面板）**：
  - 点击 **DPI** 磁贴：弹出浮层列出当前配置下已启用的全部 DPI 档位，点击目标档位立即生效；
  - 点击 **回报率** 磁贴：弹出浮层选择 `125 / 250 / 500 / 1000 / 2000 / 4000 / 8000 Hz` 任意档位；
  - 点击 **配置名称** 磁贴：弹出浮层列出鼠标板载已有的全部配置（含中文名称），点击即切换；
  - 当前正在使用的项会自动高亮并标注「✓ 当前使用」，选择后浮层自动关闭并立即刷新卡片。
- **配置名称完整支持中文**：按雷柏官方驱动的 UTF-8 编码读取配置名称（兼容旧版 GBK），中文配置名不再乱码。
- **DeskBox 托管的常驻读取器**：由 DeskBox 通过 `command.run` 在后台常驻运行 `rapoo-probe.exe --watch`，实时监听接收器状态广播帧，切换参数 / DPI / 配置 / 电量变化会立即刷新卡片；**无需手动双击、无开机自启、无独立守护进程**，关闭卡片或 DeskBox 时自动结束。
- **原生精简卡片**：320 × 188 紧凑尺寸，文字与鼠标图整体居中，点击横幅或鼠标图直接打开雷柏官方网页驱动 [RAPOO HUB](https://hub.rapoo.cn/)（可在卡片设置中修改）。

## 📦 快速安装（无需安装 Python）

前往 [**Releases 最新版下载页**](https://github.com/jiohao-dev/deskbox-rapoo-mouse-widget/releases/latest)，下载这两个文件：

1. `rapoo-probe.exe` —— 状态读取与参数切换工具（约 7.5 MB，由 DeskBox 自动调用）
2. `rapoo-mouse.dbxwidget` —— 卡片模板

**使用步骤：**

1. **双击 `rapoo-mouse.dbxwidget`**，在弹出的 DeskBox「格子工坊」窗口中点击顶部的 **【放到桌面】** 按钮（弹出确认框时点「允许」）。
2. **在卡片设置里选择 `rapoo-probe.exe` 的路径**：在桌面卡片上右键 → **设置** → 找到「数据读取器 `rapoo-probe.exe` 路径」，选择你下载/放置的 `rapoo-probe.exe`。
3. **允许一次「命令执行」权限**：DeskBox 出于安全考虑，执行本地命令的卡片需要你手动授权一次。到 DeskBox 的权限设置中为「雷柏鼠标」卡片打开 **命令执行（Command Execution）** 开关。
4. 授权后卡片会立即显示数据，之后 DPI、电量、配置名等变化会自动实时刷新；点击底部 DPI / 回报率 / 配置磁贴即可直接修改鼠标。

> 💡 提示：`rapoo-probe.exe --watch` 由 DeskBox 启动和回收，**不要手动双击运行**；任务管理器里看到的 `rapoo-probe.exe` 是卡片正在使用的后台读取器，属于正常现象。卡片停用或 DeskBox 退出后它会自动结束。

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
| `数据读取器 rapoo-probe.exe 路径` (`probePath`) | 空 | 选择 `rapoo-probe.exe` 的位置；DeskBox 会用 `--watch` 参数在后台常驻运行它，并在点击磁贴时调用 `--options` 读取列表、点击选项时调用 `--set-dpi` / `--set-rate` / `--set-config` 写入参数。 |

## 🛠️ 开发者：从源码运行 / 打包

```powershell
pip install hidapi
python .\rapoo_probe.py                  # 单次读取，输出一行 JSON 后退出
python .\rapoo_probe.py --watch          # 后台常驻监听，数值变化/心跳时输出 JSON 行
python .\rapoo_probe.py --options        # 读取可选 DPI / 回报率 / 配置列表 JSON
python .\rapoo_probe.py --set-dpi 2      # 直接切换到指定 DPI 档位序号（0 起）
python .\rapoo_probe.py --set-rate 1     # 直接切换到指定回报率编码（8/4/2/1/132/130/129）
python .\rapoo_probe.py --set-config 0   # 直接切换到指定配置槽位（0~7）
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
