# 雷柏鼠标 DeskBox 原生卡片 - 一键部署脚本 (v1.11.1)
# 无需 Python；由 DeskBox 原生定时轮询 rapoo-probe.exe --poll 实时读取鼠标数据并预取选项列表。
# 用法: powershell -ExecutionPolicy Bypass -File .\install.ps1

$ErrorActionPreference = "Stop"
$RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=== 雷柏鼠标 DeskBox 卡片 - 一键安装 (v1.11.1 首次引导+版本号+手动更新) ===" -ForegroundColor Cyan

$RunDir = Join-Path $env:LOCALAPPDATA "RapooDeskBoxWidget"
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
$ExeDst = Join-Path $RunDir "rapoo-probe.exe"
$PkgPath = Join-Path $RepoDir "rapoo-mouse.dbxwidget"

# 1. Deploy rapoo-probe.exe (copy local if present, otherwise download from Release)
Get-Process -Name "rapoo-daemon" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
if (Test-Path (Join-Path $RepoDir "rapoo-probe.exe")) {
    Write-Host "[1/3] 部署 rapoo-probe.exe 到 $RunDir ..." -ForegroundColor Yellow
    Copy-Item (Join-Path $RepoDir "rapoo-probe.exe") $ExeDst -Force
} else {
    Write-Host "[1/3] 下载 rapoo-probe.exe..." -ForegroundColor Yellow
    Invoke-WebRequest -Uri "https://github.com/jiohao-dev/deskbox-rapoo-mouse-widget/releases/latest/download/rapoo-probe.exe" -OutFile $ExeDst -UseBasicParsing
}

# 2. Ensure .dbxwidget exists locally
if (-not (Test-Path $PkgPath)) {
    Write-Host "[2/3] 下载 rapoo-mouse.dbxwidget..." -ForegroundColor Yellow
    Invoke-WebRequest -Uri "https://github.com/jiohao-dev/deskbox-rapoo-mouse-widget/releases/latest/download/rapoo-mouse.dbxwidget" -OutFile $PkgPath -UseBasicParsing
}

# 3. Open .dbxwidget in DeskBox
Write-Host "[3/3] 用 DeskBox 打开卡片模板..." -ForegroundColor Green
$dbxExe = @(
    "$env:ProgramFiles\DeskBox\DeskBox.exe",
    "${env:ProgramFiles(x86)}\DeskBox\DeskBox.exe",
    "$env:LOCALAPPDATA\Programs\DeskBox\DeskBox.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($dbxExe) { & $dbxExe $PkgPath } else { Start-Process $PkgPath }

Write-Host ""
Write-Host "完成！请在 DeskBox「格子工坊」窗口点击顶部的【放到桌面】按钮导入卡片。" -ForegroundColor Green
Write-Host "随后请在卡片右键 → 设置 中选择 $ExeDst ，并在 DeskBox 权限设置中允许一次「命令执行」。" -ForegroundColor Yellow
Write-Host "授权后卡片会自动定时刷新并预取选项列表，点击 DPI / 回报率 / 性能 / 方案磁贴即可秒开列表选择参数。" -ForegroundColor Yellow
