# 本地联调一键脚本：起静态服务 → adb reverse → 安装 → 启动
# 用法：右键“使用 PowerShell 运行”，或在终端执行 .\run-local.ps1
#      如 adb 不在 PATH：.\run-local.ps1 -Adb "D:\...\platform-tools\adb.exe"

param(
    [string]$Adb = "adb",
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"

$androidDir = $PSScriptRoot
$root = Split-Path -Parent $androidDir
$dataDir = Join-Path $root "data"
$apk = Join-Path $androidDir "app\build\outputs\apk\debug\app-debug.apk"

Write-Host "[1/4] 检查数据产物" -ForegroundColor Cyan
if (-not (Test-Path (Join-Path $dataDir "feed.json"))) {
    Write-Host "  缺少 data\feed.json，先在项目根目录跑：python -m crawler.build --force" -ForegroundColor Red
    exit 1
}

Write-Host "[2/4] 检查/启动本地静态服务 (127.0.0.1:$Port)" -ForegroundColor Cyan
$listening = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if (-not $listening) {
    $python = (Get-Command python).Source
    Start-Process -FilePath $python `
        -ArgumentList '-m', 'http.server', "$Port", '--bind', '127.0.0.1', '--directory', $dataDir `
        -WindowStyle Hidden | Out-Null
    Start-Sleep -Seconds 2
    Write-Host "  已启动" -ForegroundColor Green
} else {
    Write-Host "  端口已在监听，复用" -ForegroundColor Green
}

Write-Host "[3/4] 检查设备并建立端口反向映射" -ForegroundColor Cyan
$devices = & $Adb devices | Select-Object -Skip 1 | Where-Object { $_ -match "\sdevice$" }
if (-not $devices) {
    Write-Host "  没有识别到设备。按顺序排查：" -ForegroundColor Yellow
    Write-Host "   1) 解锁手机，换一根支持数据传输的线，直连主板 USB 口"
    Write-Host "   2) 下拉通知栏，USB 用途选「传输文件 / MTP」，不要「仅充电」"
    Write-Host "   3) 开发者选项里关掉再打开「USB 调试」，弹窗点「允许」"
    Write-Host "   4) 小米/HyperOS 额外打开「USB 安装」与「USB 调试（安全设置）」"
    exit 2
}
& $Adb reverse "tcp:$Port" "tcp:$Port" | Out-Null
Write-Host "  设备已连接，反向映射 tcp:$Port 已建立" -ForegroundColor Green

Write-Host "[4/4] 安装并启动" -ForegroundColor Cyan
if (-not (Test-Path $apk)) {
    Write-Host "  未找到 APK：$apk" -ForegroundColor Red
    Write-Host "  先在 android 目录构建：gradle :app:assembleDebug" -ForegroundColor Red
    exit 3
}
& $Adb install -r $apk
& $Adb shell am start -n "com.hotradar.app/.MainActivity" | Out-Null

Write-Host ""
Write-Host "完成。App 会从 http://127.0.0.1:$Port 读取 meta/feed。" -ForegroundColor Green
Write-Host "换成线上域名时，在 App 的「设置 → 数据源地址」里改即可。" -ForegroundColor Green