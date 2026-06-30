# 本地多模态知识库独立项目实施文档

## 1. 项目定位

本项目是一个独立的本地多模态知识库系统，不和现有 Java 代码重构平台混在一起。

它的目标是：

- 本地部署优先，后续可以迁移到其他服务器或内网环境。
- 支持导入文档、网络链接、代码项目、图片、视频等多种知识源。
- 对导入内容进行解析、切片、向量化、检索、引用和建议生成。
- 使用 Qdrant 作为核心向量库。
- 支持本地模型，也允许配置云模型增强效果。
- 最终形成一个可以独立运行、独立部署、独立维护的知识库产品。

## 2. 项目边界

### 2.1 要做什么

- 做一个新的知识库项目目录。
- 做独立后端服务。
- 做独立 Worker。
- 做独立 Web 管理端。
- 做独立 Docker Compose 部署。
- 做独立数据库和向量库。
- 做知识源导入、解析、切片、索引、检索、建议生成全流程。

### 2.2 不做什么

- 不直接依赖当前 Java 重构 Agent 的扫描任务。
- 不把知识库作为现有项目的一个 Tab 长期维护。
- 不把知识库数据表混到现有重构平台数据库里。
- 不把知识库 Worker 和重构 Worker 混用。
- 不在第一阶段追求企业级权限、审计、多租户和复杂工作流。

## 3. 推荐独立项目结构

建议新建目录，例如：

```text
local-knowledge-base/
  README.md
  .env.example
  docker-compose.yml
  apps/
    api/
      app/
        main.py
        api/
        core/
        models/
        schemas/
        services/
    worker/
      app/
        main.py
        ingestion/
        parsers/
        embeddings/
        vectorstore/
        advice/
    web/
      src/
        pages/
        components/
        api/
  packages/
    shared/
      schemas/
      utils/
  data/
    uploads/
    parsed/
    exports/
  docs/
    architecture.md
    task-breakdown.md
    deployment.md
```

## 4. 总体技术选型

| 模块 | 技术 | 作用 |
| --- | --- | --- |
| Web 管理端 | React + TypeScript + Vite + Ant Design | 知识源管理、任务状态、检索、建议报告展示 |
| API 服务 | Python + FastAPI + Pydantic | 提供 REST API、鉴权预留、任务创建、检索和建议生成 |
| Worker | Python Worker | 执行文档解析、网页抓取、代码扫描、图片/视频处理、向量化 |
| 任务队列 | Redis + RQ 或 Celery | 解耦耗时导入任务，支持后续多 Worker |
| 元数据数据库 | PostgreSQL | 保存知识源、文档、chunk、任务、报告、配置 |
| 向量库 | Qdrant | 保存 embedding 和 payload，支持相似检索和 metadata filter |
| 对象存储 | 本地文件目录，后续 MinIO | 保存原始文件、解析产物、图片、视频、转写文本 |
| 文档解析 | Docling / Unstructured | PDF、Office、HTML、表格、图片 OCR 解析 |
| 网页抓取 | Playwright + trafilatura/readability | 动态网页访问、正文抽取、递归抓取 |
| 代码解析 | Tree-sitter + ripgrep，Java 后续 JavaParser | 代码文件识别、函数/类切片、项目结构提取 |
| 图片处理 | PaddleOCR/Tesseract + 视觉模型 | OCR、图片描述、图表解释 |
| 视频处理 | ffmpeg + faster-whisper + 关键帧抽取 | 音频转写、时间戳、关键帧说明 |
| Embedding | BGE-M3 / bge-large-zh / OpenAI embedding | 文本、代码、转写内容向量化 |
| Rerank | bge-reranker-v2-m3 / 云 rerank | 对初筛结果重排序 |
| LLM 建议 | Ollama/vLLM + OpenAI/其他云模型 | 基于证据生成建议、摘要、方案和报告 |

## 5. 环境、中间件与配置清单

### 5.1 基础运行环境

| 名称 | 用途 | Windows 是否可安装 | Linux 是否可安装 | 建议 |
| --- | --- | --- | --- | --- |
| Docker Desktop / Docker Engine | 启动 PostgreSQL、Redis、Qdrant、MinIO 等服务 | 可以，推荐 Docker Desktop + WSL2 | 可以，推荐 Docker Engine | 必装，降低本地和服务器差异 |
| Git | 拉取代码、同步代码项目知识源 | 可以 | 可以 | 必装 |
| Python 3.11+ / 3.12 | API、Worker、解析、模型调用 | 可以 | 可以 | 推荐 3.12 |
| Node.js 20+ | Web 前端开发和构建 | 可以 | 可以 | 推荐 LTS |
| pnpm / npm | 前端包管理 | 可以 | 可以 | npm 可先满足 MVP |
| FFmpeg | 视频抽音频、关键帧 | 可以 | 可以 | 视频阶段必装 |
| CUDA 驱动 | 本地大模型、OCR、Whisper GPU 加速 | 可以，但配置更复杂 | 可以，服务器更常见 | 没 GPU 可先不用 |

### 5.2 必需中间件

| 中间件 | 用途 | Windows 本地 | Linux 服务器 | 部署建议 |
| --- | --- | --- | --- | --- |
| PostgreSQL | 保存知识源、任务、文档、chunk、报告、配置 | 可以用 Docker | 可以用 Docker 或原生安装 | 推荐 Docker Compose 管理 |
| Redis | 任务队列、Worker 异步任务 | 可以用 Docker | 可以用 Docker 或原生安装 | 推荐 Docker Compose 管理 |
| Qdrant | 向量库，保存 embedding 和 payload | 可以用 Docker | 可以用 Docker 或原生安装 | Windows 必须使用 Docker named volume |
| MinIO | 对象存储，保存上传文件、解析产物、图片、视频 | 可以用 Docker | 可以用 Docker 或独立部署 | MVP 可先用本地目录，推荐早期引入 |

### 5.3 可选模型与 AI 服务

| 服务/模型 | 用途 | Windows 是否可用 | Linux 是否可用 | 建议 |
| --- | --- | --- | --- | --- |
| Ollama | 本地 LLM 服务 | 可以 | 可以 | 本地原型方便 |
| vLLM | 本地/服务器 LLM 推理 | Windows 不推荐 | 推荐 Linux + GPU | 服务器部署更合适 |
| OpenAI / 其他云模型 | 高质量 LLM、embedding、多模态理解 | 可以调用 API | 可以调用 API | 推荐作为增强和兜底 |
| BGE-M3 | 本地 embedding | 可以，CPU/GPU 均可 | 可以 | 中文和多语言检索推荐 |
| bge-large-zh | 中文 embedding | 可以 | 可以 | 中文知识库可选 |
| bge-reranker-v2-m3 | 检索结果重排 | 可以 | 可以 | 检索质量增强阶段引入 |
| faster-whisper | 视频/音频转写 | 可以，CPU 较慢 | 可以，GPU 更好 | 视频阶段引入 |
| PaddleOCR | 图片 OCR | 可以 | 可以 | 图片阶段引入 |
| Tesseract OCR | 轻量 OCR | 可以 | 可以 | 简单 OCR 可选 |

### 5.4 文档、网页、代码解析依赖

| 工具 | 用途 | Windows 是否可用 | Linux 是否可用 | 建议 |
| --- | --- | --- | --- | --- |
| Docling | PDF、Office、表格、版面解析 | 可以 | 可以 | 文档解析优先选择 |
| Unstructured | 多格式文档解析 | 可以 | 可以 | 作为 Docling 替代或补充 |
| Playwright | 动态网页抓取 | 可以 | 可以 | 网页导入必备 |
| trafilatura / readability | 网页正文抽取 | 可以 | 可以 | 提高网页正文质量 |
| Tree-sitter | 代码语法解析 | 可以 | 可以 | 代码项目切片增强 |
| ripgrep | 快速搜索代码文件 | 可以 | 可以 | 代码项目扫描推荐 |

### 5.5 推荐端口

| 服务 | 默认端口 | 说明 |
| --- | --- | --- |
| Web | 5173 | 前端开发服务 |
| API | 8000 | FastAPI 服务 |
| PostgreSQL | 5432 | 元数据数据库 |
| Redis | 6379 | 任务队列 |
| Qdrant HTTP | 6333 | 向量库 HTTP API |
| Qdrant gRPC | 6334 | 向量库 gRPC |
| MinIO API | 9000 | 对象存储 API |
| MinIO Console | 9001 | 对象存储控制台 |
| Ollama | 11434 | 本地模型 API |

### 5.6 核心环境变量

| 配置项 | 示例 | 作用 |
| --- | --- | --- |
| `APP_ENV` | `local` | 当前运行环境 |
| `API_HOST` | `0.0.0.0` | API 监听地址 |
| `API_PORT` | `8000` | API 端口 |
| `DATABASE_URL` | `postgresql+psycopg://kb:kb@postgres:5432/kb` | PostgreSQL 连接 |
| `REDIS_URL` | `redis://redis:6379/0` | Redis 连接 |
| `QDRANT_URL` | `http://qdrant:6333` | Qdrant 地址 |
| `QDRANT_COLLECTION` | `local_knowledge` | Qdrant collection |
| `STORAGE_BACKEND` | `local` / `minio` | 原始文件存储方式 |
| `LOCAL_STORAGE_PATH` | `./data/uploads` | 本地文件存储路径 |
| `MINIO_ENDPOINT` | `http://minio:9000` | MinIO 地址 |
| `MINIO_BUCKET` | `knowledge-base` | MinIO bucket |
| `EMBEDDING_PROVIDER` | `local_bge` / `openai` | embedding 供应商 |
| `EMBEDDING_MODEL` | `BAAI/bge-m3` | embedding 模型 |
| `LLM_PROVIDER` | `ollama` / `openai` | LLM 供应商 |
| `LLM_MODEL` | `qwen2.5` / `gpt-*` | 建议生成模型 |
| `OPENAI_API_KEY` | `sk-...` | 云模型 API Key |
| `OCR_PROVIDER` | `paddleocr` | OCR 供应商 |
| `WHISPER_MODEL` | `medium` | 视频转写模型 |
| `MAX_UPLOAD_MB` | `1024` | 单文件上传限制 |
| `MAX_CRAWL_DEPTH` | `1` | 网页递归抓取深度 |

### 5.7 Windows 环境建议

Windows 可以完成本地开发和演示，推荐方式：

1. 安装 Docker Desktop，并启用 WSL2 backend。
2. 使用 Docker Compose 启动 PostgreSQL、Redis、Qdrant、MinIO。
3. Qdrant 不要把 Windows 本地目录直接 bind mount 到 `/qdrant/storage`，使用 Docker named volume。
4. Python、Node.js、Git 可以原生安装。
5. FFmpeg 可以用 winget/chocolatey 安装，也可以放入 PATH。
6. 本地大模型可用 Ollama；如果要跑大模型 GPU，需要额外配置 NVIDIA 驱动和 CUDA。

Windows 适合：

- 本地开发。
- 原型验证。
- 小规模知识库。
- 文档、网页、代码导入。

Windows 不太适合：

- 长时间高并发服务。
- 大规模视频转写。
- 多 GPU 推理。
- 企业级稳定部署。

### 5.8 Linux 环境建议

Linux 更适合正式部署和长期运行，推荐 Ubuntu Server 22.04/24.04。

建议：

1. 安装 Docker Engine 和 Docker Compose Plugin。
2. 使用 Compose 或 Kubernetes 部署 PostgreSQL、Redis、Qdrant、MinIO、API、Worker、Web。
3. 如果需要本地模型推理，优先选择 NVIDIA GPU 服务器。
4. 使用 Nginx 做反向代理和 HTTPS。
5. 使用 systemd 或容器 restart policy 保证服务自动恢复。
6. 使用 pg_dump、Qdrant snapshot、MinIO bucket 备份做迁移和灾备。

Linux 适合：

- 团队共享部署。
- 大规模文档和视频处理。
- 多 Worker 并行。
- 本地模型推理。
- 长期稳定运行。

### 5.9 最小安装组合

如果只是第一版 MVP，最小需要：

| 类型 | 需要安装 |
| --- | --- |
| 基础环境 | Docker、Git、Python 3.12、Node.js 20 |
| 中间件 | PostgreSQL、Redis、Qdrant |
| 后端依赖 | FastAPI、Pydantic、SQLAlchemy、Alembic、RQ/Celery、qdrant-client |
| 前端依赖 | React、TypeScript、Vite、Ant Design |
| 文档导入 | Docling 或先支持 Markdown/TXT/HTML |
| 网页导入 | Playwright、trafilatura/readability |
| 代码导入 | ripgrep、Tree-sitter 可后置 |
| 模型 | 先用云模型或轻量本地 embedding |

### 5.10 完整安装组合

如果要完整覆盖文档、网页、代码、图片、视频，需要：

| 类型 | 需要安装 |
| --- | --- |
| 基础环境 | Docker、Git、Python、Node.js、FFmpeg |
| 中间件 | PostgreSQL、Redis、Qdrant、MinIO |
| 文档解析 | Docling、Unstructured |
| 网页解析 | Playwright、trafilatura/readability |
| 代码解析 | ripgrep、Tree-sitter |
| 图片处理 | PaddleOCR 或 Tesseract、视觉模型 |
| 视频处理 | FFmpeg、faster-whisper、关键帧抽取 |
| 向量模型 | BGE-M3 或云 embedding |
| 重排模型 | bge-reranker-v2-m3 |
| 建议模型 | Ollama/vLLM/OpenAI/其他云模型 |

### 5.11 部署形态建议

| 阶段 | 部署方式 | 说明 |
| --- | --- | --- |
| 本地开发 | Windows + Docker Desktop | 快速开发和验证 |
| 本地高级验证 | Windows + Docker + Ollama | 可验证本地模型能力 |
| 小团队内网 | Linux + Docker Compose | 推荐第一版团队部署 |
| 大规模团队 | Linux + Kubernetes | 多 Worker、多服务扩缩容 |
| 模型重负载 | Linux GPU Server | 视频、OCR、大模型推理更稳定 |

### 5.12 本地安装记录与查看方式

为了后续迁移、排错和交接，项目必须维护一份本地运行环境清单。建议在独立项目中创建：

```text
docs/local-runtime-inventory.md
```

这个文件记录每个组件的：

- 组件名称。
- 当前版本。
- 安装方式。
- 安装位置。
- 数据存储位置。
- 端口。
- 账号或访问方式。
- 如何查看数据内容。
- 如何备份和恢复。

不要把真实密码、API Key 写进文档。敏感信息只写在 `.env` 或密码管理工具里。

#### 5.12.1 必须记录的组件

| 组件 | 要记录什么 |
| --- | --- |
| Docker | Docker 版本、Docker Desktop/Engine 版本、数据目录、volume 列表 |
| Docker Compose | Compose 版本、使用的 compose 文件路径 |
| PostgreSQL | 镜像版本、端口、数据库名、用户名、volume 名称、初始化 SQL、已建表 |
| Redis | 镜像版本、端口、volume 名称、队列库编号 |
| Qdrant | 镜像版本、HTTP/gRPC 端口、collection 名称、volume 名称、snapshot 位置 |
| MinIO | 镜像版本、API/Console 端口、bucket 名称、volume 名称 |
| Python | Python 版本、虚拟环境路径、依赖文件、关键依赖版本 |
| Node.js | Node 版本、npm/pnpm 版本、前端依赖版本 |
| FFmpeg | FFmpeg 版本、安装位置 |
| OCR | PaddleOCR/Tesseract 版本、模型路径 |
| Whisper | faster-whisper/Whisper 版本、模型名称、模型缓存路径 |
| Embedding 模型 | 模型名称、维度、版本、缓存路径或 API 供应商 |
| LLM 模型 | 模型供应商、模型名称、API Base、本地模型路径 |

#### 5.12.2 Windows 查看命令

| 内容 | 命令 |
| --- | --- |
| Docker 版本 | `docker version` |
| Docker Compose 版本 | `docker compose version` |
| 正在运行的容器 | `docker ps` |
| 所有容器 | `docker ps -a` |
| Docker volume | `docker volume ls` |
| 查看 volume 详情 | `docker volume inspect <volume-name>` |
| Python 位置 | `where python` |
| Python 版本 | `python --version` |
| Python 包版本 | `pip freeze` 或 `pip show <package>` |
| Node 位置 | `where node` |
| Node 版本 | `node -v` |
| npm 版本 | `npm -v` |
| FFmpeg 位置 | `where ffmpeg` |
| FFmpeg 版本 | `ffmpeg -version` |
| Ollama 模型 | `ollama list` |

#### 5.12.3 Linux 查看命令

| 内容 | 命令 |
| --- | --- |
| Docker 版本 | `docker version` |
| Docker Compose 版本 | `docker compose version` |
| 正在运行的容器 | `docker ps` |
| Docker volume | `docker volume ls` |
| 查看 volume 详情 | `docker volume inspect <volume-name>` |
| Python 位置 | `which python3` |
| Python 版本 | `python3 --version` |
| Python 包版本 | `pip freeze` 或 `pip show <package>` |
| Node 位置 | `which node` |
| Node 版本 | `node -v` |
| npm 版本 | `npm -v` |
| FFmpeg 位置 | `which ffmpeg` |
| FFmpeg 版本 | `ffmpeg -version` |
| GPU 状态 | `nvidia-smi` |
| Ollama 模型 | `ollama list` |

#### 5.12.4 PostgreSQL 查看方式

如果 PostgreSQL 用 Docker Compose 部署，推荐这样查看：

```bash
docker compose ps postgres
docker compose exec postgres psql -U kb -d kb
```

进入 `psql` 后常用命令：

```sql
\l
\dt
\d knowledge_source
SELECT id, title, source_type, status, created_at FROM knowledge_source ORDER BY id DESC LIMIT 20;
SELECT id, source_id, status, created_at FROM ingestion_task ORDER BY id DESC LIMIT 20;
SELECT id, source_id, document_type, title FROM document ORDER BY id DESC LIMIT 20;
SELECT id, document_id, modality, left(content, 120) FROM chunk ORDER BY id DESC LIMIT 20;
SELECT id, query, created_at FROM advice_report ORDER BY id DESC LIMIT 20;
```

也可以安装图形化工具：

- DBeaver。
- DataGrip。
- pgAdmin。

建议记录：

- 数据库名。
- 用户名。
- 端口。
- volume 名称。
- 当前已建表清单。
- Alembic migration 版本。

#### 5.12.5 Qdrant 查看方式

查看服务状态：

```bash
curl http://localhost:6333
curl http://localhost:6333/collections
```

查看 collection：

```bash
curl http://localhost:6333/collections/local_knowledge
```

查看 collection points 数量和配置：

```bash
curl http://localhost:6333/collections/local_knowledge
```

Qdrant 也提供 Web UI，通常可以访问：

```text
http://localhost:6333/dashboard
```

建议记录：

- Qdrant 镜像版本。
- collection 名称。
- 向量维度。
- distance 类型。
- embedding 模型名称。
- Docker volume 名称。
- snapshot 文件位置。

#### 5.12.6 Redis 查看方式

如果 Redis 用 Docker Compose 部署：

```bash
docker compose ps redis
docker compose exec redis redis-cli
```

进入 `redis-cli` 后：

```text
PING
DBSIZE
KEYS *
LLEN rq:queue:default
```

注意：Redis 只做任务队列和临时缓存，不作为长期数据源。长期任务状态必须保存在 PostgreSQL。

#### 5.12.7 MinIO 查看方式

MinIO Console 默认访问：

```text
http://localhost:9001
```

需要记录：

- endpoint。
- console 地址。
- bucket 名称。
- access key 的保存位置。
- Docker volume 名称。
- bucket 下的目录结构。

建议 bucket 结构：

```text
knowledge-base/
  uploads/
  parsed/
  thumbnails/
  transcripts/
  exports/
```

#### 5.12.8 模型查看方式

Ollama：

```bash
ollama list
ollama show <model-name>
```

Python/HuggingFace 模型缓存常见位置：

```text
Windows: C:\Users\<user>\.cache\huggingface
Linux: /home/<user>/.cache/huggingface
```

需要记录：

- LLM 供应商。
- LLM 模型名称。
- Embedding 模型名称。
- Embedding 维度。
- Rerank 模型名称。
- OCR 模型名称。
- Whisper 模型名称。
- 模型缓存路径。
- 是否依赖 GPU。

#### 5.12.9 每次安装后必须更新清单

每新增一个组件，都要更新 `docs/local-runtime-inventory.md`。

每完成一个阶段，也要更新：

- 组件版本。
- 新增端口。
- 新增表。
- 新增 Qdrant collection。
- 新增 MinIO bucket 或目录。
- 新增模型。
- 新增环境变量。
- 如何查看和验证。

## 6. Web 前端视觉与交互要求

Web 管理端要做成简洁、线条化、专业稳定的科技感暗色风格。

### 5.1 整体风格

- 主色调：深蓝、黑灰。
- 强调色：高亮青色，用于主按钮、选中态、关键指标、进度和状态提示。
- 视觉气质：专业、克制、稳定，不做过度炫技动画。
- 页面感觉：简洁、清晰、信息密度适中。

### 5.2 布局要求

- 使用卡片式布局承载主要信息块。
- 使用栅格布局组织页面，保证导入区、任务区、检索区、报告区层次清楚。
- 页面不堆满信息，核心操作要突出。
- 常用页面建议结构：
  - 顶部：产品名称、当前状态、全局操作。
  - 左侧或顶部导航：知识源、导入任务、检索、建议报告、设置。
  - 主内容区：卡片 + 表格 + 检索结果。
  - 右侧或下方：详情预览、证据引用、任务日志。

### 5.3 视觉细节

- 大量使用毛玻璃效果提升层次感。
- 卡片使用细边框和轻微微投影。
- 背景以深蓝黑灰渐变或深色纯色为主。
- 分割线要细，不要厚重。
- 圆角适中，避免过度圆润。
- 状态色要克制：
  - 成功：青绿。
  - 处理中：高亮青色。
  - 警告：琥珀色。
  - 失败：低饱和红色。

### 5.4 交互动效

- 动效要克制、顺滑。
- 按钮 hover、卡片 hover、Tab 切换、任务进度变化可以有轻微过渡。
- 不使用大幅度弹跳、旋转、闪烁等不稳定动效。
- 任务处理、索引进度、检索加载要有明确反馈。
- 页面交互重点是专业和可信，不是娱乐化。

### 5.5 页面组件要求

| 页面 | 设计重点 |
| --- | --- |
| 首页 / Dashboard | 展示知识源数量、索引任务状态、向量库状态、最近报告 |
| 知识源页面 | 卡片 + 表格，突出来源类型、状态、更新时间、绑定项目 |
| 导入页面 | 表单简洁，支持拖拽上传，URL/目录/文件类型选择清晰 |
| 索引任务页面 | 进度条、状态 Tag、日志预览，强调后台任务可追踪 |
| 检索页面 | 大输入框 + 筛选条件 + 证据卡片，突出引用来源 |
| 建议报告页面 | Markdown 预览 + 证据引用侧栏，方便复核 |
| 设置页面 | 模型、Qdrant、存储、队列配置分组展示 |

## 7. 核心数据流

```text
用户导入知识源
  -> API 创建 source 和 ingestion_task
  -> Worker 拉取任务
  -> Parser 解析原始内容
  -> Chunker 切片
  -> Embedder 生成向量
  -> Qdrant 写入向量和 payload
  -> PostgreSQL 保存元数据
  -> 用户检索或生成建议
  -> Retriever 从 Qdrant 检索
  -> Reranker 重排
  -> LLM 基于证据生成建议报告
```

## 8. 阶段规划

### 阶段 0：项目骨架与独立部署

目标：先把独立项目跑起来。

完成后应具备：

- 能独立启动 API、Worker、Web。
- 能独立启动 PostgreSQL、Redis、Qdrant。
- 不依赖当前代码重构项目。
- 有 `.env.example` 和 `docker-compose.yml`。

任务拆解：

| 任务 | 要完成什么 | 技术点 | 完成标准 |
| --- | --- | --- | --- |
| 0.1 创建项目目录 | 新建 `local-knowledge-base` 独立项目 | 目录规划、README、Git ignore | 项目能单独打开、单独运行 |
| 0.2 搭建 API | 创建 FastAPI 服务和健康检查接口 | FastAPI、Pydantic、uvicorn | `GET /health` 返回 ok |
| 0.3 搭建 Worker | 创建 Worker 进程和任务轮询骨架 | Python Worker、日志、异常处理 | Worker 能启动并等待任务 |
| 0.4 搭建 Web | 创建 React 管理端 | Vite、React、Ant Design | 页面能访问 API 健康状态 |
| 0.5 搭建 Compose | 配置 PostgreSQL、Redis、Qdrant、API、Worker、Web | Docker Compose、volume、network | `docker compose up` 能启动所有服务 |
| 0.6 配置管理 | 统一读取环境变量 | `.env`、Pydantic Settings | 本地和服务器可以用不同配置启动 |

### 阶段 1：知识源和任务系统

目标：先建立“导入什么、任务状态是什么、结果在哪里”的基础数据模型。

完成后应具备：

- 能登记知识源。
- 能创建导入任务。
- 能查看任务状态。
- 能保存原始文件或 URL 信息。

任务拆解：

| 任务 | 要完成什么 | 技术点 | 完成标准 |
| --- | --- | --- | --- |
| 1.1 数据库模型 | 建立 source、document、chunk、task、report 表 | PostgreSQL、SQLAlchemy/Alembic | 数据库迁移可执行 |
| 1.2 知识源 API | 新增创建/列表/详情/删除知识源接口 | FastAPI、Pydantic schema | Web 能登记文档、URL、代码目录等来源 |
| 1.3 任务 API | 新增任务创建、列表、详情接口 | Redis/RQ 或 Celery、任务状态机 | 用户能看到 pending/running/completed/failed |
| 1.4 文件存储 | 保存上传文件、原始抓取内容、解析产物 | 本地文件目录、hash、路径规范 | 原始数据可追溯，不丢失 |
| 1.5 Web 页面 | 做知识源列表和任务列表 | React、Ant Design Table/Form | 页面能登记来源并看到任务状态 |

### 阶段 2：文本类知识导入 MVP

目标：先把文档、网页、代码项目三类主链路跑通。

完成后应具备：

- 文本文档能导入。
- URL 能抓取正文。
- 代码项目能扫描源码。
- 内容能切片。
- 内容能写入 Qdrant。
- 能检索并返回引用片段。

任务拆解：

| 任务 | 要完成什么 | 技术点 | 完成标准 |
| --- | --- | --- | --- |
| 2.1 文档解析 | 支持 Markdown、TXT、HTML、JSON、YAML、CSV | Python 文件解析、编码识别 | 导入文本文件后生成 document |
| 2.2 PDF/Office 解析 | 支持 PDF、Word、PPT、Excel | Docling 或 Unstructured | 能提取正文、标题、表格基础内容 |
| 2.3 网页抓取 | 支持公开 URL 抓取正文 | Playwright、trafilatura/readability | URL 导入后得到正文和 metadata |
| 2.4 代码项目扫描 | 支持本地目录和 Git 仓库 | ripgrep、Tree-sitter、ignore 规则 | 能识别源码、README、配置文件 |
| 2.5 切片策略 | 按标题、段落、代码函数/类切片 | chunk size、overlap、metadata | chunk 有来源、页码/路径/行号 |
| 2.6 Embedding | 文本和代码生成向量 | BGE-M3 或 OpenAI embedding | 每个 chunk 有 embedding |
| 2.7 写入 Qdrant | 创建 collection 并 upsert points | Qdrant REST/gRPC、payload | Qdrant 中可查到向量和元数据 |
| 2.8 检索 API | 按 query 检索相关 chunk | Qdrant search、filter | 返回内容、score、来源、引用信息 |
| 2.9 Web 检索页 | 输入问题并展示结果 | React、列表、引用展示 | 用户能看到相关片段和来源 |

### 阶段 3：建议生成和报告

目标：把检索结果变成有证据支撑的建议。

完成后应具备：

- 能基于知识库内容回答问题。
- 能生成建议报告。
- 报告必须引用证据。
- 报告可保存和导出。

任务拆解：

| 任务 | 要完成什么 | 技术点 | 完成标准 |
| --- | --- | --- | --- |
| 3.1 检索编排 | query -> retrieve -> rerank -> context | Retriever、Reranker、prompt assembly | 返回 top-k 高相关证据 |
| 3.2 建议 Prompt | 固定建议输出结构 | Prompt template、JSON schema | 输出包含结论、依据、行动项、风险 |
| 3.3 LLM 接入 | 支持本地和云模型 | Ollama/vLLM、OpenAI SDK、模型配置 | 可切换模型供应商 |
| 3.4 结构化输出 | LLM 输出 JSON + Markdown | Pydantic 校验、失败重试 | 格式错误能重试或降级 |
| 3.5 报告保存 | 保存建议报告和引用证据 | PostgreSQL、report 表 | 历史报告可查看 |
| 3.6 报告导出 | 支持 Markdown 导出，后续 PDF | Markdown、HTML/PDF 可后置 | 用户能下载报告 |
| 3.7 Web 报告页 | 展示报告、证据、来源 | React、Markdown preview | 用户能检查每条建议的证据 |

### 阶段 4：图片知识导入

目标：图片不只是保存文件，而是能提取文字和视觉信息。

完成后应具备：

- 图片能 OCR。
- 图片能生成描述。
- 图表/截图类内容能被检索。
- 建议报告能引用图片来源。

任务拆解：

| 任务 | 要完成什么 | 技术点 | 完成标准 |
| --- | --- | --- | --- |
| 4.1 图片上传 | 支持 PNG/JPG/WebP 导入 | 文件上传、对象存储 | 图片文件可保存和预览 |
| 4.2 OCR | 提取图片文字 | PaddleOCR 或 Tesseract | 截图/扫描件能提取文字 |
| 4.3 图片描述 | 生成视觉摘要 | 本地视觉模型或云多模态模型 | 输出对象、场景、图表说明 |
| 4.4 图片切片 | 将 OCR 和描述转为 chunk | multimodal metadata | chunk 带图片路径和区域信息 |
| 4.5 图片检索 | 图片内容可被文本 query 检索 | 文本 embedding、可选 CLIP | 搜索能命中图片描述/OCR |
| 4.6 Web 预览 | 展示图片和命中证据 | React Image Preview | 检索结果可打开图片来源 |

### 阶段 5：视频知识导入

目标：视频能变成可检索的时间线知识。

完成后应具备：

- 视频能上传。
- 音频能转写。
- 关键帧能抽取。
- 能按时间戳检索和引用。

任务拆解：

| 任务 | 要完成什么 | 技术点 | 完成标准 |
| --- | --- | --- | --- |
| 5.1 视频上传 | 支持 MP4/MOV/WebM | 文件上传、大小限制、对象存储 | 视频可保存和预览 |
| 5.2 音频抽取 | 从视频提取音频 | ffmpeg | 生成 wav/mp3 中间文件 |
| 5.3 语音转写 | 生成带时间戳文本 | faster-whisper / Whisper | 转写文本包含 start/end |
| 5.4 关键帧抽取 | 按时间或场景抽取关键帧 | ffmpeg、scene detection | 生成关键帧图片 |
| 5.5 关键帧理解 | 对关键帧 OCR/视觉描述 | OCR、视觉模型 | 生成每个关键帧描述 |
| 5.6 视频切片 | 按时间段生成 chunk | transcript chunk、timestamp metadata | chunk 可定位到视频时间 |
| 5.7 视频检索 | 支持按问题检索视频片段 | Qdrant filter、timestamp payload | 结果带视频时间戳 |
| 5.8 Web 播放定位 | 点击证据跳到时间点 | HTML5 video、time seek | 用户能复核视频证据 |

### 阶段 6：检索质量增强

目标：让知识库从“能搜到”变成“搜得准”。

完成后应具备：

- 支持 metadata filter。
- 支持 rerank。
- 支持混合检索。
- 支持项目/来源/类型过滤。

任务拆解：

| 任务 | 要完成什么 | 技术点 | 完成标准 |
| --- | --- | --- | --- |
| 6.1 Payload 设计 | 统一 source_type、modality、project、path、url、page、timestamp | Qdrant payload schema | 所有检索结果都有可追溯 metadata |
| 6.2 元数据过滤 | 支持按项目、类型、时间、来源过滤 | Qdrant filter | 用户能限定检索范围 |
| 6.3 Rerank | 对 top-k 候选重排 | bge-reranker-v2-m3 / 云 rerank | 相关结果排序更靠前 |
| 6.4 混合检索 | dense + sparse 或 keyword fallback | Qdrant hybrid search、BM25 | 专有名词和语义问题都能搜 |
| 6.5 去重和聚合 | 合并同源相近 chunk | score fusion、source grouping | 检索结果不重复刷屏 |
| 6.6 评测集 | 建立问题-答案-证据集 | retrieval eval | 能量化检索准确率 |

### 阶段 7：部署、迁移和运维

目标：本地完成后可以迁移到服务器部署。

完成后应具备：

- Windows 本地可运行。
- Linux 服务器可运行。
- 数据可备份和恢复。
- Qdrant 数据可迁移。

任务拆解：

| 任务 | 要完成什么 | 技术点 | 完成标准 |
| --- | --- | --- | --- |
| 7.1 本地 Compose | Windows 本地 Docker Compose | Docker Desktop、named volume | 一条命令启动全套服务 |
| 7.2 服务器 Compose | Linux 服务器部署配置 | Docker Compose、Nginx 可选 | 服务器能启动同样服务 |
| 7.3 环境变量模板 | 区分 local/server/prod 配置 | `.env`、secrets | 不改代码切换环境 |
| 7.4 数据备份 | PostgreSQL、Qdrant、对象文件备份 | pg_dump、Qdrant snapshot、文件归档 | 能备份到指定目录 |
| 7.5 数据恢复 | 从备份恢复服务 | restore scripts | 新服务器能恢复数据 |
| 7.6 迁移文档 | 写清从 Windows 到服务器的步骤 | README、deployment.md | 用户按文档能迁移 |
| 7.7 健康检查 | 服务健康和任务状态检查 | health endpoint、logs | 部署后能定位问题 |

### 阶段 8：团队化能力

> 详细设计见 [docs/phase-8-auth-design.md](docs/phase-8-auth-design.md)。

目标：从个人本地工具变成团队可用平台。

完成后应具备：

- 用户登录。
- 项目隔离。
- 权限控制。
- 审计日志。
- 多 Worker。

任务拆解：

| 任务 | 要完成什么 | 技术点 | 完成标准 |
| --- | --- | --- | --- |
| 8.1 用户系统 | 登录、用户、角色 | JWT/OIDC、RBAC | 不同用户能登录 |
| 8.2 权限控制 | 知识库、来源、报告权限 | RBAC、resource policy | 用户只能访问授权内容 |
| 8.3 审计日志 | 记录导入、删除、模型调用 | audit_log | 高风险操作可追溯 |
| 8.4 多 Worker | 支持并行导入任务 | Redis Queue、worker scaling | 多个任务能并行处理 |
| 8.5 项目空间 | 按项目/团队隔离知识 | workspace/project model | 不同项目知识互不干扰 |
| 8.6 定时同步 | 定时同步网页和 Git 仓库 | scheduler、cron、webhook | 知识源能自动更新 |

## 9. 本地完成后迁移到 Linux 的风险清单

终极目标是先在 Windows 本地完成项目，再平滑迁移到 Linux。这个目标可行，但需要从第一天就按“可迁移部署”设计，否则后面会遇到路径、数据、模型、文件和容器差异问题。

### 9.1 最大原则

- 所有中间件都尽量用 Docker Compose 管理。
- 本地开发和 Linux 部署使用同一套服务名，例如 `postgres`、`redis`、`qdrant`、`minio`。
- 业务代码不写死 Windows 路径。
- 所有路径、端口、模型、存储都通过 `.env` 配置。
- 原始文件、PostgreSQL、Qdrant、MinIO 必须有备份和恢复方案。
- 不把“本地临时目录”当成长期数据源。

### 9.2 风险总表

| 风险 | 表现 | 原因 | 规避策略 |
| --- | --- | --- | --- |
| Windows 路径不可迁移 | Linux 上找不到 `E:\docs\xxx.pdf` | 数据库存了绝对路径 | 入库时复制到统一对象存储或项目 `data/uploads`，数据库只存 storage key |
| Qdrant 数据损坏 | Windows 重启后向量异常或丢失 | Windows bind mount 非 POSIX 文件系统 | Windows 必须使用 Docker named volume，不直接挂载 NTFS 目录 |
| SQLite/本地文件难迁移 | 本地能跑，服务器数据不完整 | 数据散落在本机目录 | MVP 起步就用 PostgreSQL + MinIO/统一文件目录 |
| 模型供应商差异 | 本地用 Ollama，服务器用云模型后效果不同 | prompt、上下文长度、模型能力不同 | 做模型适配层，保存模型配置和调用日志 |
| Embedding 模型更换 | 迁移后检索结果变差 | 新旧 embedding 维度或语义空间不同 | collection 记录 embedding model/version，更换模型必须重建索引 |
| 依赖安装差异 | Windows 能装，Linux 镜像构建失败 | OCR、Whisper、Playwright 系统依赖不同 | 用 Dockerfile 固化依赖，分基础镜像和可选多媒体镜像 |
| 大文件迁移慢 | 视频、PDF、图片很多，迁移耗时 | 原始文件和解析产物体积大 | 使用 MinIO bucket 或明确 data 目录归档策略 |
| GPU 能力差异 | 本地 CPU 可用但慢，服务器 GPU 配置复杂 | CUDA、驱动、镜像版本不一致 | 第一版模型推理可走云 API，本地 GPU 作为增强 |
| 队列任务丢失 | 迁移时任务状态不一致 | Redis 是临时队列，不适合长期状态 | 任务状态落 PostgreSQL，Redis 只做队列 |
| 网页抓取不可复现 | 迁移后抓到内容和本地不同 | 页面更新、反爬、网络差异 | 保存抓取快照、抓取时间、URL、HTTP 状态、正文 hash |
| 文件权限问题 | Linux 容器无法读写上传目录 | UID/GID、volume 权限不同 | 容器内统一运行用户，部署文档写明目录权限 |
| 端口冲突 | Linux 上服务启动失败 | 服务器已有 PostgreSQL/Redis/Nginx | 所有端口可配置，生产用 Nginx 反代 |
| 时区和时间格式 | 任务时间显示错乱 | Windows/Linux 时区不同 | 全部数据库时间用 UTC，前端按本地时区显示 |
| 中文编码问题 | 文件名或正文乱码 | Windows 编码和 Linux UTF-8 差异 | 统一 UTF-8，解析时记录原始编码和失败原因 |
| 备份不完整 | 恢复后能查表但文件打不开 | 只备份数据库，没备份对象文件和 Qdrant | 备份必须包含 PostgreSQL、Qdrant snapshot、MinIO/data |

### 9.3 当前计划里需要提前调整的点

当前计划总体可行，但为了迁移更顺，需要注意这些调整：

1. 第一版就建议使用 PostgreSQL，不建议先用 SQLite。
2. 第一版就建议使用 MinIO 或统一对象存储抽象，不建议长期只存 Windows 本机路径。
3. 第一版就要做 Docker Compose，不要等功能完成后再容器化。
4. 第一版就要区分 `local`、`server` 两套 `.env` 示例。
5. 第一版就要保存 embedding 模型名称、维度和版本。
6. 第一版就要保存原始文件 hash、解析结果 hash、chunk hash。
7. 第一版就要写备份/恢复脚本，哪怕很简单。
8. 图片和视频处理不要一开始强依赖本地 GPU，可以先支持云模型或 CPU 慢速模式。

### 9.4 迁移时必须带走的数据

| 数据 | 存在哪里 | 迁移方式 |
| --- | --- | --- |
| 知识源、任务、文档、chunk、报告元数据 | PostgreSQL | `pg_dump` / `pg_restore` |
| 向量数据和 payload | Qdrant | Qdrant snapshot 或 collection 导出 |
| 原始上传文件 | MinIO 或 `data/uploads` | bucket mirror 或文件归档 |
| 解析产物 | MinIO 或 `data/parsed` | bucket mirror 或文件归档 |
| 视频转写和关键帧 | MinIO 或 `data/parsed/video` | bucket mirror 或文件归档 |
| 模型配置 | `.env` / settings 表 | 复制配置，敏感 key 单独管理 |
| 任务日志和模型调用日志 | PostgreSQL | 随数据库备份 |

### 9.5 推荐迁移演练

不要等项目全部完成才迁移。建议在第一轮 MVP 完成后就做一次迁移演练：

1. Windows 本地导入 3 类测试数据：一个 Markdown、一个网页、一个代码目录。
2. 生成 embedding 并写入 Qdrant。
3. 生成一份建议报告。
4. 导出 PostgreSQL 数据。
5. 导出 Qdrant snapshot。
6. 导出 MinIO bucket 或 `data` 目录。
7. 在 Linux 服务器启动同一套 Compose。
8. 恢复 PostgreSQL、Qdrant、文件数据。
9. 在 Linux 上执行同样的检索问题。
10. 对比检索结果、引用来源、建议报告是否一致。

### 9.6 平滑迁移验收标准

只有满足下面条件，才算真正支持“本地完成后平滑迁移到 Linux”：

- Linux 上无需改代码，只改 `.env` 就能启动。
- PostgreSQL 数据可以完整恢复。
- Qdrant collection 可以完整恢复。
- 所有上传文件和解析产物可以访问。
- 同一个问题在迁移前后能检索到相同或接近的证据。
- 建议报告能打开，引用来源能追溯。
- Worker 能继续处理新导入任务。
- Web、API、Worker、Qdrant、PostgreSQL、Redis、MinIO 都有健康检查。

### 9.7 提前禁止的做法

这些做法会让后续迁移很痛苦，建议从一开始就避免：

- 不要在数据库里只存 `E:\xxx\yyy.pdf` 这种本机绝对路径。
- 不要把 Qdrant 数据直接 bind mount 到 Windows NTFS 目录。
- 不要把模型名称、API Key、端口写死在代码里。
- 不要让 API 请求同步处理大文件解析和视频转写。
- 不要把 Redis 当成唯一任务状态存储。
- 不要让不同 embedding 模型写入同一个 collection 却不记录版本。
- 不要只备份 PostgreSQL，忽略 Qdrant 和对象文件。
- 不要在没有迁移演练的情况下继续叠加复杂功能。

## 10. 当前阶段应该先做什么

当前应该做“阶段 0 + 阶段 1 + 阶段 2 的最小主链路”。

建议第一轮只验收这些能力：

1. 独立项目目录创建完成。
2. Docker Compose 能启动 API、Worker、Web、PostgreSQL、Redis、Qdrant。
3. Web 能登记知识源。
4. Worker 能处理文本文档、网页链接、代码目录。
5. 内容能切片并写入 Qdrant。
6. Web 能搜索知识库并展示引用来源。
7. 能生成一份基于证据的建议报告。

第一轮不要急着做完整图片和视频模型能力。图片和视频可以先做导入占位，第二轮再做 OCR、Whisper 和关键帧分析。

## 11. 下一阶段要做什么

完成第一轮后，下一阶段重点做：

1. 图片 OCR 和视觉描述。
2. 视频 ffmpeg 音频抽取。
3. faster-whisper 转写。
4. 关键帧抽取和描述。
5. 检索 rerank。
6. 报告导出。
7. 备份和迁移脚本。

## 12. 最小可交付版本定义

一个真正可用的 MVP 至少包含：

- 独立项目。
- 独立 Docker Compose。
- PostgreSQL 元数据。
- Qdrant 向量库。
- Redis 队列。
- 文档/网页/代码三类导入。
- embedding 和索引。
- 检索 API。
- 建议生成 API。
- Web 管理页面。
- README 启动说明。
- 迁移说明。

## 13. 任务完成后的判断标准

每个任务完成时都应该说明：

- 做了哪些文件。
- 实现了哪些接口。
- 使用了哪些技术。
- 如何启动。
- 如何使用。
- 验证命令是什么。
- 当前限制是什么。
- 下一步做什么。

后续开发完成后，需要固定输出：

```text
实现成果
实现效果
如何启动
如何使用
验证结果
当前限制
下一步任务
```

## 14. 对当前已有实现的处理建议

当前已经把知识库能力接入了 Java 重构 Agent 项目，这可以作为原型参考，但不建议作为最终结构。

建议下一步这样处理：

1. 保留当前实现作为参考样例。
2. 新建独立项目目录。
3. 按本文档重新搭建独立知识库项目。
4. 复用当前实现中的部分思路，例如：
   - source/document/chunk/advice_report 数据模型。
   - Qdrant payload 设计。
   - Worker 后台索引流程。
   - Web 导入、检索、建议页面设计。
5. 不直接复用当前项目的扫描任务、重构报告、Java 分析模块。

## 15. 推荐第一批开发任务清单

第一批任务建议按这个顺序执行：

| 顺序 | 任务 | 完成后效果 |
| --- | --- | --- |
| 1 | 创建独立项目骨架 | 有单独目录和 README |
| 2 | 配置 Docker Compose | PostgreSQL、Redis、Qdrant 能启动 |
| 3 | 搭建 FastAPI | API 服务可访问 |
| 4 | 搭建 Worker | 后台任务可运行 |
| 5 | 搭建 React Web | 页面可访问 |
| 6 | 建立数据库模型 | source/task/document/chunk/report 表可用 |
| 7 | 实现知识源登记 | Web 能添加来源 |
| 8 | 实现文档解析 | 文本类文档能生成 chunk |
| 9 | 实现 Qdrant 写入 | chunk 能写入向量库 |
| 10 | 实现检索 | 输入问题能返回证据 |
| 11 | 实现建议生成 | 能输出建议报告 |
| 12 | 写启动和使用文档 | 你可以独立启动和验收 |

