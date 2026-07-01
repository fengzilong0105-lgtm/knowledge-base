# 本地多模态知识库

独立的本地多模态知识库系统，支持文档、网页、代码、图片等知识源的导入、解析、向量检索与 AI 建议生成。提供 Web 管理端，支持 JWT 认证与 Workspace / Project 级 RBAC 数据隔离。

## 功能概览

| 能力 | 说明 |
| --- | --- |
| 多源导入 | 文件、网页 URL、本地代码目录、Git 仓库、图片（OCR + 视觉描述） |
| 文档解析 | Markdown / TXT / HTML / JSON / YAML / CSV；PDF / Office（Docling）；代码（Tree-sitter 按函数/类切片） |
| 向量检索 | BGE Embedding + Qdrant；混合检索（向量 + 关键词 RRF）；Rerank；去重聚合；元数据过滤 |
| 建议报告 | 检索证据 → LLM 流式生成 Markdown 建议（SSE）→ 结构化解析落库 → 导出；同步接口 `POST /advice` 仍可用 |
| 多模态 | 图片 OCR（Tesseract / PaddleOCR）与视觉描述（Ollama / OpenAI 多模态） |
| 权限管理 | JWT 登录；Workspace / Project RBAC；审计日志；开发模式可绕过鉴权 |
| 并行导入 | 多 Worker 并行消费；同源 Redis 锁防重复导入 |

---

## 系统架构

```text
┌─────────────┐     HTTP/JWT  ┌─────────────┐     SQL      ┌──────────────┐
│  Web 管理端  │ ────────────► │  FastAPI    │ ◄──────────► │ PostgreSQL   │
│ React/Vite  │               │  API :8000  │              │ 元数据/权限   │
└─────────────┘               └──────┬──────┘              └──────────────┘
                                     │
                    创建任务 / 检索   │ enqueue (RQ)
                                     ▼
                              ┌─────────────┐     向量读写    ┌──────────────┐
                              │   Worker    │ ◄────────────► │   Qdrant     │
                              │  解析/索引   │                │  向量检索库   │
                              └──────┬──────┘                └──────────────┘
                                     │
                                     ▼
                              ┌─────────────┐
                              │    Redis    │
                              │  RQ 队列/锁  │
                              └─────────────┘
```

### 数据流

**导入流程**

```text
用户上传 / 登记知识源
  → API 创建 source + ingestion_task，任务入队 Redis
  → Worker 拉取任务（源级锁防并发重复导入）
  → Parser 解析 → Chunker 切片 → Embedder 向量化
  → 写入 PostgreSQL（document / chunk）+ Qdrant（向量 + payload）
  → 任务状态更新为 completed / failed
```

**检索与建议流程**

```text
知识检索（/search）
  用户提问
    → API 问题向量化 → Qdrant 相似检索 + 关键词混合 → Rerank → 去重聚合
    → 返回相关片段列表（不调用 LLM）

建议报告（/reports，Web 默认走 POST /advice/stream）
  用户提问
    → API 检索并重排证据（SSE event: evidence）
    → LLM 流式输出中文 Markdown 报告（SSE event: delta）
    → 解析结构化字段并保存（SSE event: done，含 report_id）
    → 报告详情页预览 / 导出 Markdown
```

### 服务职责

| 服务 | 技术 | 默认端口 | 职责 |
| --- | --- | --- | --- |
| **Web** | React + Vite + Ant Design | 5173 | 知识源、任务、检索、报告、登录、项目管理、系统设置 |
| **API** | FastAPI + Uvicorn | 8000 | REST API、JWT 鉴权、检索编排、建议生成、文件上传、任务入队 |
| **Worker** | Python + RQ | — | 异步解析、切片、向量化、写入 Qdrant |
| **PostgreSQL** | 16 | 5433（Docker）/ 5432（本机） | 用户、Workspace、Project、知识源、文档、任务、报告、审计 |
| **Redis** | 7 | 6380（Docker）/ 6379（本机） | RQ 任务队列 + 源级导入锁 |
| **Qdrant** | v1.12.5 | 6333 | 向量存储与相似检索 |

### 协作要点

| 场景 | 需要的服务 |
| --- | --- |
| 浏览 Dashboard、查健康状态 | 中间件 + API |
| 上传文件并完成索引 | 中间件 + API + **Worker** |
| 知识检索、生成建议报告 | 中间件 + API（不要求 Worker 同时运行） |
| 仅开 API、不开 Worker | 导入任务会一直处于 `pending`，向量库不会更新 |

---

## 项目结构

```text
knowledge-base/
  apps/
    api/              # FastAPI REST 服务（检索、建议、任务入队）
    worker/           # RQ 后台 Worker（解析、切片、向量化入库）
    web/              # React 管理端
  packages/
    shared/           # kb-shared 共享包（配置、Embedding、向量库、LLM 等）
  data/               # 本地文件存储
    uploads/          # 用户上传的原始文件
    parsed/           # 解析产物（如 git clone 目录）
    runtime-config.json  # Web 保存的 LLM / 视觉运行时配置
    eval/             # 检索评测用例
  docs/               # 项目文档
  scripts/            # 启动脚本、Worker 管理、回填工具
  docker-compose.yml
  .env.example
```

---

## 技术栈

### 后端

| 类别 | 技术 | 说明 |
| --- | --- | --- |
| Web 框架 | FastAPI ≥ 0.115 | REST API、OpenAPI `/docs` |
| ASGI 服务器 | Uvicorn ≥ 0.32 | 开发 `--reload`，生产直连 |
| ORM / 迁移 | SQLAlchemy 2.x + Alembic | PostgreSQL 元数据管理 |
| 任务队列 | Redis + RQ ≥ 2.0 | 异步导入任务调度 |
| 向量库 | qdrant-client ≥ 1.12 | 余弦相似度检索 |
| Embedding / Rerank | sentence-transformers | BGE 本地模型 |
| 文档解析 | Docling、trafilatura、Tree-sitter | PDF/Office、网页、代码 |
| LLM | Ollama / OpenAI | 建议报告生成 |
| OCR / 视觉 | Tesseract、PaddleOCR、Ollama Vision | 图片文字提取与描述 |
| 认证 | PyJWT + bcrypt | JWT 登录与密码哈希 |

### 前端

| 类别 | 技术 | 说明 |
| --- | --- | --- |
| UI 框架 | React 18 + TypeScript | 函数组件 + Hooks |
| 构建 | Vite 6 | 开发服务器、HMR |
| 组件库 | Ant Design 5 | Table、Form、Modal 等 |
| 路由 | react-router-dom 7 | SPA 路由 |
| Markdown | react-markdown | 建议报告预览 |

### AI 模型（默认配置）

| 用途 | 默认模型 | 配置项 |
| --- | --- | --- |
| Embedding | `BAAI/bge-small-zh-v1.5` | `EMBEDDING_MODEL` |
| Rerank | `BAAI/bge-reranker-v2-m3` | `RERANK_MODEL` |
| LLM | `qwen2.5`（Ollama） | `LLM_MODEL` |
| 视觉描述 | `llava`（Ollama） | `VISION_MODEL` |
| OCR | Tesseract `chi_sim+eng` | `OCR_LANG` |

> 完整技术栈清单与版本约束见 [docs/tech-stack.md](docs/tech-stack.md)。

---

## 环境要求

### 基础运行时

| 组件 | 版本 | 用途 |
| --- | --- | --- |
| Python | 3.11+（推荐 3.12） | API、Worker |
| Node.js | 20+ LTS | Web 开发与构建 |
| Docker Desktop | 4.x+（推荐） | PostgreSQL / Redis / Qdrant 容器 |
| Git | 最新稳定版 | Git 仓库类知识源 clone |

### 系统级可选依赖

| 工具 | 用途 | 是否必需 | Windows 安装 |
| --- | --- | --- | --- |
| **Ollama** | 本地 LLM + 视觉模型 | 使用本地模型时 | `winget install Ollama.Ollama` |
| **Tesseract** | 图片 OCR | OCR 默认引擎 | `winget install UB-Mannheim.TesseractOCR` |
| **ripgrep (`rg`)** | 大代码仓库快速扫描 | 可选（无则回退目录遍历） | `winget install BurntSushi.ripgrep.MSVC` |
| **PaddleOCR** | 中文 OCR 效果更好 | 可选 | `pip install paddleocr paddlepaddle` |
| **CUDA / GPU** | 加速 Embedding / 模型 | 可选（CPU 可运行） | — |

### 端口一览

| 服务 | Docker 宿主机端口 | 本机原生端口 |
| --- | --- | --- |
| PostgreSQL | **5433** | 5432 |
| Redis | **6380** | 6379 |
| Qdrant HTTP | 6333 | 6333 |
| API | 8000 | 8000 |
| Web | 5173 | 5173 |
| Ollama | — | 11434 |

> Docker 使用 5433/6380 以避开 Windows 本机可能已占用的 5432/6379。详见 [docs/local-runtime-inventory.md](docs/local-runtime-inventory.md)。

---

## 组件说明

### API（`apps/api`）

面向 Web 与外部调用的 REST API 服务。负责「快路径」：校验请求、读写数据库、在线检索与建议生成；**不执行**耗时的文档解析与批量向量化。

| 职责 | 说明 |
| --- | --- |
| 健康检查 | `/health` — 探测 Redis、Qdrant、LLM、Vision 等依赖 |
| 认证与权限 | `/auth/*`、Workspace / Project CRUD、RBAC 校验 |
| 知识源管理 | CRUD；文件 / 图片上传；登记 URL、Git 仓库、代码目录 |
| 导入任务 | 创建任务并入队 Redis；查询进度 |
| 知识检索 | `POST /search` — 向量检索、混合关键词、Rerank、去重聚合 |
| 建议报告 | `POST /advice/stream`（SSE，Web 默认）— 检索证据 → 流式 Markdown → 落库；`POST /advice` — 同步一次性返回 |
| 运行时配置 | LLM、OCR / 视觉模型配置（`data/runtime-config.json`） |
| 媒体预览 | `GET /media` — 返回已上传图片等资源 |
| 审计日志 | 关键操作记录与查询 |

**建议报告 SSE（`POST /advice/stream`）**

Web 管理端生成报告时默认使用该接口，响应类型为 `text/event-stream`：

| 事件 | 含义 |
| --- | --- |
| `status` | 阶段提示（`retrieving` / `generating`） |
| `evidence` | 检索到的证据列表（含 Rerank 标记） |
| `delta` | LLM 输出的 Markdown 片段（逐字推送） |
| `done` | 完整报告 JSON（含 `report_id`、结构化字段） |
| `error` | 错误信息 |

流式输出仅推送正文 `content`，会自动过滤推理模型的 thinking 字段，并从 `# 知识库建议报告` 起截断正文，避免英文思考过程出现在报告中。

**API 进程内懒加载的模型**：Embedding、Rerank，并通过 Ollama / OpenAI 调用 LLM。与 Worker 相互独立，各自占一份内存。

### Worker（`apps/worker`）

无 HTTP 端口的后台任务消费者，连接 Redis 监听 `default` 队列。负责「慢路径」：解析、切片并写入向量库。

| 解析器 | 支持的知识源 |
| --- | --- |
| 纯文本 | Markdown、TXT、HTML、JSON、YAML、CSV |
| Docling | PDF、Word、PPT、Excel |
| trafilatura | 网页 URL 正文抓取 |
| Tree-sitter + ripgrep | 本地代码目录、Git 仓库 |
| OCR + Vision | PNG / JPG / WebP / GIF / BMP / TIFF |

**Worker 进程内加载的模型**：Embedding；图片导入时还会用到 OCR / 视觉模型。

多 Worker 并行：通过 `--name` 或 `WORKER_NAME` 指定唯一名称；同源 Redis 锁 `kb:ingestion:source:{id}` 防止重复导入。

### Web（`apps/web`）

React 管理端，提供完整的知识库操作界面。

| 页面 | 路由 | 功能 |
| --- | --- | --- |
| 概览 | `/` | Dashboard、依赖状态 |
| 知识源 | `/sources` | 登记来源、文件/图片上传 |
| 任务 | `/tasks` | 导入任务列表与进度 |
| 检索 | `/search` | 知识检索、过滤、策略开关（仅返回片段，不生成报告） |
| 报告 | `/reports` | 建议报告流式生成（证据侧栏 + Markdown 预览）、历史列表 |
| 报告详情 | `/reports/:id` | 详情、证据侧栏、Markdown 预览、导出 |
| 项目成员 | `/projects/:id/members` | 成员增删 |
| 审计日志 | `/audit-logs` | 操作审计（Workspace admin） |
| 系统设置 | `/settings` | LLM、OCR/视觉配置 |
| 登录 | `/login` | 登录 / 注册（团队模式） |

### 共享包（`packages/shared`）

API 与 Worker 共同依赖的 `kb-shared` 包，包含配置、Embedding、Rerank、向量库、LLM、OCR/Vision、混合检索、去重、源级锁等核心逻辑。

---

## 认证模式

系统用 `.env` 中的 **`AUTH_ENABLED`** 在两种模式间切换。**改完须重启 API** 才生效。

| 场景 | 模式 | `.env` 关键项 | 启动后表现 |
| --- | --- | --- | --- |
| 本地单人开发 | **开发模式**（默认） | `AUTH_ENABLED=false` | 无需登录；顶栏显示 **开发模式** 标签 |
| 多人协作 / 数据隔离 | **团队模式** | `AUTH_ENABLED=true` + 强随机 `JWT_SECRET` | 跳转登录页；按 RBAC 隔离数据 |

### 开发模式

```env
AUTH_ENABLED=false
AUTH_DEFAULT_USER_ID=1
AUTH_DEFAULT_WORKSPACE_ID=1
```

- 无需注册/登录；每个 API 请求被当作 Workspace Owner + 所有 Project 的 Project Owner。
- `/auth/login`、`/auth/register` 返回 503（认证已禁用）。
- 顶栏可切换 Project、新建项目、管理成员；侧栏可见系统设置与审计日志。

### 团队模式

```env
AUTH_ENABLED=true
JWT_SECRET=请替换为至少32字符的随机字符串
AUTH_ALLOW_REGISTRATION=true
```

- 打开 Web 进入登录页；须注册/登录后使用。
- 首个注册用户成为 **Default** Workspace 的 `owner`；后续用户各自拥有独立 Workspace。
- 关闭公开注册：设 `AUTH_ALLOW_REGISTRATION=false`。

### 认证相关配置

| 配置项 | 默认值 | 作用 |
| --- | --- | --- |
| `AUTH_ENABLED` | `false` | 启用 JWT + RBAC |
| `AUTH_DEFAULT_USER_ID` | `1` | 开发模式优先使用的用户 ID |
| `AUTH_DEFAULT_WORKSPACE_ID` | `1` | 开发模式默认 Workspace |
| `AUTH_ALLOW_REGISTRATION` | `true` | 是否开放注册 |
| `JWT_SECRET` | `change-me-in-production` | Token 签名密钥（团队模式必须修改） |
| `JWT_ACCESS_EXPIRE_MINUTES` | `60` | Access Token 有效期 |
| `JWT_REFRESH_EXPIRE_DAYS` | `14` | Refresh Token 有效期 |

### 角色与权限

**Workspace 角色**（组织级）

| 角色 | 创建/删除 Project | 审计日志 | 系统设置 | 查看全部 Project |
| --- | --- | --- | --- | --- |
| `owner` | ✅ | ✅ | ✅ | ✅ |
| `admin` | ✅ | ✅ | ✅ | ✅ |
| `member` | ❌ | ❌ | ❌ | 仅被加入的 Project |
| `guest` | ❌ | ❌ | ❌ | 仅被邀请的 Project |

**Project 角色**（项目内数据访问）

| 角色 | 读 Source | 检索/建议 | 导入/上传 | 删 Source | 管理成员 |
| --- | --- | --- | --- | --- | --- |
| `project_owner` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `project_admin` | ✅ | ✅ | ✅ | ✅ | ❌ |
| `editor` | ✅ | ✅ | ✅ | ❌ | ❌ |
| `viewer` | ✅ | ✅ | ❌ | ❌ | ❌ |

> 详细设计见 [docs/phase-8-auth-design.md](docs/phase-8-auth-design.md)。

---

## 快速开始

### 1. 配置环境变量

```bash
cp .env.example .env
```

按需修改：

- **认证模式**：本地单人开发保持 `AUTH_ENABLED=false`；多人协作改为 `true` 并设置 `JWT_SECRET`。
- **中间件地址**：Docker 本地常用 `5433` / `6380`（见 `.env.example` 注释或 [local-runtime-inventory.md](docs/local-runtime-inventory.md)）。

### 2. 启动中间件

**方式 A：Docker Compose（推荐）**

```bash
docker compose up -d postgres redis qdrant
```

**方式 B：本机原生**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-middleware.ps1
```

### 3. 首次安装依赖

各服务只需执行一次：

```powershell
# API
cd apps/api
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pip.exe install -e ../../packages/shared

# Worker
cd ..\worker
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pip.exe install -e ../../packages/shared

# 数据库迁移（仅 API，首次或模型变更后）
cd ..\api
.\.venv\Scripts\python.exe -m alembic upgrade head

# Web
cd ..\web
npm install
```

Linux/macOS 将 `.\.venv\Scripts\pip.exe` 换成 `.venv/bin/pip`，`python.exe` 换成 `python3`。

### 4. 日常启动

本地开发需要 **3～4 个终端** 分别跑中间件、API、Worker、Web。

#### 终端 A：中间件（若已在跑可跳过）

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-docker-middleware.ps1
```

#### 终端 B：API

```powershell
cd apps/api
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

验证：

```powershell
Invoke-WebRequest http://localhost:8000/health -UseBasicParsing | Select-Object -ExpandProperty Content
```

| 地址 | 说明 |
| --- | --- |
| http://localhost:8000/health | 健康检查 |
| http://localhost:8000/docs | Swagger 文档 |

#### 终端 C：Worker

**单个 Worker：**

```powershell
cd apps/worker
.\.venv\Scripts\python.exe -m app.main
```

**多个 Worker（批量导入时推荐）：**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-workers.ps1 -Count 2
```

> 只开 API 不开 Worker，导入任务会一直停在 `pending`。

#### 终端 D：Web

```powershell
cd apps/web
npm run dev
```

打开 https://localhost:5173（开发环境默认启用 HTTPS 代理）。

- **开发模式**：直接进入 Dashboard。
- **团队模式**：跳转登录页，注册或登录后使用。

### 5. 一键 Docker 启动（全部服务）

```bash
docker compose up --build
```

| 服务 | 地址 |
| --- | --- |
| Web | https://localhost:5173 |
| API | http://localhost:8000 |
| API 健康检查 | http://localhost:8000/health |
| Qdrant Dashboard | http://localhost:6333/dashboard |
| PostgreSQL | localhost:5433 (kb/kb) |
| Redis | localhost:6380 |

### 6. 配置 LLM（建议报告）

**推荐在 Web 系统设置中配置**，保存后立即生效。

也可在 `.env` 中设置默认值：

```powershell
ollama pull qwen2.5
ollama serve
```

```env
LLM_PROVIDER=ollama
LLM_MODEL=qwen2.5
```

切换云模型：

```env
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=sk-...
```

### 7. 图片导入（可选）

1. 安装 Tesseract 并加入 PATH
2. 系统设置 → 配置 OCR 引擎与视觉模型
3. 知识源 → 上传图片 → 点击导入
4. Worker 执行 OCR + 视觉描述 → 写入向量库

---

## 配置参考

### 配置优先级

```text
Web 运行时配置 (data/runtime-config.json)
    ↓ 覆盖
.env 环境变量
    ↓ 覆盖
packages/shared/kb_shared/config.py 默认值
```

### 常用配置项

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://kb:kb@localhost:5432/kb` | PostgreSQL 连接 |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis 连接 |
| `QDRANT_URL` | `http://localhost:6333` | Qdrant 连接 |
| `QDRANT_COLLECTION` | `local_knowledge` | 向量 collection 名 |
| `EMBEDDING_MODEL` | `BAAI/bge-small-zh-v1.5` | Embedding 模型 |
| `RERANK_MODEL` | `BAAI/bge-reranker-v2-m3` | Rerank 模型 |
| `HYBRID_SEARCH_ENABLED` | `true` | 混合检索（向量 + 关键词） |
| `SEARCH_DEDUP_ENABLED` | `true` | 检索结果去重 |
| `CHUNK_SIZE` | `800` | 文本切片大小 |
| `CHUNK_OVERLAP` | `100` | 切片重叠 |
| `CODE_SCANNER` | `ripgrep` | 代码扫描方式（无 rg 时改为 `walk`） |
| `VITE_API_BASE_URL` | `/api` | Web 请求 API 地址（开发 HTTPS 代理） |
| `VITE_API_PROXY_TARGET` | `http://127.0.0.1:8000` | Vite 代理目标 |

> 完整配置项见 [.env.example](.env.example)。

---

## API 速查

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 健康检查（含队列 Worker 状态） |
| POST | `/auth/register` | 注册（团队模式） |
| POST | `/auth/login` | 登录 |
| GET | `/auth/me` | 当前用户与 Project 列表 |
| GET/POST | `/projects` | 项目列表 / 创建 |
| GET/POST/DELETE | `/projects/{id}/members` | 项目成员管理 |
| GET/POST/DELETE | `/sources` | 知识源 CRUD |
| POST | `/sources/upload` | 文件上传 |
| POST | `/sources/upload-image` | 图片上传 |
| GET/POST | `/tasks` | 导入任务查询 / 创建 |
| POST | `/search` | 知识检索（支持 filters、混合、去重、Rerank） |
| GET | `/search/options` | 检索过滤选项 |
| POST | `/search/eval` | 检索评测 |
| POST | `/advice/stream` | 流式生成建议报告（SSE：`status` → `evidence` → `delta` → `done`） |
| POST | `/advice` | 同步生成建议报告（一次性 JSON 响应） |
| GET | `/advice` | 历史报告列表 |
| GET | `/advice/{id}` | 报告详情 |
| GET | `/advice/{id}/export` | 导出 Markdown |
| GET/PUT | `/settings/llm` | LLM 配置 |
| GET/PUT | `/settings/vision` | OCR / 视觉配置 |
| GET | `/media` | 媒体文件预览 |
| GET | `/audit-logs` | 审计日志 |

完整 API 文档：http://localhost:8000/docs

---

## Windows 启动说明

**推荐直接用虚拟环境里的 Python**，无需 `activate`（避免 PowerShell 执行策略报错）：

```powershell
.\.venv\Scripts\python.exe -m uvicorn ...
.\.venv\Scripts\python.exe -m app.main
```

### 停止服务

| 服务 | 方式 |
| --- | --- |
| API / Worker | 对应终端 `Ctrl+C` |
| API（关不干净时） | `taskkill /F /T /PID <pid>`（必须带 `/T` 杀子进程） |
| 中间件 | `docker compose stop postgres redis qdrant` |

查占用 8000 端口的进程：

```powershell
netstat -ano | findstr "LISTENING" | findstr ":8000"
taskkill /F /T /PID <PID>
```

---

## 常见问题

**1. API 启动报 `[WinError 10013]`**

端口 8000 已被占用。先 `taskkill /F /T /PID <pid>`，或换端口 `--port 8001`（同时改 `VITE_API_PROXY_TARGET`）。

**2. `uvicorn --reload` 关不掉 / 端口仍被占**

Windows 下 reload 会起父子两个进程，停止时务必用 `taskkill /F /T /PID <父进程 PID>`。

**3. Worker 名称冲突**

Worker 名默认为 `kb-worker-<host>-<pid>`，可通过 `--name` 指定。清理残留注册：

```powershell
docker exec kb-redis redis-cli DEL rq:worker:kb-worker
docker exec kb-redis redis-cli SREM rq:workers kb-worker
```

**4. 检索返回 `{"detail":"Not Found"}`**

当前 8000 上跑的是旧版 API。重启 API 后用 `openapi.json` 确认存在 `/search` 路由。

**5. PDF/Office 导入慢**

依赖 Docling，首次安装与解析较慢，属正常现象。

**6. Git 仓库导入失败**

需要本机已安装 Git 并加入 PATH。

**7. 改了 `AUTH_ENABLED` 但 Web 行为没变**

须重启 API。团队模式切回开发模式后，建议刷新 Web 或清除浏览器 localStorage 中的 Token。

**8. 开发模式下注册/登录报 503**

正常 — `AUTH_ENABLED=false` 时认证接口已禁用。

---

## 文档

| 文档 | 说明 |
| --- | --- |
| [技术栈清单](docs/tech-stack.md) | 完整技术栈、版本约束与维护记录 |
| [架构概览](docs/architecture.md) | 服务组成与数据流 |
| [认证与权限设计](docs/phase-8-auth-design.md) | JWT / RBAC 详细设计 |
| [环境清单](docs/local-runtime-inventory.md) | 本机安装路径与端口 |
| [.env.example](.env.example) | 环境变量模板 |
