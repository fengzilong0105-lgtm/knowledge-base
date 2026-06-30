# 本地运行环境清单模板

> 复制本文件为 `docs/local-runtime-inventory.md` 后填写。不要在文档中写真实密码、API Key。

## 1. 基本信息

| 项 | 内容 |
| --- | --- |
| 项目名称 | local-knowledge-base |
| 记录日期 |  |
| 记录人 |  |
| 当前机器 | Windows / Linux |
| 操作系统版本 |  |
| 项目目录 |  |
| Compose 文件 |  |
| `.env` 文件 |  |

## 2. Docker

| 项 | 内容 |
| --- | --- |
| Docker 版本 |  |
| Docker Compose 版本 |  |
| Docker 安装方式 | Docker Desktop / Docker Engine |
| Docker 数据目录 |  |
| 查看命令 | `docker version` / `docker compose version` |

### Docker Volumes

| Volume 名称 | 用途 | 查看命令 |
| --- | --- | --- |
|  |  | `docker volume inspect <name>` |

## 3. PostgreSQL

| 项 | 内容 |
| --- | --- |
| 镜像/版本 |  |
| 容器名 |  |
| 端口 | 5432 |
| 数据库名 |  |
| 用户名 |  |
| 数据 volume |  |
| 连接字符串位置 | `.env` 的 `DATABASE_URL` |
| 查看命令 | `docker compose exec postgres psql -U <user> -d <db>` |

### PostgreSQL 表清单

| 表名 | 用途 | 查看示例 |
| --- | --- | --- |
| knowledge_source | 知识源 | `SELECT * FROM knowledge_source LIMIT 10;` |
| ingestion_task | 导入任务 | `SELECT * FROM ingestion_task LIMIT 10;` |
| document | 文档 | `SELECT * FROM document LIMIT 10;` |
| chunk | 切片 | `SELECT * FROM chunk LIMIT 10;` |
| advice_report | 建议报告 | `SELECT * FROM advice_report LIMIT 10;` |

## 4. Redis

| 项 | 内容 |
| --- | --- |
| 镜像/版本 |  |
| 容器名 |  |
| 端口 | 6379 |
| 数据库编号 | 0 |
| 用途 | 任务队列 / 缓存 |
| 查看命令 | `docker compose exec redis redis-cli` |

## 5. Qdrant

| 项 | 内容 |
| --- | --- |
| 镜像/版本 |  |
| 容器名 |  |
| HTTP 端口 | 6333 |
| gRPC 端口 | 6334 |
| 数据 volume |  |
| Web UI | `http://localhost:6333/dashboard` |
| 查看 collections | `curl http://localhost:6333/collections` |

### Qdrant Collections

| Collection | 向量维度 | Distance | Embedding 模型 | 用途 |
| --- | --- | --- | --- | --- |
| local_knowledge |  | Cosine |  | 知识库 chunk |

## 6. MinIO / 文件存储

| 项 | 内容 |
| --- | --- |
| 是否使用 MinIO | 是 / 否 |
| 镜像/版本 |  |
| API 端口 | 9000 |
| Console 端口 | 9001 |
| Console 地址 | `http://localhost:9001` |
| Bucket | knowledge-base |
| 数据 volume |  |
| 本地存储路径 |  |

### Bucket / 目录结构

| 路径 | 用途 |
| --- | --- |
| uploads/ | 原始上传文件 |
| parsed/ | 解析产物 |
| thumbnails/ | 图片/视频缩略图 |
| transcripts/ | 视频转写 |
| exports/ | 导出报告 |

## 7. Python

| 项 | 内容 |
| --- | --- |
| Python 版本 |  |
| Python 安装位置 |  |
| 虚拟环境路径 |  |
| 包管理 | pip / uv / poetry |
| 依赖文件 |  |
| 查看命令 | `python --version` / `pip freeze` |

### 关键 Python 依赖

| 包 | 版本 | 用途 |
| --- | --- | --- |
| fastapi |  | API 服务 |
| pydantic |  | schema/config |
| sqlalchemy |  | 数据库 ORM |
| alembic |  | 数据库迁移 |
| qdrant-client |  | Qdrant 客户端 |
| redis |  | Redis 客户端 |
| rq / celery |  | 任务队列 |
| docling / unstructured |  | 文档解析 |
| playwright |  | 网页抓取 |
| faster-whisper |  | 视频转写 |
| paddleocr / pytesseract |  | OCR |

## 8. Node.js / Web

| 项 | 内容 |
| --- | --- |
| Node 版本 |  |
| npm/pnpm 版本 |  |
| Node 安装位置 |  |
| Web 目录 |  |
| 构建命令 | `npm run build` |
| 启动命令 | `npm run dev` |

## 9. FFmpeg

| 项 | 内容 |
| --- | --- |
| FFmpeg 版本 |  |
| 安装位置 |  |
| 查看命令 | `ffmpeg -version` |
| 用途 | 视频抽音频、关键帧 |

## 10. 模型与 AI 服务

### LLM

| 项 | 内容 |
| --- | --- |
| LLM_PROVIDER |  |
| LLM_MODEL |  |
| LLM_API_BASE |  |
| 是否本地模型 | 是 / 否 |
| 本地模型路径 |  |
| 查看方式 |  |

### Embedding

| 项 | 内容 |
| --- | --- |
| EMBEDDING_PROVIDER |  |
| EMBEDDING_MODEL |  |
| 向量维度 |  |
| 模型版本 |  |
| 缓存路径 |  |
| 是否需要重建索引 |  |

### Rerank / OCR / Whisper

| 类型 | 模型 | 版本 | 路径/供应商 | 查看方式 |
| --- | --- | --- | --- | --- |
| Rerank |  |  |  |  |
| OCR |  |  |  |  |
| Whisper |  |  |  |  |

## 11. 环境变量

| 变量 | 当前值说明 | 是否敏感 |
| --- | --- | --- |
| APP_ENV |  | 否 |
| DATABASE_URL | 只记录连接目标，不记录密码 | 是 |
| REDIS_URL |  | 否 |
| QDRANT_URL |  | 否 |
| QDRANT_COLLECTION |  | 否 |
| STORAGE_BACKEND |  | 否 |
| MINIO_ENDPOINT |  | 否 |
| MINIO_BUCKET |  | 否 |
| LLM_PROVIDER |  | 否 |
| LLM_MODEL |  | 否 |
| LLM_API_KEY | 不写真实值 | 是 |
| EMBEDDING_PROVIDER |  | 否 |
| EMBEDDING_MODEL |  | 否 |
| OPENAI_API_KEY / 国内模型 Key | 不写真实值 | 是 |

## 12. 验证命令

| 验证项 | 命令 | 期望结果 |
| --- | --- | --- |
| API 健康检查 | `curl http://localhost:8000/health` | 返回 ok |
| Web 页面 | 打开 `http://localhost:5173` | 页面可访问 |
| PostgreSQL | `docker compose exec postgres psql -U <user> -d <db> -c "\\dt"` | 能看到表 |
| Redis | `docker compose exec redis redis-cli PING` | 返回 PONG |
| Qdrant | `curl http://localhost:6333/collections` | 返回 collections |
| MinIO | 打开 `http://localhost:9001` | 控制台可访问 |
| 前端构建 | `npm run build` | 构建成功 |
| Worker | 查看 Worker 日志 | 能领取任务 |

## 13. 备份与恢复记录

| 数据 | 备份方式 | 备份位置 | 恢复方式 |
| --- | --- | --- | --- |
| PostgreSQL | `pg_dump` |  | `pg_restore` |
| Qdrant | snapshot |  | restore snapshot |
| MinIO / data | bucket mirror / 文件归档 |  | 复制恢复 |
| `.env` | 手动备份，不含密钥明文 |  | 手动恢复 |

