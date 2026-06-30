# 本地中间件启动脚本 (Windows, 不依赖 Docker)
# 用法: powershell -ExecutionPolicy Bypass -File scripts/start-middleware.ps1

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$RedisDir = Join-Path $ProjectRoot "tools\redis"
New-Item -ItemType Directory -Force -Path (Join-Path $RedisDir "data") | Out-Null

Write-Host "==> 启动 Redis 5 (端口 6380)..."
$redisProc = Get-CimInstance Win32_Process -Filter "Name='redis-server.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*redis-kb.conf*" }
if (-not $redisProc) {
    Start-Process -FilePath (Join-Path $RedisDir "redis-server.exe") `
        -ArgumentList (Join-Path $RedisDir "redis-kb.conf") `
        -WorkingDirectory $RedisDir -WindowStyle Hidden
    Start-Sleep -Seconds 2
}
& (Join-Path $RedisDir "redis-cli.exe") -p 6380 PING

Write-Host "==> 检查 PostgreSQL..."
$pg = Get-Service postgresql-kb -ErrorAction SilentlyContinue
if ($pg -and $pg.Status -ne "Running") {
    Start-Service postgresql-kb
}
$env:PGPASSWORD = "kb"
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U kb -h localhost -d kb -c "SELECT 1;" | Out-Null
Write-Host "PostgreSQL ok"

Write-Host "==> 启动 Qdrant..."
$qdrantDir = Join-Path $ProjectRoot "tools\qdrant"
$qdrantProc = Get-Process qdrant -ErrorAction SilentlyContinue
if (-not $qdrantProc) {
    Start-Process -FilePath (Join-Path $qdrantDir "qdrant.exe") -WorkingDirectory $qdrantDir -WindowStyle Hidden
    Start-Sleep -Seconds 3
}
Invoke-RestMethod -Uri "http://localhost:6333" -TimeoutSec 5 | Out-Null
Write-Host "Qdrant ok (http://localhost:6333)"

Write-Host ""
Write-Host "中间件已全部就绪:"
Write-Host "  PostgreSQL : localhost:5432  (用户 kb / 密码 kb / 库 kb)"
Write-Host "  Redis      : localhost:6380  (Redis 5, tools/redis)"
Write-Host "  Qdrant     : http://localhost:6333"
