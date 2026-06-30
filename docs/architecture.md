# 架构概览

## 服务组成

| 服务 | 技术 | 端口 | 职责 |
| --- | --- | --- | --- |
| Web | React + Vite + Ant Design | 5173 | 管理界面 |
| API | FastAPI | 8000 | REST API、任务创建 |
| Worker | Python + RQ | — | 异步解析、向量化 |
| PostgreSQL | — | 5432 | 元数据存储 |
| Redis | — | 6379 | 任务队列 |
| Qdrant | — | 6333 | 向量检索 |

## 数据流 (目标)

```text
用户导入知识源
  -> API 创建 source 和 ingestion_task
  -> Worker 拉取任务
  -> Parser 解析 -> Chunker 切片 -> Embedder 向量化
  -> Qdrant 写入向量 + PostgreSQL 保存元数据
  -> 用户检索或生成建议
```

## 阶段 8（设计中）

团队化能力（登录、项目隔离、RBAC、审计）详见 [phase-8-auth-design.md](./phase-8-auth-design.md)。

## 阶段 0 已实现

- 项目骨架与目录规划
- API `/health` 健康检查（含 Redis / Qdrant 探测）
- Worker RQ 轮询骨架
- Web 暗色风格 Dashboard 展示服务状态
- Docker Compose 编排
- 共享配置 `packages/shared/kb_shared/config.py`
