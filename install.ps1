# 雷柏鼠标 DeskBox 原生卡片 - 一键部署脚本
# 右键 "使用 PowerShell 运行"（若提示执行策略限制，可在 PowerShell 中运行: powershell -ExecutionPolicy Bypass -File .\install.ps1）

$ErrorActionPreference = "Stop"
$RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=== 雷柏鼠标 DeskBox 卡片 - 一键部署 ===" -ForegroundColor Cyan

# 1. 检查 Python
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    $python = Get-Command py -ErrorAction SilentlyContinue
}
if (-not $python) {
    Write-Error "未找到 Python，请先安装 Python 3.10+ (https://www.python.org/downloads/) 并勾选 Add to PATH。"
    exit 1
}
$pyExe = $python.Source
$pyW = $pyExe -replace 'python\.exe$', 'pythonw.exe'
if (-not (Test-Path $pyW)) { $pyW = $pyExe }

Write-Host "[1/4] 安装 Python 依赖 (hidapi, psutil)..."
& $pyExe -m pip install --quiet hidapi psutil

# 2. 复制守护进程到本地运行目录
$RunDir = Join-Path $env:LOCALAPPDATA "PeripheralHub-RapooWidget"
Write-Host "[2/4] 部署守护进程到 $RunDir ..."
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $RunDir "backend") | Out-Null
Copy-Item (Join-Path $RepoDir "deskbox_daemon.py") $RunDir -Force
Copy-Item (Join-Path $RepoDir "backend\*.py") (Join-Path $RunDir "backend") -Force
Copy-Item (Join-Path $RepoDir "backend\rapoo_models.json") (Join-Path $RunDir "backend") -Force
Copy-Item (Join-Path $RepoDir "images") $RunDir -Recurse -Force

# 3. 创建开机自启快捷方式（无窗口运行）
Write-Host "[3/4] 配置开机自启..."
$StartupDir = [Environment]::GetFolderPath("Startup")
$LnkPath = Join-Path $StartupDir "RapooDeskBoxWidget.lnk"
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($LnkPath)
$Shortcut.TargetPath = $pyW
$Shortcut.Arguments = "`"$(Join-Path $RunDir 'deskbox_daemon.py')`""
$Shortcut.WorkingDirectory = $RunDir
$Shortcut.WindowStyle = 7
$Shortcut.Description = "雷柏鼠标 DeskBox 卡片后台推送守护进程"
$Shortcut.Save()

# 立即启动守护进程
Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*PeripheralHub-RapooWidget*deskbox_daemon.py*" -or $_.CommandLine -like "*RapooWidget*deskbox_daemon.py*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Process -FilePath $pyW -ArgumentList "`"$(Join-Path $RunDir 'deskbox_daemon.py')`"" -WorkingDirectory $RunDir -WindowStyle Hidden

# 4. 导入卡片包
Write-Host "[4/4] 正在用 DeskBox 打开模板包..."
$dbxExe = @(
    "$env:ProgramFiles\DeskBox\DeskBox.exe",
    "${env:ProgramFiles(x86)}\DeskBox\DeskBox.exe",
    "$env:LOCALAPPDATA\Programs\DeskBox\DeskBox.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

$PkgPath = Join-Path $RepoDir "rapoo-mouse.dbxwidget"
if ($dbxExe) {
    & $dbxExe $PkgPath
    Write-Host ""
    Write-Host "部署完成！请在弹出的 DeskBox「格子工坊」预览窗口中点击右下角【添加】/【安装】将卡片放到桌面。" -ForegroundColor Green
    Write-Host "产品图默认从 GitHub 加载。若想完全离线显示：右键卡片 -> 设置 -> 将「产品图资源前缀」改为：" -ForegroundColor Yellow
    Write-Host "    $((Join-Path $RunDir 'images').Replace('\','/'))/" -ForegroundColor Yellow
    Write-Host "官方驱动地址默认为 https://hub.rapoo.cn/ ，也可在卡片设置中改为本地官方驱动 .lnk 路径。" -ForegroundColor Yellow
} else {
    Write-Warning "未自动找到 DeskBox.exe。请手动双击 rapoo-mouse.dbxwidget 文件导入卡片。"
}
