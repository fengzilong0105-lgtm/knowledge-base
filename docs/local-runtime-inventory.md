# 本地环境安装位置与组件清单
# 记录日期: 2026-06-25（更新：WSL 修复、Docker 可用）

## WSL

| 项 | 内容 |
| --- | --- |
| 版本 | 2.7.8.0 |
| 内核 | 6.18.33.1-1 |
| 安装方式 | `winget install Microsoft.WSL` |
| 默认版本 | WSL 2 |
| 修复说明 | 旧版 inbox WSL 不支持 `wsl --version`，导致 Docker Desktop 报错 |

## Docker Desktop

| 项 | 内容 |
| --- | --- |
| 版本 | 4.78.0 (Engine 29.5.3) |
| 程序目录 | `C:\Program Files\Docker\Docker\` |
| 主程序 | `C:\Program Files\Docker\Docker\Docker Desktop.exe` |
| CLI | `C:\Program Files\Docker\Docker\resources\bin\docker.exe` |
| 用户数据 | `%LOCALAPPDATA%\Docker` |
| WSL 发行版 | `docker-desktop`, `docker-desktop-data`（由 Docker 自动创建） |
| 状态 | **已正常运行** |

### Docker 中间件容器

| 容器 | 镜像 | 宿主机端口 | 说明 |
| --- | --- | --- | --- |
| kb-postgres | postgres:16-alpine | **5433** → 5432 | 避开本机 PostgreSQL 17 |
| kb-redis | redis:7-alpine | **6380** → 6379 | 避开本机 Redis 3.0 |
| kb-qdrant | qdrant/qdrant:v1.12.5 | 6333 / 6334 | 向量库 |

启动命令：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-docker-middleware.ps1
```

> 本机还安装了 PostgreSQL 17（5432）和 Redis 3.0（6379）。如需让 Docker 使用标准端口，**以管理员身份**运行 `scripts/stop-native-middleware.ps1`。

## 本机原生安装（备用，可能与 Docker 端口冲突）

### PostgreSQL 17

| 项 | 内容 |
| --- | --- |
| 安装目录 | `C:\Program Files\PostgreSQL\17\` |
| 服务名 | `postgresql-kb` |
| 端口 | 5432 |
| 用户 | kb / kb，数据库 kb |

### Redis 3.0（勿用于本项目）

| 项 | 内容 |
| --- | --- |
| 安装目录 | `C:\Program Files\Redis\` |
| 端口 | 6379 |
| 说明 | 版本过旧，不兼容 RQ，已被 Docker Redis 7 替代 |

## 当前推荐连接配置（`.env`）

```
DATABASE_URL=postgresql+psycopg://kb:kb@localhost:5433/kb
REDIS_URL=redis://localhost:6380/0
QDRANT_URL=http://localhost:6333
```

## 应用服务启动（API / Worker / Web）

详见 [README — 日常启动](../README.md)（「4. 日常启动 — API 与 Worker」章节）。

```powershell
# API（终端 1）
cd e:\project\knowledge-base\apps\api
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Worker（终端 2，导入任务必须开）
cd e:\project\knowledge-base\apps\worker
.\.venv\Scripts\python.exe -m app.main

# Web（终端 3）
cd e:\project\knowledge-base\apps\web
npm run dev
```

| 服务 | 地址 | 虚拟环境 |
| --- | --- | --- |
| API | http://localhost:8000 | `apps/api/.venv` |
| Worker | 无 HTTP，连 Redis 队列 | `apps/worker/.venv` |
| Web | http://localhost:5173 | `apps/web/node_modules` |

## 可选工具（阶段 2 增强）

| 工具 | 用途 | 安装 |
| --- | --- | --- |
| ripgrep (`rg`) | 大仓库快速列文件，尊重 `.gitignore` | `winget install BurntSushi.ripgrep.MSVC` |

未安装时 `CODE_SCANNER` 自动回退为目录遍历（`walk`）。

## 快速验证

```powershell
docker compose ps
docker compose exec redis redis-cli PING
curl http://localhost:6333
curl http://localhost:8000/health
```
