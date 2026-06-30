# 以管理员身份运行此脚本，停止与 Docker 冲突的本机中间件服务
# 右键 PowerShell -> 以管理员身份运行:
#   powershell -ExecutionPolicy Bypass -File scripts\stop-native-middleware.ps1

$ErrorActionPreference = "Continue"

Write-Host "停止本机 PostgreSQL / Redis 服务（释放 5432、6379 端口）..."

foreach ($svc in @("Redis", "postgresql-kb")) {
    $s = Get-Service $svc -ErrorAction SilentlyContinue
    if ($s) {
        if ($s.Status -eq "Running") {
            Stop-Service $svc -Force
            Write-Host "  已停止: $svc"
        }
        Set-Service $svc -StartupType Manual
        Write-Host "  已设为手动启动: $svc"
    }
}

# 停止项目内手动启动的 Qdrant / Redis5 进程
Get-Process qdrant, redis-server -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -like "*knowledge-base*" } |
    ForEach-Object { Stop-Process -Id $_.Id -Force; Write-Host "  已结束进程: $($_.ProcessName)" }

Write-Host ""
Write-Host "完成后可将 docker-compose.yml 端口改回 5432/6379，并执行:"
Write-Host "  docker compose up -d postgres redis qdrant"
