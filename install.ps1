# 雷柏鼠标 DeskBox 卡片 - 一键安装脚本 (v1.4.0)
# 无需安装 Python！使用打包好的 rapoo-daemon.exe 运行数据推送。
# 在 PowerShell 中运行: powershell -ExecutionPolicy Bypass -File .\install.ps1

$ErrorActionPreference = "Stop"
$RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=== 雷柏鼠标 DeskBox 卡片 - 一键安装 (v1.4.0) ===" -ForegroundColor Cyan

# 1. 找到 rapoo-daemon.exe（优先使用 exe 而非 Python 脚本）
$RunDir = Join-Path $env:LOCALAPPDATA "RapooDeskBoxWidget"
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
$ExeSrc = Join-Path $RepoDir "rapoo-daemon.exe"
$ExeDst = Join-Path $RunDir "rapoo-daemon.exe"

if (-not (Test-Path $ExeSrc)) {
    # 若本地解压包未包含 exe，从 GitHub 最新 Release 下载
    Write-Host "[1/3] 本地未找到 rapoo-daemon.exe，正在从 GitHub 下载..." -ForegroundColor Yellow
    $ExeSrc = $ExeDst
    Invoke-WebRequest -Uri "https://github.com/jiohao-dev/deskbox-rapoo-mouse-widget/releases/latest/download/rapoo-daemon.exe" -OutFile $ExeDst -UseBasicParsing
}

Write-Host "[1/3] 部署守护程序到 $RunDir ..."
if ($ExeSrc -ne $ExeDst) {
    # Stop existing running daemon before overwrite
    Get-Process -Name "rapoo-daemon" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
    Copy-Item $ExeSrc $ExeDst -Force
}

# 2. 启动守护程序并设置开机自启
Write-Host "[2/3] 启动守护程序并配置开机自启..." -ForegroundColor Green
& $ExeDst --autostart
Start-Process -FilePath $ExeDst -WorkingDirectory $RunDir -WindowStyle Hidden
Start-Sleep -Seconds 3

# 3. 导入卡片模板
Write-Host "[3/3] 用 DeskBox 打开模板包..." -ForegroundColor Green
$dbxExe = @(
    "$env:ProgramFiles\DeskBox\DeskBox.exe",
    "${env:ProgramFiles(x86)}\DeskBox\DeskBox.exe",
    "$env:LOCALAPPDATA\Programs\DeskBox\DeskBox.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

$PkgPath = Join-Path $RepoDir "rapoo-mouse.dbxwidget"
if (-not (Test-Path $PkgPath)) {
    Write-Host "当前目录未找到 rapoo-mouse.dbxwidget，正在从 GitHub Release 下载..." -ForegroundColor Yellow
    try {
        Invoke-WebRequest -Uri "https://github.com/jiohao-dev/deskbox-rapoo-mouse-widget/releases/latest/download/rapoo-mouse.dbxwidget" -OutFile $PkgPath -UseBasicParsing
    } catch {
        Write-Warning "下载模板失败，请手动从 Release 下载 rapoo-mouse.dbxwidget"
    }
}
if (Test-Path $PkgPath) {
    if ($dbxExe) {
        & $dbxExe $PkgPath
    } else {
        Start-Process $PkgPath
    }
    Write-Host ""
    Write-Host "完成！请在 DeskBox「格子工坊」预览窗口点击【添加/安装】将卡片放到桌面。" -ForegroundColor Green
    Write-Host "守护程序会自动把 77 张产品图复制到卡片目录并推送你的鼠标型号、电量、DPI、回报率（约 10 秒内生效）。" -ForegroundColor Yellow
} else {
    Write-Warning "当前目录未找到 rapoo-mouse.dbxwidget，请手动下载后双击导入。"
}
