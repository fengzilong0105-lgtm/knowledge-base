# 使用 Docker 启动中间件（推荐，需 Docker Desktop 已运行）
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$env:Path = "C:\Program Files\Docker\Docker\resources\bin;" + $env:Path

Set-Location $ProjectRoot

Write-Host "==> 检查 Docker..."
docker version | Out-Null

Write-Host "==> 启动 PostgreSQL / Redis / Qdrant 容器..."
docker compose up -d postgres redis qdrant

Write-Host "==> 等待健康检查..."
Start-Sleep -Seconds 8
docker compose ps

Write-Host ""
Write-Host "Docker 中间件已启动:"
Write-Host "  PostgreSQL : localhost:5433  (kb/kb, 库 kb)"
Write-Host "  Redis      : localhost:6380"
Write-Host "  Qdrant     : http://localhost:6333"
Write-Host ""
Write-Host "若需使用标准端口 5432/6379，请以管理员运行 scripts/stop-native-middleware.ps1 后修改 compose 端口映射。"
