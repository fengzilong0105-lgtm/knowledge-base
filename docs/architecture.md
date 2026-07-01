# 架构概览

## 服务组成

| 服务 | 技术 | 默认端口 | 职责 |
| --- | --- | --- | --- |
| Web | React + Vite + Ant Design | 5173 | 知识源、任务、检索、报告、登录、项目管理、系统设置 |
| API | FastAPI + Uvicorn | 8000 | REST / SSE API、JWT 鉴权、检索编排、建议生成、任务入队 |
| Worker | Python + RQ | — | 异步解析、切片、向量化、写入 Qdrant |
| PostgreSQL | 16 | 5433（Docker）/ 5432（本机） | 用户、Workspace、Project、知识源、文档、任务、报告、审计 |
| Redis | 7 | 6380（Docker）/ 6379（本机） | RQ 任务队列 + 源级导入锁 |
| Qdrant | v1.12.5 | 6333 | 向量存储与相似检索 |

## 协作要点

| 场景 | 需要的服务 |
| --- | --- |
| 浏览 Dashboard、查健康状态 | 中间件 + API |
| 上传文件并完成索引 | 中间件 + API + **Worker** |
| 知识检索、生成建议报告 | 中间件 + API（不要求 Worker 同时运行） |
| 仅开 API、不开 Worker | 导入任务会一直处于 `pending`，向量库不会更新 |

## 数据流

### 导入

```text
用户上传 / 登记知识源
  → API 创建 source + ingestion_task，任务入队 Redis
  → Worker 拉取任务（源级锁 kb:ingestion:source:{id} 防重复导入）
  → Parser 解析 → Chunker 切片 → Embedder 向量化
  → 写入 PostgreSQL（document / chunk）+ Qdrant（向量 + payload）
  → 任务状态更新为 completed / failed
```

### 知识检索（`POST /search`）

```text
用户提问
  → API 问题向量化 → Qdrant 相似检索 + 关键词混合（RRF）→ Rerank → 去重聚合
  → 按 Project RBAC 注入过滤条件
  → 返回相关片段列表（不调用 LLM）
```

### 建议报告（Web 默认 `POST /advice/stream`）

```text
用户提问（/reports）
  → API 检索并重排证据（SSE event: evidence）
  → LLM 流式输出中文 Markdown 报告（SSE event: delta）
  → 解析结构化字段并落库（SSE event: done，含 report_id）
  → 报告详情页预览 / 导出 Markdown
```

同步接口 `POST /advice` 仍保留，一次性返回完整 JSON，供脚本或非流式场景使用。

#### 建议报告 SSE 事件

Web 管理端生成报告时使用 `POST /advice/stream`，响应类型为 `text/event-stream`：

| 事件 | 含义 |
| --- | --- |
| `status` | 阶段提示（`retrieving` / `generating`） |
| `evidence` | 检索到的证据列表（含 Rerank 标记） |
| `delta` | LLM 输出的 Markdown 片段（逐字推送） |
| `done` | 完整报告 JSON（含 `report_id`、结构化字段） |
| `error` | 错误信息 |

流式层仅推送正文 `content`：过滤推理模型 `thinking` 字段，并从 `# 知识库建议报告` 起截断，避免英文思考过程进入报告正文。

## 共享包

API 与 Worker 共同依赖 `packages/shared`（`kb-shared`），包含配置、Embedding、Rerank、向量库、LLM 流式调用、OCR/Vision、混合检索、去重、源级锁等核心逻辑。

## 认证与权限

团队化能力（JWT 登录、Workspace / Project RBAC、审计）详见 [phase-8-auth-design.md](./phase-8-auth-design.md)。

## 相关文档

| 文档 | 说明 |
| --- | --- |
| [README.md](../README.md) | 功能概览、快速开始、API 速查 |
| [tech-stack.md](./tech-stack.md) | 完整技术栈与版本约束 |
| [phase-8-auth-design.md](./phase-8-auth-design.md) | JWT / RBAC 详细设计 |
| [local-runtime-inventory.md](./local-runtime-inventory.md) | 本机安装路径与端口 |
