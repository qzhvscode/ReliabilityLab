<#
.SYNOPSIS
  一键启动 / 停止演示环境。
.DESCRIPTION
  检查环境与端口，迁移并导入数据，启动后端 (8000) 与前端 (5173)，预置演示实验并打开浏览器。
  默认使用独立的 SQLite 演示库 artifacts/demo.db，不影响 MySQL。
  加 -UseEnv 时使用 api/.env 中的数据库（例如 MySQL）。
  Windows 保留默认端口时可指定 -ApiPort 18000 -WebPort 15173。
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\start-demo.ps1
  powershell -ExecutionPolicy Bypass -File scripts\start-demo.ps1 -Stop
#>
param(
    [switch]$Stop, [switch]$UseEnv, [switch]$NoBrowser, [switch]$NoSeed,
    [ValidateRange(1024,65535)][int]$ApiPort = 8000,
    [ValidateRange(1024,65535)][int]$WebPort = 5173
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$art = Join-Path $root 'artifacts'
$pidFile = Join-Path $art 'demo.pids'
$api = "http://127.0.0.1:$ApiPort"
$web = "http://localhost:$WebPort"

function Fail($message) { Write-Host "[失败] $message" -ForegroundColor Red; exit 1 }
function Stop-Demo {
    if (-not (Test-Path $pidFile)) { return }
    foreach ($line in Get-Content $pidFile) {
        $id, $started = $line -split ',', 2
        $p = Get-Process -Id $id -ErrorAction SilentlyContinue
        # 进程号可能已被系统复用，启动时刻一致才结束
        if ($p -and $p.StartTime.Ticks.ToString() -eq $started) { & taskkill /T /F /PID $id | Out-Null }
    }
    Remove-Item $pidFile
}
if ($Stop) { Stop-Demo; Write-Host '演示环境已停止。'; exit 0 }

$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Fail '没有找到 .venv，请先按 README 创建虚拟环境并安装依赖。' }
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { Fail '没有找到 npm，请先安装 Node.js 22。' }
if ($ApiPort -eq $WebPort) { Fail '后端和前端端口必须不同。' }
foreach ($port in $ApiPort, $WebPort) {
    $busy = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($busy) { Fail "端口 $port 已被进程 $($busy.OwningProcess) 占用。若是上次的演示，请先加 -Stop 运行。" }
    & $py -c "import socket; s=socket.socket(); s.bind(('127.0.0.1', $port)); s.close()" 2>$null
    if ($LASTEXITCODE -ne 0) { Fail "端口 $port 无法绑定（可能属于 Windows 保留端口）。请使用 -ApiPort 或 -WebPort 指定空闲端口。" }
}
New-Item -ItemType Directory -Force $art | Out-Null

# 明确指定源码位置：虚拟环境里的可编辑安装可能指向别的工作区
$env:PYTHONPATH = (Join-Path $root 'core\src') + ';' + (Join-Path $root 'api')
$env:PYTHONUTF8 = '1'
if ($UseEnv) {
    if (-not (Test-Path (Join-Path $root 'api\.env'))) { Fail '没有找到 api/.env。' }
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    $svc = Get-Service -Name 'MySQL*' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($svc -and $svc.Status -ne 'Running') { Fail "MySQL 服务 $($svc.Name) 没有运行，请先启动它。" }
} else {
    $env:DATABASE_URL = 'sqlite:///' + ((Join-Path $art 'demo.db') -replace '\\', '/')
}

if (-not (Test-Path (Join-Path $root 'web\node_modules'))) {
    Write-Host '安装前端依赖……'
    Push-Location (Join-Path $root 'web'); & npm.cmd ci --no-audit --no-fund; $code = $LASTEXITCODE; Pop-Location
    if ($code -ne 0) { Fail '前端依赖安装失败。' }
}
Write-Host '迁移数据库并导入数据集……'
Push-Location (Join-Path $root 'api')
$ErrorActionPreference = 'Continue'
& $py -m alembic upgrade head 2>&1 | Out-File (Join-Path $art 'demo-migrate.log'); $code = $LASTEXITCODE
if ($code -eq 0) { & $py -m reliabilitylab_api.import_data 2>&1 | Out-File (Join-Path $art 'demo-migrate.log') -Append; $code = $LASTEXITCODE }
$ErrorActionPreference = 'Stop'
Pop-Location
if ($code -ne 0) { Fail '数据库迁移或导入失败，详见 artifacts/demo-migrate.log。' }

$b = Start-Process $py -ArgumentList '-m', 'uvicorn', 'reliabilitylab_api.main:app', '--host', '127.0.0.1', '--port', $ApiPort -WorkingDirectory (Join-Path $root 'api') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $art 'demo-api.log') -RedirectStandardError (Join-Path $art 'demo-api.err.log')
Remove-Item Env:VITE_MOCK, Env:VITE_API_BASE -ErrorAction SilentlyContinue
$env:RLAB_DEMO_API_PORT = $ApiPort.ToString()
$env:RLAB_DEMO_WEB_PORT = $WebPort.ToString()
$f = Start-Process 'npm.cmd' -ArgumentList 'run', 'dev' -WorkingDirectory (Join-Path $root 'web') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $art 'demo-web.log') -RedirectStandardError (Join-Path $art 'demo-web.err.log')
"$($b.Id),$($b.StartTime.Ticks)", "$($f.Id),$($f.StartTime.Ticks)" | Set-Content $pidFile

function Wait-Url($url, $name) {
    foreach ($i in 1..60) {
        try { Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 2 -Headers @{Accept = 'text/html' } | Out-Null; return } catch { Start-Sleep 1 }
    }
    Stop-Demo; Fail "$name 没有在 60 秒内就绪，详见 artifacts/demo-*.log。"
}
Wait-Url "$api/health" '后端'
Wait-Url $web '前端'
if (-not $NoSeed) {
    Write-Host '预置演示实验（首次约半分钟）……'
    & $py (Join-Path $PSScriptRoot 'seed_demo.py') $api
    if ($LASTEXITCODE -ne 0) { Write-Host '[提示] 预置实验没有全部完成，系统仍可使用。' -ForegroundColor Yellow }
}
Write-Host "已就绪：$web （后端 $api）。停止：scripts\start-demo.ps1 -Stop" -ForegroundColor Green
if (-not $NoBrowser) { Start-Process $web }
