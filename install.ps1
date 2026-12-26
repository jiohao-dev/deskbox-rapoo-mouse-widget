# 雷柏鼠标 DeskBox 原生卡片 - 一键部署脚本 (v1.5.0)
# 无需 Python；产品图直接从雷柏官网 CDN 加载，守护程序不释放任何图片文件。
# 用法: powershell -ExecutionPolicy Bypass -File .\install.ps1

$ErrorActionPreference = "Stop"
$RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=== 雷柏鼠标 DeskBox 卡片 - 一键安装 (v1.5.0) ===" -ForegroundColor Cyan

$RunDir = Join-Path $env:LOCALAPPDATA "RapooDeskBoxWidget"
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
$ExeDst = Join-Path $RunDir "rapoo-daemon.exe"
$PkgPath = Join-Path $RepoDir "rapoo-mouse.dbxwidget"

# 1. Ensure exe & .dbxwidget exist locally (download from Release if missing)
if (-not (Test-Path (Join-Path $RepoDir "rapoo-daemon.exe"))) {
    Write-Host "[1/3] 下载 rapoo-daemon.exe (v1.5.0)..." -ForegroundColor Yellow
    Invoke-WebRequest -Uri "https://github.com/jiohao-dev/deskbox-rapoo-mouse-widget/releases/latest/download/rapoo-daemon.exe" -OutFile $ExeDst -UseBasicParsing
} else {
    Write-Host "[1/3] 部署 rapoo-daemon.exe 到 $RunDir ..."
    Get-Process -Name "rapoo-daemon" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
    Copy-Item (Join-Path $RepoDir "rapoo-daemon.exe") $ExeDst -Force
}

if (-not (Test-Path $PkgPath)) {
    Write-Host "下载 rapoo-mouse.dbxwidget..." -ForegroundColor Yellow
    Invoke-WebRequest -Uri "https://github.com/jiohao-dev/deskbox-rapoo-mouse-widget/releases/latest/download/rapoo-mouse.dbxwidget" -OutFile $PkgPath -UseBasicParsing
}

# 2. Start daemon & autostart
Write-Host "[2/3] 启动守护程序并配置开机自启..." -ForegroundColor Green
& $ExeDst --autostart
Start-Process -FilePath $ExeDst -WorkingDirectory $RunDir -WindowStyle Hidden
Start-Sleep -Seconds 3

# 3. Open .dbxwidget
Write-Host "[3/3] 用 DeskBox 打开卡片模板..." -ForegroundColor Green
$dbxExe = @(
    "$env:ProgramFiles\DeskBox\DeskBox.exe",
    "${env:ProgramFiles(x86)}\DeskBox\DeskBox.exe",
    "$env:LOCALAPPDATA\Programs\DeskBox\DeskBox.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($dbxExe) { & $dbxExe $PkgPath } else { Start-Process $PkgPath }

Write-Host ""
Write-Host "完成！请在 DeskBox「格子工坊」窗口点击顶部的【放到桌面】按钮导入卡片。" -ForegroundColor Green
Write-Host "产品图直接从雷柏官网加载，鼠标数据约 10 秒内自动显示。" -ForegroundColor Yellow
