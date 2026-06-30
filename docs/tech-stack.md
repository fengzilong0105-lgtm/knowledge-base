# 本地多模态知识库 — 技术栈清单

> **文档用途**：记录本项目当前实际使用的技术、版本与职责边界。  
> **维护规则**：引入/升级/移除任何框架、中间件、模型或系统依赖时，**必须同步更新本文档**（含版本号、配置项、变更说明）。  
> **最后更新**：2026-06-29  
> **项目进度**：阶段 8 进行中（8.1–8.5 与 Web 项目管理 UI 已完成；**仅剩 8.6** 定时同步待做；阶段 5 视频解析暂不实施）

---

## 1. 总体架构

```text
┌─────────────┐     HTTP/JWT  ┌─────────────┐     SQL      ┌──────────────┐
│  Web 管理端  │ ────────────► │  FastAPI    │ ◄──────────► │ PostgreSQL   │
│ React/Vite  │               │  API        │              │ 元数据/权限   │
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

| 层级 | 组件 | 说明 |
| --- | --- | --- |
| 表现层 | Web（React） | 知识源、任务、检索、报告、登录、项目切换、**新建项目**、成员管理、审计、系统设置 |
| 接口层 | API（FastAPI） | REST API、JWT 鉴权、PolicyService 权限、文件上传、检索编排、建议生成 |
| 任务层 | Worker（RQ） | 异步导入：解析 → 切片 → Embedding → 写 Qdrant；支持多 Worker 并行 |
| 元数据 | PostgreSQL | 用户/Workspace/Project、source / document / chunk / task / report / audit_log |
| 向量 | Qdrant | embedding + payload（含 `project_id` 等可过滤 metadata） |
| 队列 | Redis | RQ 任务队列 + 源级导入锁（状态以 PostgreSQL 为准） |
| 文件 | 本地目录 `data/` | uploads / parsed / exports / runtime-config |

**认证模式**（`AUTH_ENABLED`）：

| 模式 | 配置 | 行为 |
| --- | --- | --- |
| 开发模式（默认） | `AUTH_ENABLED=false` | 无需登录；API 注入绕过用户，拥有 Workspace Owner 级权限 |
| 团队模式 | `AUTH_ENABLED=true` | JWT 登录；按 Workspace / Project RBAC 隔离数据 |

详见 [phase-8-auth-design.md](./phase-8-auth-design.md) 与 [README — 阶段 8](../README.md#阶段-8认证与权限)。

---

## 2. 运行环境与基础工具

### 2.1 语言与运行时

| 技术 | 版本要求 | 用途 | 备注 |
| --- | --- | --- | --- |
| **Python** | 3.11+（推荐 **3.12**） | API、Worker、共享包 | Docker 镜像 `python:3.12-slim` |
| **Node.js** | **20+**（LTS） | Web 开发与构建 | Docker 镜像 `node:20-alpine` |
| **Git** | 最新稳定版 | Git 仓库类知识源 clone | Worker 依赖系统 PATH 中的 `git` |

### 2.2 容器与编排

| 技术 | 版本 | 用途 |
| --- | --- | --- |
| **Docker Engine / Docker Desktop** | 4.x+ | 本地运行中间件与应用容器 |
| **Docker Compose** | v2 | `docker-compose.yml` 一键编排 |
| **WSL 2** | 2.x（Windows） | Docker Desktop 后端（推荐） |

### 2.3 操作系统支持

| 环境 | 支持情况 |
| --- | --- |
| Windows 10/11 | 主要开发与演示环境 |
| Linux | 目标部署环境（Compose 配置兼容） |
| macOS | 未专门验证，Compose 理论上可用 |

---

## 3. 中间件与基础设施

### 3.1 Docker Compose 服务

| 服务 | 镜像 | 容器名 | 默认端口（宿主机） | 数据卷 |
| --- | --- | --- | --- | --- |
| PostgreSQL | `postgres:16-alpine` | kb-postgres | **5433** → 5432 | `kb_postgres_data` |
| Redis | `redis:7-alpine` | kb-redis | **6380** → 6379 | `kb_redis_data` |
| Qdrant | `qdrant/qdrant:v1.12.5` | kb-qdrant | 6333（HTTP）、6334（gRPC） | `kb_qdrant_data` |
| API | 自建（`apps/api/Dockerfile`） | kb-api | 8000 | `./data` 挂载 |
| Worker | 自建（`apps/worker/Dockerfile`） | kb-worker | — | `./data` 挂载 |
| Web | 自建（`apps/web/Dockerfile`） | kb-web | 5173 | — |

> 端口 5433/6380 用于避开 Windows 本机可能已占用的 5432/6379。详见 [local-runtime-inventory.md](./local-runtime-inventory.md)。

### 3.2 中间件客户端库

| 中间件 | Python 客户端 | 版本约束 | 使用位置 |
| --- | --- | --- | --- |
| PostgreSQL | `psycopg[binary]` | ≥ 3.2 | API、Worker |
| PostgreSQL ORM | `SQLAlchemy` | ≥ 2.0 | API、Worker |
| 数据库迁移 | `Alembic` | ≥ 1.14 | API |
| Redis / 队列 | `redis` + `rq` | redis ≥ 5.0，rq ≥ 2.0 | API（入队）、Worker（消费、源级锁） |
| 向量库 | `qdrant-client` | ≥ 1.12.0 | API、Worker、shared |

### 3.3 尚未接入但已预留

| 技术 | 状态 | 说明 |
| --- | --- | --- |
| **MinIO** | 配置预留 | `.env` 有 `MINIO_*`，当前 `STORAGE_BACKEND=local` |
| **Playwright** | 未接入 | 网页抓取当前仅用 trafilatura（静态正文抽取） |
| **Whisper / ffmpeg** | 阶段 5 暂不实施 | `.env` 有 `WHISPER_MODEL`，无实现代码 |
| **Nginx** | 未配置 | 生产反代待阶段 7 |
| **定时同步（cron / scheduler）** | 阶段 8.6 待做 | URL / Git 自动 re-import 未实现 |

---

## 4. 应用服务技术栈

### 4.0 仓库目录结构

```text
knowledge-base/
  apps/
    api/              # FastAPI REST 服务
    worker/           # RQ 后台 Worker
    web/              # React 管理端
  packages/
    shared/           # kb-shared 共享包（配置、Embedding、向量库、LLM 等）
  data/               # 本地文件与运行时配置
  docs/               # 项目文档
  scripts/            # 启动、Worker、回填脚本
  docker-compose.yml
  .env.example
```

---

### 4.1 API 服务（`apps/api`）

| 类别 | 技术 | 版本约束 | 说明 |
| --- | --- | --- | --- |
| Web 框架 | **FastAPI** | ≥ 0.115.0 | REST API、OpenAPI `/docs` |
| ASGI 服务器 | **Uvicorn** | ≥ 0.32.0 | 开发 `--reload`，生产直连 |
| 数据校验 | **Pydantic v2** | ≥ 2.0 | Request/Response Schema |
| 配置 | **pydantic-settings** | ≥ 2.0 | 读取 `.env` |
| 文件上传 | **python-multipart** | ≥ 0.0.9 | multipart/form-data |
| HTTP 客户端 | **httpx** | ≥ 0.27.0 | LLM / Ollama / 视觉模型调用 |
| 云 LLM SDK | **openai** | ≥ 1.0 | OpenAI 及兼容 API |
| Embedding / Rerank | **sentence-transformers** | ≥ 3.0 | 本地 BGE 模型加载 |
| 图片处理 | **Pillow** | ≥ 10.0 | 媒体预览等 |
| JWT | **PyJWT** | ≥ 2.8.0 | Access / Refresh Token |
| 密码哈希 | **bcrypt** | ≥ 4.0.0 | 用户密码存储 |
| 邮箱校验 | **email-validator** | ≥ 2.0.0 | 注册邮箱格式 |

**主要 API 路由**（`apps/api/app/api/routes/`）：

| 前缀 | 模块 | 能力 |
| --- | --- | --- |
| `/health` | health | 服务与依赖健康检查（含队列 Worker 状态） |
| `/auth` | auth | 注册、登录、刷新、登出、`/auth/me` |
| `/workspaces` | workspaces | 当前 Workspace 信息 |
| `/projects` | projects | 项目 CRUD、成员管理 |
| `/audit-logs` | audit | 审计日志查询（Workspace admin） |
| `/sources` | sources | 知识源 CRUD、文件/图片上传（按 Project 权限） |
| `/tasks` | tasks | 导入任务创建与查询 |
| `/search` | search | 检索、过滤选项、评测 |
| `/advice` | advice | 建议报告生成、导出 |
| `/settings` | settings | LLM / 视觉 OCR 运行时配置 |
| `/media` | media | 图片等媒体文件预览（权限校验） |

**核心服务**（`apps/api/app/services/`）：

| 服务 | 职责 |
| --- | --- |
| `policy.py` | RBAC：`AccessContext`、Project 可读/可写校验、检索强制过滤 |
| `auth_service.py` | 注册、登录、Refresh Token 吊销 |
| `project_service.py` / `workspace_service.py` | 组织与项目 CRUD、成员管理 |
| `audit_service.py` | 审计日志写入与查询 |
| `search.py` / `retrieval.py` | 检索编排（向量 + 混合 + Rerank + 去重） |
| `keyword_search.py` | PostgreSQL 关键词检索、过滤选项聚合 |
| `advice.py` | 建议报告生成 |
| `knowledge.py` | 知识源与导入任务 CRUD |
| `storage.py` | 本地文件存储（上传路径、hash） |
| `runtime_settings.py` | LLM / Vision 运行时配置读写 |
| `queue.py` | Redis / RQ 队列入队 |
| `user_context.py` | 用户 Workspace 解析 |
| `org_bootstrap.py` | 默认 Workspace / Personal 项目种子数据 |

**数据库模型**（PostgreSQL，`apps/api/app/db/models/`）：

| 表 | 模型 | 说明 |
| --- | --- | --- |
| user | `User` | 用户账号 |
| refresh_token | `RefreshToken` | JWT Refresh Token 持久化 |
| workspace | `Workspace` | 工作空间（租户） |
| workspace_member | `WorkspaceMember` | Workspace 角色（owner/admin/member/guest） |
| project | `Project` | 项目空间 |
| project_member | `ProjectMember` | Project 角色（project_owner/admin/editor/viewer） |
| knowledge_source | `KnowledgeSource` | 知识源（含 `project_id`、`created_by_user_id`） |
| ingestion_task | `IngestionTask` | 导入任务状态 |
| document | `Document` | 解析后的文档 |
| chunk | `Chunk` | 文本切片 + Qdrant point 关联 |
| advice_report | `AdviceReport` | 建议报告（含 `project_id`） |
| audit_log | `AuditLog` | 操作审计 |

**Alembic 迁移**（`apps/api/alembic/versions/`）：

| 版本 | 文件 | 说明 |
| --- | --- | --- |
| 001 | `001_initial_schema.py` | 核心业务表 |
| 002 | `002_auth_core.py` | 用户、Workspace、Project、Refresh Token |
| 003 | `003_seed_default_org.py` | 默认组织种子数据 |
| 004 | `004_auth_resources.py` | 业务表 `project_id`、所有权字段 |
| 005 | `005_audit_log.py` | 审计日志表 |

当前 head：**005**。

---

### 4.2 Worker 服务（`apps/worker`）

| 类别 | 技术 | 版本约束 | 说明 |
| --- | --- | --- | --- |
| 任务队列 | **RQ (Redis Queue)** | ≥ 2.0 | 队列名 `default`，任务超时 7200s |
| 任务入口 | `app.tasks.ingestion.run_ingestion_task` | — | 调用 ingestion pipeline |
| 多 Worker | `--name` / `WORKER_NAME` | — | 唯一 Worker 名 `kb-worker-<host>-<pid>`，可并行消费 |
| 源级锁 | `kb_shared.source_lock` | — | Redis 锁 `kb:ingestion:source:{id}`，同源不重复导入 |

**解析器**（`apps/worker/app/ingestion/parsers/`）：

| 解析器 | 依赖库 | 支持的知识源 |
| --- | --- | --- |
| `text.py` | charset-normalizer, pyyaml, beautifulsoup4 | Markdown、TXT、HTML、JSON、YAML、CSV |
| `docling_parser.py` | **Docling** ≥ 2.0 | PDF、Word、PPT、Excel |
| `url.py` | **trafilatura** ≥ 2.0 | 网页 URL 正文抓取 |
| `code.py` | 内置 + tree-sitter | 本地代码目录 |
| `git.py` | 系统 `git` | 远程 Git 仓库 clone |
| `ripgrep_scan.py` | 系统 **ripgrep**（可选） | 大仓库快速列文件 |
| `tree_sitter_chunker.py` | **Tree-sitter** + 多语言 grammar | 按函数/类切片 |
| `image.py` | Pillow, pytesseract, shared OCR/Vision | PNG/JPG/WebP 等图片 |

**Tree-sitter 语言包**（Worker `requirements.txt`）：

- tree-sitter ≥ 0.22  
- tree-sitter-python / javascript / java / go / rust / cpp ≥ 0.23  

**编排流水线**（`pipeline.py`）：解析 → 切片 → 批量 Embedding → PostgreSQL + Qdrant upsert（payload 含 `project_id`）。

---

### 4.3 Web 管理端（`apps/web`）

| 类别 | 技术 | 版本（package.json） | 说明 |
| --- | --- | --- | --- |
| UI 框架 | **React** | ^18.3.1 | 函数组件 + Hooks |
| 语言 | **TypeScript** | ~5.7.3 | 严格类型检查 |
| 构建工具 | **Vite** | ^6.2.0 | 开发服务器、HMR、生产构建 |
| React 插件 | @vitejs/plugin-react | ^4.3.4 | JSX/TSX 支持 |
| 组件库 | **Ant Design (antd)** | ^5.24.2 | Table、Form、Modal 等 |
| 图标 | @ant-design/icons | ^5.6.1 | 导航与操作图标 |
| 路由 | **react-router-dom** | ^7.18.0 | SPA 路由 |
| Markdown 渲染 | **react-markdown** | ^10.1.0 | 建议报告预览 |

**认证模块**（`apps/web/src/auth/`）：

| 模块 | 职责 |
| --- | --- |
| `AuthContext.tsx` | 登录态、Project 切换、Token 刷新 |
| `RequireAuth.tsx` | 团队模式下未登录跳转 `/login` |
| `storage.ts` | localStorage 存 Token / 当前 Project |
| `roles.ts` | 前端角色标签与按钮可见性（服务端仍强制校验） |

**页面**（`apps/web/src/pages/`）：

| 路由 | 页面 | 功能 |
| --- | --- | --- |
| `/login` | LoginPage | 登录 / 注册（`AUTH_ENABLED=true` 时强制） |
| `/` | DashboardPage | 概览、依赖状态 |
| `/sources` | SourcesPage | 知识源登记、文件/图片上传（按当前 Project） |
| `/tasks` | TasksPage | 导入任务列表 |
| `/search` | SearchPage | 检索、过滤、混合检索策略 |
| `/reports` | ReportsPage | 建议报告生成与列表 |
| `/reports/:id` | ReportDetailPage | 报告详情、证据侧栏、Markdown 预览 |
| `/projects/:id/members` | ProjectMembersPage | 项目成员增删（project_owner / Workspace admin） |
| `/audit-logs` | AuditLogsPage | 审计日志（Workspace admin） |
| `/settings` | SettingsPage | LLM、OCR/视觉配置 |

**布局**（`apps/web/src/layouts/`）：

| 模块 | 职责 |
| --- | --- |
| `AppLayout.tsx` | 侧栏导航、顶栏项目切换、「新建项目」入口、成员跳转、用户菜单 |

**共享组件**（`apps/web/src/components/`）：

| 组件 | 职责 |
| --- | --- |
| `CreateProjectModal.tsx` | 新建项目弹窗（名称 / slug / 描述 → `POST /projects`） |
| `ImagePreview.tsx` | 检索与报告中的图片预览、`AuthenticatedMediaLink` |
| `VisionSettingsCard.tsx` | 系统设置中的 OCR / 视觉模型配置卡片 |

**Hooks / 工具**：

| 路径 | 职责 |
| --- | --- |
| `hooks/useAbortableTask.ts` | 可取消的异步任务（检索、报告生成等） |
| `utils/format.ts` | 日期、文件大小等展示格式化 |

**项目管理能力（顶栏）**：

| 功能 | 入口 | 权限 | 说明 |
| --- | --- | --- | --- |
| 切换当前项目 | 顶栏 `Select` | 已加入的 Project | 选择后各页按 `currentProjectId` 过滤 |
| 新建项目 | 顶栏「新建项目」按钮 | Workspace `owner` / `admin` | 打开 `CreateProjectModal`，提交后自动切换到新项目 |
| 成员管理 | 顶栏「成员」链接 | `project_owner` 或 Workspace admin | 跳转 `/projects/:id/members` |

创建项目表单字段与 API 对齐（`ProjectCreateRequest`）：

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `name` | 是 | 项目名称，最长 128 字符 |
| `slug` | 否 | URL 标识，最长 64 字符；留空则由后端按名称 slugify 并去重 |
| `description` | 否 | 项目描述 |

**前端 API 客户端**（`apps/web/src/api/client.ts`）主要函数：

| 领域 | 函数 | 对应后端 |
| --- | --- | --- |
| 认证 | `login` / `register` / `logout` / `fetchMe` | `/auth/*` |
| 项目 | `fetchProjects` / `createProject` / `fetchProject` | `/projects` |
| 成员 | `fetchProjectMembers` / `addProjectMember` / `removeProjectMember` | `/projects/{id}/members` |
| 知识源 | `fetchSources` / `createSource` / `uploadSource` / `uploadImageSource` | `/sources` |
| 任务 | `fetchTasks` / `createTask` | `/tasks` |
| 检索 | `searchKnowledge` / `fetchSearchOptions` / `runRetrievalEval` | `/search` |
| 报告 | `generateAdvice` / `fetchAdviceReports` / `fetchAdviceReport` / `exportAdviceReport` / `deleteAdviceReport` | `/advice` |
| 设置 | `fetchLlmSettings` / `updateLlmSettings` / `fetchVisionSettings` / `updateVisionSettings` 等 | `/settings` |
| 媒体 | `fetchMediaBlob` / `openAuthenticatedMedia` / `mediaApiPath` | `/media` |
| 健康 | `fetchHealth` | `/health` |
| 审计 | `fetchAuditLogs` | `/audit-logs` |

**前端 ↔ API**：`VITE_API_BASE_URL`（默认 `http://localhost:8000`）；`client.ts` 自动附加 `Authorization: Bearer`，401 时尝试 Refresh Token 后重试。

---

### 4.4 共享包（`packages/shared`，包名 `kb-shared`）

API 与 Worker 共同依赖，以 editable 方式安装（`pip install -e ../../packages/shared`）。

| 模块 | 职责 |
| --- | --- |
| `config.py` | 全局 Settings（`.env`，含 Auth / Worker 配置） |
| `enums.py` | SourceType、TaskStatus、WorkspaceRole、ProjectRole、AuditAction 等 |
| `types.py` | ParsedDocument、TextChunk 数据结构 |
| `chunking.py` | 文本/Markdown/代码切片 |
| `embedding.py` | BGE 本地 Embedding / OpenAI Embedding |
| `rerank.py` | CrossEncoder 重排序 |
| `vectorstore.py` | Qdrant collection、检索、payload 索引 |
| `llm.py` / `llm_config.py` | 建议生成 LLM（Ollama / OpenAI） |
| `vision.py` / `vision_config.py` | 图片视觉描述 |
| `ocr.py` | 图片 OCR（Tesseract / PaddleOCR） |
| `image_utils.py` | 图片格式、尺寸、Base64 |
| `search_filters.py` | Qdrant 检索过滤条件 |
| `search_payload.py` | 统一 Qdrant payload 构建（含 `project_id`） |
| `hybrid.py` | 关键词打分、RRF 融合 |
| `dedup.py` | 检索结果去重 |
| `runtime_config.py` | 读取 `data/runtime-config.json` |
| `source_lock.py` | Redis 源级导入锁 |
| `rq_status.py` | 队列 / Worker 状态查询辅助 |

**领域枚举**（`kb_shared/enums.py`，API / Web 共用语义）：

| 枚举 | 主要取值 | 用途 |
| --- | --- | --- |
| `SourceType` | file, url, code_dir, git_repo, image, video（预留） | 知识源类型 |
| `TaskStatus` | pending, running, completed, failed, cancelled | 导入任务状态 |
| `ChunkModality` | text, code, ocr, image_desc, transcript（预留） | 切片模态 |
| `WorkspaceRole` | owner, admin, member, guest | 组织级角色 |
| `ProjectRole` | project_owner, project_admin, editor, viewer | 项目内角色 |
| `AuditAction` | auth.login, project.create, source.create, … | 审计动作 |

## 5. AI / 模型技术栈

### 5.1 Embedding（向量化）

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `EMBEDDING_PROVIDER` | `local_bge` | 可选 `openai` |
| `EMBEDDING_MODEL` | `BAAI/bge-small-zh-v1.5` | 中文检索友好 |
| 实现库 | sentence-transformers | 本地 CPU/GPU 推理 |
| 向量库 | Qdrant | 余弦相似度，collection 名 `local_knowledge` |
| 查询前缀 | BGE 中文检索模板 | 自动加「为这个句子生成表示…」 |

### 5.2 Rerank（重排序）

| 配置项 | 默认值 |
| --- | --- |
| `RERANK_ENABLED` | `true` |
| `RERANK_MODEL` | `BAAI/bge-reranker-v2-m3` |
| 实现 | sentence-transformers `CrossEncoder` |

### 5.3 混合检索与去重（阶段 6）

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `HYBRID_SEARCH_ENABLED` | `true` | 向量 + 关键词 RRF |
| `HYBRID_KEYWORD_LIMIT` | `40` | 关键词候选数 |
| `SEARCH_DEDUP_ENABLED` | `true` | 结果去重 |
| `SEARCH_MAX_PER_DOCUMENT` | `1` | 每文档最多命中数 |
| `SEARCH_MAX_PER_SOURCE` | `3` | 每来源最多命中数 |
| `SEARCH_CANDIDATES_MULTIPLIER` | `3` | Rerank/混合时候选倍数 |

关键词检索：PostgreSQL `ILIKE` + 分词打分（API 层 `keyword_search.py`）；检索范围受 `PolicyService` 按 Project 强制过滤。

### 5.4 LLM（建议报告）

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `LLM_PROVIDER` | `ollama` | 可选 `openai` |
| `LLM_MODEL` | `qwen2.5` | 可改为云模型 |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | 本地 Ollama |
| `OPENAI_API_KEY` | 空 | 云模型时使用 |
| 运行时覆盖 | `data/runtime-config.json` | Web「系统设置」保存，优先级高于 `.env` |

### 5.5 图片 OCR

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `OCR_PROVIDER` | `tesseract` | 可选 `paddleocr`、`none` |
| `OCR_LANG` | `chi_sim+eng` | Tesseract 语言包 |
| Python 库 | pytesseract + Pillow | Worker |
| 系统依赖 | **Tesseract OCR** | 需本机安装并加入 PATH |
| 可选 | PaddleOCR + paddlepaddle | 中文效果更好，需额外 pip 安装 |

### 5.6 图片视觉描述

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `VISION_ENABLED` | `true` | 可关闭 |
| `VISION_PROVIDER` | `ollama` | 可选 `openai`、`none` |
| `VISION_MODEL` | `llava` | Ollama 视觉模型示例 |
| 调用方式 | Ollama `/api/chat` + base64 图片 | 或 OpenAI 多模态 API |

### 5.7 外部 AI 运行时（非 Python 包）

| 工具 | 用途 | 安装示例 |
| --- | --- | --- |
| **Ollama** | 本地 LLM + 视觉模型 | `winget install Ollama.Ollama` |
| **OpenAI API** | 云 LLM / Embedding / 视觉 | 配置 API Key |
| **Tesseract** | OCR | `winget install UB-Mannheim.TesseractOCR` |

---

## 6. 存储与配置

### 6.1 文件存储

| 路径 | 用途 |
| --- | --- |
| `data/uploads/` | 用户上传的原始文件 |
| `data/parsed/` | 解析产物（如 git clone 目录） |
| `data/exports/` | 导出文件（预留） |
| `data/runtime-config.json` | Web 保存的 LLM / 视觉运行时配置 |
| `data/eval/retrieval-eval.json` | 检索评测用例 |

当前策略：`STORAGE_BACKEND=local`（本地目录）；MinIO 仅配置预留。

### 6.2 配置来源与优先级

```text
Web 运行时配置 (data/runtime-config.json)
    ↓ 覆盖
.env 环境变量
    ↓ 覆盖
packages/shared/kb_shared/config.py 默认值
```

### 6.3 认证相关配置（阶段 8）

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `AUTH_ENABLED` | `false` | 是否启用 JWT 登录与 RBAC |
| `AUTH_DEFAULT_USER_ID` | `1` | 开发模式优先使用的用户 ID |
| `AUTH_DEFAULT_WORKSPACE_ID` | `1` | 开发模式默认 Workspace |
| `AUTH_ALLOW_REGISTRATION` | `true` | 是否允许 `/auth/register` |
| `JWT_SECRET` | `change-me-in-production` | 签名密钥（团队模式须修改） |
| `JWT_ACCESS_EXPIRE_MINUTES` | `60` | Access Token 有效期 |
| `JWT_REFRESH_EXPIRE_DAYS` | `14` | Refresh Token 有效期 |
| `WORKER_NAME` | 空（自动生成） | 多 Worker 实例唯一名称 |
| `WORKER_INGESTION_LOCK_TIMEOUT` | `7200` | 源级导入锁超时（秒） |

### 6.4 代码导入与 Worker 配置

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `CODE_SCANNER` | `ripgrep` | 代码仓库文件列举；无 `rg` 时改为 `walk` |
| `CODE_CHUNK_STRATEGY` | `tree_sitter` | 代码切片策略 |
| `CODE_SCAN_MAX_FILES` | `5000` | 单次扫描最大文件数 |
| `GIT_CLONE_DEPTH` | `1` | Git 浅克隆深度 |
| `CHUNK_SIZE` | `800` | 文本切片大小 |
| `CHUNK_OVERLAP` | `100` | 切片重叠 |
| `EMBEDDING_BATCH_SIZE` | `64` | Worker 批量向量化大小 |
| `RQ_QUEUE_NAME` | `default` | RQ 队列名 |

---

## 7. 系统级可选依赖

| 工具 | 用途 | 是否必需 |
| --- | --- | --- |
| **ripgrep (`rg`)** | 代码仓库快速扫描 | 可选（无则回退目录遍历） |
| **Git** | Git 仓库知识源 | 导入 Git 源时必需 |
| **Tesseract** | 图片 OCR | OCR 默认引擎 |
| **Ollama** | 本地 LLM / 视觉描述 | 使用本地模型时必需 |
| **CUDA / GPU 驱动** | 加速 Embedding / 模型 | 可选（CPU 可运行，较慢） |

---

## 8. 开发脚本与工具目录

| 路径 | 说明 |
| --- | --- |
| `scripts/start-docker-middleware.ps1` | 启动 Docker 中间件（postgres/redis/qdrant） |
| `scripts/start-middleware.ps1` | 启动本机中间件（历史/备用） |
| `scripts/stop-native-middleware.ps1` | 停止本机冲突服务 |
| `scripts/start-workers.ps1` | Windows 多 Worker 启动（独立窗口） |
| `scripts/start-workers.sh` | Linux/macOS 多 Worker 启动 |
| `scripts/backfill-qdrant-project-id.py` | Qdrant payload `project_id` 回填 |
| `tools/redis/` | Windows 备用 Redis 二进制（不推荐用于生产） |
| `tools/qdrant/` | Windows 备用 Qdrant 二进制 |

---

## 9. 已实现 vs 未实现能力

| 能力 | 状态 | 阶段 |
| --- | --- | --- |
| 文档 / 网页 / 代码 / Git 导入 | ✅ 已实现 | 2 |
| PDF / Office（Docling） | ✅ 已实现 | 2 |
| 向量检索 + Rerank | ✅ 已实现 | 2 / 6 |
| 混合检索 + 去重 + 元数据过滤 | ✅ 已实现 | 6 |
| 建议报告（LLM + 证据引用） | ✅ 已实现 | 3 |
| 图片 OCR + 视觉描述 | ✅ 已实现 | 4 |
| JWT 登录 + Workspace / Project RBAC | ✅ 已实现 | 8.1–8.2 |
| 审计日志 | ✅ 已实现 | 8.3 |
| 多 Worker 并行 + 源级锁 | ✅ 已实现 | 8.4 |
| Web 登录 / 项目切换 / 成员 / 审计 | ✅ 已实现 | 8.5 |
| Web 创建 Project 表单 | ✅ 已实现 | 8.5（`CreateProjectModal` + 顶栏入口） |
| URL / Git 定时自动 re-import | ❌ 未实现 | 8.6 |
| 视频 / 音频 / Whisper | ❌ 暂不实施 | 5 |
| MinIO 对象存储 | ❌ 未接入 | — |
| 备份迁移脚本 / Linux 部署文档 | ❌ 未实现 | 7 |
| Playwright 动态网页抓取 | ❌ 未接入 | — |

**阶段 8 剩余工作**：仅 **8.6 定时同步**（URL / Git 自动 re-import）；Web 侧项目管理 UI 已闭环。

---

## 10. 版本升级记录（Changelog）

> 每次技术变更请在此追加一条，格式：**日期 — 变更摘要 — 影响范围**

| 日期 | 变更 | 影响 |
| --- | --- | --- |
| 2026-06-29 | Web 新建项目：`CreateProjectModal`、`createProject()` API 封装、顶栏入口（Workspace admin） | Web / 文档 |
| 2026-06-29 | 同步阶段 8 技术栈：JWT/RBAC、审计、多 Worker、新表与路由 | API / Web / shared / 文档 |
| 2026-06-28 | 初版技术栈文档建立；记录阶段 0–6 已完成技术 | 全项目 |
| 2026-06-28 | 阶段 6：混合检索、去重、Qdrant payload 索引、检索评测 API | API / shared / Web |
| 2026-06-28 | 阶段 4：Tesseract/PaddleOCR、Ollama/OpenAI 视觉、图片上传 | Worker / API / Web |
| 2026-06-28 | 阶段 3：Ollama/OpenAI LLM、建议报告 | API / shared / Web |
| 2026-06-28 | 阶段 2：Docling、trafilatura、Tree-sitter、BGE、Qdrant | Worker / shared |

---

## 11. 相关文档

| 文档 | 说明 |
| --- | --- |
| [README.md](../README.md) | 快速启动与阶段验收 |
| [phase-8-auth-design.md](./phase-8-auth-design.md) | 阶段 8 认证与权限设计（设计稿；8.1–8.5 已实现，8.6 待做） |
| [local-multimodal-knowledge-base-project.md](../local-multimodal-knowledge-base-project.md) | 完整项目实施规划 |
| [architecture.md](./architecture.md) | 架构概览 |
| [local-runtime-inventory.md](./local-runtime-inventory.md) | 本机安装路径与端口 |
| [.env.example](../.env.example) | 环境变量模板 |

---

## 12. 维护检查清单

升级或引入新技术时，请确认是否更新了以下项：

- [ ] 本文档对应章节（版本号、配置项、Changelog）
- [ ] `requirements.txt` / `package.json` / `docker-compose.yml`
- [ ] `.env.example` 新增或变更的配置项
- [ ] `README.md` 快速开始（若影响启动方式）
- [ ] 必要时重新导入知识源（Embedding 模型或 Qdrant payload schema 变更）
- [ ] 启用 `AUTH_ENABLED=true` 后检查 JWT 密钥与默认组织种子数据
