# 阶段 8：团队化能力 — 认证与权限设计

> **文档用途**：阶段 8 的技术设计说明（认证、项目隔离、RBAC、检索强制过滤、迁移与实施顺序）。  
> **状态**：设计稿（未实现）  
> **最后更新**：2026-06-28  
> **前置阶段**：阶段 6 完成（检索 / 建议 / 混合检索已上线）  
> **关联文档**：[architecture.md](./architecture.md)、[tech-stack.md](./tech-stack.md)、[项目实施文档](../local-multimodal-knowledge-base-project.md)

---

## 1. 背景与目标

### 1.1 现状

当前系统按**单用户本地工具**设计：

- 无登录；所有 REST 接口匿名可访问。
- `knowledge_source`、`advice_report` 等表无 `user_id` / `project_id`。
- 检索过滤（`SearchFilters`）由客户端传入，**服务端不校验**用户是否有权访问对应 `source_id`。
- Qdrant payload 中的 `project` 为展示用字符串（来源 `source.config.project` 或 `source.title`），**不是 ACL**。

### 1.2 阶段 8 目标

从个人本地工具升级为**团队可用平台**：

| 能力 | 说明 |
| --- | --- |
| 用户登录 | 身份识别，支持内网账号；预留 OIDC |
| 项目隔离 | 不同项目/团队的知识互不可见（除非授权） |
| 权限控制 | 不同**用户等级（角色）**可见数据范围、可操作动作不同 |
| 审计日志 | 高风险操作可追溯 |
| 兼容迁移 | 现有单用户数据可无损迁入默认工作空间 |

### 1.3 设计原则

1. **服务端强制**：权限在 API 层统一校验，不依赖 Web 隐藏按钮。
2. **检索一致**：向量检索、关键词混合检索、建议报告证据、`/media` 预览共用同一套策略。
3. **项目为边界**：以 `Project` 作为数据隔离主键；不为单个 chunk 维护 ACL（降低复杂度）。
4. **渐进启用**：`AUTH_ENABLED=false` 时保持现有单用户行为，便于本地开发。
5. **PostgreSQL 为准**：权限归属存 PG；Qdrant payload 仅保存检索过滤所需的冗余字段。

---

## 2. 核心概念

### 2.1 资源层级

```text
Workspace（工作空间 / 租户）
  └── Project（项目空间）
        └── KnowledgeSource（知识源）
              └── Document
                    └── Chunk  ──► Qdrant point（payload 含 project_id）
```

- **Workspace**：团队/组织边界。小团队可只用一个默认 Workspace。
- **Project**：知识隔离与权限授予的主单位。用户「能查到什么」由 Project 成员关系决定。
- **KnowledgeSource**：归属唯一 Project；导入、检索、报告均间接依赖 Project 权限。

### 2.2 两层权限模型

| 层次 | 含义 | 示例 |
| --- | --- | --- |
| **组织层** | 用户在 Workspace 内的身份 | `owner`、`admin`、`member`、`guest` |
| **项目层** | 用户在某个 Project 内的等级（角色） | `project_owner`、`project_admin`、`editor`、`viewer` |

**用户等级**在本设计中等于 **Project 内 RBAC 角色**。角色决定：

- 能否看到哪些 Project / Source；
- 能否导入、删除、检索、生成/查看报告；
- 能否管理项目成员（仅 `project_owner` 及以上）。

### 2.3 可选扩展：数据密级（第二迭代）

同一 Project 内，可按敏感程度进一步限制 **viewer** 可见范围：

| 密级 | 典型内容 |
| --- | --- |
| `public` | 可对外参考的文档 |
| `internal` | 团队内部 |
| `confidential` | 受限资料 |

MVP（8.1–8.2）**不实现密级**；表结构预留 `sensitivity` 字段，8.2 后期可启用。

---

## 3. 角色与权限矩阵

### 3.1 Workspace 角色

| 角色 | 创建/删除 Project | 管理 Workspace 成员 | 查看全部 Project | 修改 LLM/系统设置 |
| --- | --- | --- | --- | --- |
| `owner` | ✅ | ✅ | ✅ | ✅ |
| `admin` | ✅ | ✅ | ✅ | ✅ |
| `member` | ❌ | ❌ | 仅被授权 Project | ❌ |
| `guest` | ❌ | ❌ | 仅被邀请 Project（通常只读） | ❌ |

### 3.2 Project 角色（决定「查到什么数据」）

| 等级 | 读 Source/Chunk | 检索 / 建议 | 导入/索引 | 删 Source | 报告：查看 | 报告：生成 | 管理项目成员 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `project_owner` | ✅ 项目内全部 | ✅ | ✅ | ✅ | ✅ 项目内全部 | ✅ | ✅ |
| `project_admin` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `editor` | ✅ | ✅ | ✅ | ❌ | ✅ 自己的 + `project` 可见 | ✅ | ❌ |
| `viewer` | ✅ | ✅ | ❌ | ❌ | ✅ 自己的 + `project` 可见 | ❌ | ❌ |

说明：

- **检索与建议**：至少需 Project `viewer`；返回的 evidence **不得超出**用户可读 Source 集合。
- **报告可见性**见 [§6.4](#64-advice_report建议报告)。
- Workspace `owner`/`admin` 对下属所有 Project 拥有等价于 `project_owner` 的权限（可配置是否启用「超级管理员只读审计」模式，默认启用完整权限）。

### 3.3 权限动作枚举（实现用）

```text
read          查看资源、检索、预览媒体
write         创建/上传 Source、创建导入任务
delete        删除 Source、Document、报告
manage_members  项目成员与角色
manage_workspace  Workspace 级管理
admin_settings   LLM / Vision 等系统设置
```

---

## 4. 认证设计

### 4.1 MVP：本地账号 + JWT

| 项 | 方案 |
| --- | --- |
| 注册/登录 | 邮箱 + 密码（bcrypt/argon2） |
| 会话 | Access Token（JWT，15–60 min）+ Refresh Token（7–30 天，存 PG 或 Redis） |
| 传递 | `Authorization: Bearer <access_token>` |
| FastAPI | `Depends(get_current_user)` → `Depends(get_access_context)` |

**JWT Claims 建议**：

```json
{
  "sub": "<user_id>",
  "wid": "<workspace_id>",
  "email": "user@example.com",
  "exp": 1234567890
}
```

Project 角色**不写入 JWT**（避免 token 过大、权限变更滞后），每次请求从 PG 加载并缓存（请求级或短 TTL Redis）。

### 4.2 扩展：OIDC（8.1+）

| 项 | 方案 |
| --- | --- |
| 协议 | OpenID Connect（Authorization Code + PKCE） |
| IdP | Authentik、Keycloak、企业微信、Azure AD 等 |
| 用户映射 | `external_sub` + `identity_provider` 唯一键；首次登录可自动创建 User |

### 4.3 开发/单机模式

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `AUTH_ENABLED` | `false` | `false` 时不校验 JWT，注入「系统默认用户」 |
| `AUTH_DEFAULT_USER_ID` | `1` | 单用户模式下的虚拟用户 |
| `AUTH_DEFAULT_WORKSPACE_ID` | `1` | 单用户模式下的默认 Workspace |

本地开发可继续 `AUTH_ENABLED=false`；集成测试环境设 `true`。

---

## 5. 数据模型

### 5.1 ER 关系（新增表）

```text
┌─────────────┐       ┌──────────────────┐       ┌─────────────┐
│  workspace  │──1:N──│ workspace_member │──N:1──│    user     │
└──────┬──────┘       └──────────────────┘       └──────┬──────┘
       │                                                 │
       │ 1:N                                             │
       ▼                                                 │
┌─────────────┐       ┌──────────────────┐               │
│   project   │──1:N──│ project_member   │───────────────┘
└──────┬──────┘       └──────────────────┘
       │
       │ 1:N
       ▼
┌─────────────────┐     ┌──────────────┐     ┌─────────────┐
│ knowledge_source│──1:N│   document   │──1:N│    chunk    │
└─────────────────┘     └──────────────┘     └─────────────┘
```

### 5.2 表结构草案

#### `user`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | serial PK | |
| `email` | varchar(320) unique | 登录名 |
| `display_name` | varchar(128) | 展示名 |
| `password_hash` | varchar | 本地登录；OIDC 用户可为空 |
| `identity_provider` | varchar(32) | `local` / `oidc` |
| `external_sub` | varchar | OIDC subject |
| `status` | varchar(16) | `active` / `disabled` |
| `created_at` | timestamptz | |

#### `workspace`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | serial PK | |
| `name` | varchar(128) | |
| `slug` | varchar(64) unique | URL 友好标识 |
| `created_at` | timestamptz | |

#### `workspace_member`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `workspace_id` | FK → workspace | |
| `user_id` | FK → user | |
| `role` | varchar(32) | `owner` / `admin` / `member` / `guest` |
| PK | (workspace_id, user_id) | |

#### `project`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | serial PK | |
| `workspace_id` | FK → workspace | |
| `name` | varchar(128) | |
| `slug` | varchar(64) | workspace 内唯一 |
| `description` | text | 可选 |
| `created_at` | timestamptz | |

唯一约束：`(workspace_id, slug)`。

#### `project_member`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `project_id` | FK → project | |
| `user_id` | FK → user | |
| `role` | varchar(32) | `project_owner` / `project_admin` / `editor` / `viewer` |
| PK | (project_id, user_id) | |

#### 现有表变更

**`knowledge_source`**（新增）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `project_id` | FK → project, NOT NULL, index | 归属项目 |
| `created_by_user_id` | FK → user, nullable | 创建者 |
| `sensitivity` | varchar(16) | 默认 `public`；密级功能后续启用 |

**`document`**（新增，可选冗余）

| 字段 | 说明 |
| --- | --- |
| `project_id` | 冗余，便于 SQL 过滤（与 source 同步） |

**`ingestion_task`**（新增）

| 字段 | 说明 |
| --- | --- |
| `created_by_user_id` | 触发导入的用户 |

**`advice_report`**（新增）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `project_id` | FK → project | 报告所属项目（由检索上下文或显式指定） |
| `created_by_user_id` | FK → user | |
| `visibility` | varchar(16) | `private` / `project` / `workspace` |

**`audit_log`**（新增）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | bigserial PK | |
| `workspace_id` | FK | |
| `actor_user_id` | FK → user, nullable | 系统任务可为空 |
| `action` | varchar(64) | 如 `source.create`、`report.delete` |
| `resource_type` | varchar(32) | `source` / `project` / `report` / `settings` |
| `resource_id` | varchar(64) | |
| `detail` | jsonb | 变更摘要 |
| `ip_address` | varchar(45) | |
| `created_at` | timestamptz | |

索引：`(workspace_id, created_at desc)`、`(actor_user_id, created_at desc)`。

#### `refresh_token`（可选）

| 字段 | 说明 |
| --- | --- |
| `user_id`、`token_hash`、`expires_at`、`revoked_at` | Refresh Token 轮换与吊销 |

### 5.3 Alembic 迁移规划

| 版本 | 内容 | 状态 |
| --- | --- | --- |
| `002_auth_core` | user、workspace、project、*_member、refresh_token | ✅ 已实现 |
| `003_seed_default_org` | 默认 workspace `default` + project `personal` | ✅ 已实现 |
| `004_auth_resources` | 现有业务表加 FK + 默认数据回填 | ✅ 已实现 |
| `004_audit_log` | audit_log 表 | ✅ 已实现 |
| `005_qdrant_reindex` | 非 SQL：脚本为 payload 补 `project_id` |

---

## 6. 权限引擎：PolicyService

### 6.1 AccessContext

每次已认证请求构建：

```python
@dataclass
class AccessContext:
    user_id: int
    workspace_id: int
    workspace_role: str
    project_roles: dict[int, str]   # project_id -> project role
    is_auth_bypass: bool              # AUTH_ENABLED=false 时为 True
```

### 6.2 核心 API（`apps/api/app/services/policy.py`）

```python
def list_readable_project_ids(ctx: AccessContext) -> set[int]: ...
def list_writable_project_ids(ctx: AccessContext) -> set[int]: ...
def allowed_source_ids(ctx: AccessContext, *, permission: str) -> set[int]: ...

def enforce_project_read(ctx, project_id: int) -> None: ...
def enforce_project_write(ctx, project_id: int) -> None: ...
def enforce_source_read(ctx, source_id: int) -> None: ...
def enforce_source_write(ctx, source_id: int) -> None: ...

def apply_search_policy(
    ctx: AccessContext,
    filters: SearchFilters,
) -> SearchFilters:
    """
    1. 计算 allowed_source_ids(read)
    2. 若 filters.source_id / source_ids 与 allowed 求交为空 → 返回空结果（或 403）
    3. 若客户端未指定 source，注入 source_ids = allowed（或 project_ids）
    4. 忽略客户端传入的非法 project 字符串，改用 project_ids
    """
```

**规则**：客户端 filter 只能**缩小**可见范围，不能**扩大**。

### 6.3 检索链路（强制点）

```text
HTTP Request + JWT
    → get_access_context()
    → apply_search_policy(ctx, user_filters)
    → retrieve_evidence()
         ├─ Qdrant: build_qdrant_filter() 含 project_id / source_ids
         └─ keyword_search_chunks(): SQL WHERE source.project_id IN (...)
    → 返回 hits
```

涉及文件（需改造）：

| 文件 | 改造 |
| --- | --- |
| `app/services/retrieval.py` | 入口注入 `AccessContext` |
| `app/services/keyword_search.py` | SQL 增加 project/source 权限 JOIN |
| `packages/shared/kb_shared/search_filters.py` | 增加 `project_ids: list[int]` |
| `packages/shared/kb_shared/search_payload.py` | payload 写入 `project_id` |
| `packages/shared/kb_shared/vectorstore.py` | payload 索引 `project_id` |

### 6.4 `advice_report`（建议报告）

**创建**：从检索上下文继承 `project_id`；`created_by_user_id = ctx.user_id`；默认 `visibility = private`。

**列表/详情过滤**：

| visibility | 可见条件 |
| --- | --- |
| `private` | `created_by_user_id = 当前用户` 或 Project `project_admin+` |
| `project` | 对 `project_id` 有 read 权限的成员 |
| `workspace` | Workspace `admin+`（可选，MVP 可不暴露 UI） |

### 6.5 `/media` 预览

解析 `path` → 定位 `KnowledgeSource` / 存储 key → `enforce_source_read()`。禁止通过猜测路径越权访问其他 Project 文件。

### 6.6 Worker

Worker **不解析 JWT**。导入任务在创建时已绑定 `source_id`；Worker 信任 PostgreSQL 中的任务记录。  
安全边界：**仅 API 可创建任务**，且创建时已做 `enforce_source_write`。

**多 Worker（8.4）**：

- 每个进程使用唯一名称（`kb-worker-<host>-<pid>` 或 `--name` / `WORKER_NAME`）。
- 多个 Worker 监听同一 RQ 队列（`RQ_QUEUE_NAME`，默认 `default`），RQ 保证每个 job 只被一个 Worker 消费。
- **源级 Redis 锁**（`kb:ingestion:source:{id}`）：同一知识源不会并行导入；不同知识源可并行。
- 可观测性：`GET /health` → `queue.workers_registered`、`queue.pending_jobs`。
- 启动脚本：`scripts/start-workers.ps1` / `scripts/start-workers.sh`。

---

## 7. Qdrant Payload 变更

### 7.1 新增字段

| 字段 | 类型 | 用途 |
| --- | --- | --- |
| `workspace_id` | integer | 多 Workspace 时过滤（单 Workspace 可省略检索条件） |
| `project_id` | integer | **权限过滤主字段** |

保留现有 `project`（string）仅作展示，**权限不以 string 为准**。

### 7.2 索引

在 `PAYLOAD_INDEX_FIELDS` 增加：

```python
("project_id", PayloadSchemaType.INTEGER),
("workspace_id", PayloadSchemaType.INTEGER),  # 可选
```

### 7.3 重建策略

| 方式 | 适用 |
| --- | --- |
| 在线脚本 | 遍历 PG `chunk` + `source`，`set_payload` 更新 Qdrant |
| 全量 reindex | 从 PG 重放 embedding 写入（模型不变时可用脚本跳过 re-embed） |

迁移脚本：`scripts/backfill-qdrant-project-id.py`（✅ 已实现）。

---

## 8. API 变更清单

### 8.1 新增路由（`apps/api/app/api/routes/auth.py`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/auth/register` | 注册（可配置是否开放） |
| POST | `/auth/login` | 登录，返回 access + refresh |
| POST | `/auth/refresh` | 刷新 access token |
| POST | `/auth/logout` | 吊销 refresh token |
| GET | `/auth/me` | 当前用户信息与 Workspace/Project 列表 |

### 8.2 新增路由（`routes/workspaces.py` / `routes/projects.py`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/workspaces/current` | 当前 Workspace |
| GET/POST | `/projects` | 列表 / 创建 |
| GET/PATCH/DELETE | `/projects/{id}` | 详情 / 更新 / 删除 |
| GET/POST/DELETE | `/projects/{id}/members` | 成员管理 |

### 8.3 现有路由改造

| 路由 | 改造 |
| --- | --- |
| `POST /sources` | 必填 `project_id`；`enforce_project_write` |
| `GET /sources` | 仅返回可读 Project 下的 Source |
| `POST /sources/upload*` | 同上 |
| `POST /tasks` | 校验 Source write |
| `GET /tasks` | 按可读 Source / Project 过滤 |
| `POST /search` | `apply_search_policy` |
| `GET /search/options` | 下拉选项仅含可读 Project/Source |
| `POST /advice` | 检索强制策略 + 写入 `project_id` / `created_by` |
| `GET /advice` | 按报告可见性过滤 |
| `PUT /settings/llm` | 需 `admin_settings` 权限 |
| `GET /media` | `enforce_source_read` |

未认证且 `AUTH_ENABLED=true` 时，除 `/health`、`/auth/*` 外返回 `401`。

---

## 9. Web 改造要点

| 模块 | 改造 |
| --- | --- |
| 登录页 | `/login`；Token 存 memory + httpOnly cookie（refresh）或 localStorage（MVP 可简化） |
| API Client | 自动附加 `Authorization`；401 跳转登录 |
| 布局 | 顶栏：当前用户、Project 切换器 |
| 知识源 | 创建时选择 Project；列表按当前 Project 过滤 |
| 检索 | 过滤选项来自 `/search/options`（已权限裁剪） |
| 报告 | 展示创建者；管理员可见项目内全部 |
| 设置 | 仅 admin 可见「系统设置」 |
| 成员管理 | Project 详情页（`project_owner+`） |

---

## 10. 审计日志

### 10.1 必记事件（MVP）

| action | 说明 |
| --- | --- |
| `auth.login` / `auth.logout` | 登录登出 |
| `project.create` / `project.delete` | 项目生命周期 |
| `project.member.add` / `project.member.remove` | 成员变更 |
| `source.create` / `source.delete` | 知识源 |
| `task.create` | 导入任务 |
| `report.create` / `report.delete` | 建议报告 |
| `settings.llm.update` / `settings.vision.update` | 系统设置 |

### 10.2 写入方式

API Service 层在业务成功后调用 `audit.log(ctx, action, resource, detail=...)`，异步写入 PG（或同事务）。

---

## 11. 数据迁移（单用户 → 多用户）

### 11.1 步骤

1. 执行 `002` / `003` 迁移，新增表与 FK（`project_id` 先 nullable）。
2. 插入种子数据：
   - `workspace`: `{ id: 1, name: "Default", slug: "default" }`
   - `project`: `{ id: 1, workspace_id: 1, name: "Personal", slug: "personal" }`
3. 将所有现有 `knowledge_source.project_id` 设为 `1`。
4. 运行 Qdrant payload 回填脚本。
5. 将 `project_id` 改为 NOT NULL。
6. 首个注册用户设为 `workspace.owner` + `project.project_owner`；或预置管理员账号。

### 11.2 兼容模式

`AUTH_ENABLED=false`：

- 自动注入 `AccessContext(user_id=1, workspace_id=1, ...)`。
- 所有 Project 可读可写（与当前行为一致）。

---

## 12. 配置项汇总

```env
# 阶段 8 — 认证与权限
AUTH_ENABLED=false
AUTH_DEFAULT_USER_ID=1
AUTH_DEFAULT_WORKSPACE_ID=1

JWT_SECRET=change-me-in-production
JWT_ACCESS_EXPIRE_MINUTES=60
JWT_REFRESH_EXPIRE_DAYS=14

AUTH_ALLOW_REGISTRATION=true

# OIDC（可选，后续）
OIDC_ENABLED=false
OIDC_ISSUER_URL=
OIDC_CLIENT_ID=
OIDC_CLIENT_SECRET=
```

---

## 13. 实施顺序

与 [项目实施文档 § 阶段 8](../local-multimodal-knowledge-base-project.md) 对齐：

| 步骤 | 任务 ID | 交付物 | 完成标准 |
| --- | --- | --- | --- |
| 1 | 8.1a | 用户表 + JWT 登录 + `/auth/*` | 可登录获取 token | ✅ 已实现 |
| 2 | 8.1b | Workspace / Project / Member 表 + CRUD | 可创建项目、邀请成员 | ✅ 已实现 |
| 3 | 8.2a | 业务表 `project_id` + Source CRUD 过滤 | 用户 A 看不到用户 B 的 Source | ✅ 已实现 |
| 4 | 8.2b | `PolicyService` + search/advice/media 强制 | 篡改 `source_id` 无法越权检索 | ✅ 已实现 |
| 5 | 8.2c | Qdrant `project_id` 回填 + 索引 | 向量检索与 SQL 结果一致 | ✅ 已实现 |
| 6 | 8.3 | `audit_log` + 关键操作埋点 | 管理员可查询审计记录 | ✅ 已实现 |
| 7 | 8.5 | Web 登录、Project 切换、成员 UI | 端到端团队使用 | ✅ 已实现 |
| 8 | 8.4 | 多 Worker 并行 | 与权限正交，可并行开发 | ✅ 已实现 |
| 9 | 8.6 | 定时同步 | 依赖 Source 归属 Project |
| — | 扩展 | `sensitivity` 密级 | 按需排期 |

建议 **8.2b 完成前不要上线 `AUTH_ENABLED=true` 的生产环境**。

---

## 14. 明确不做（首版）

| 项 | 原因 |
| --- | --- |
| 单 chunk ACL | 维护成本过高 |
| 仅前端隐藏按钮 | 安全无效 |
| 权限仅存 Redis | 必须以 PostgreSQL 为权威 |
| 多租户计费等级 | 与 RBAC 正交，后续单独设计 |
| 细粒度字段级权限 | 超出知识库场景需求 |

---

## 15. 风险与对策

| 风险 | 对策 |
| --- | --- |
| 漏改某 API 导致越权 | 统一 `PolicyService`；集成测试覆盖 search/advice/media |
| JWT 中缓存角色导致权限滞后 | 角色存 PG，请求级加载 |
| Qdrant payload 与 PG 不一致 | 迁移脚本 + 导入流水线写入双写 `project_id` |
| 本地开发负担 | `AUTH_ENABLED=false` 默认关闭 |
| OIDC 与本地账号并存 | `user.identity_provider` 区分；统一 `AccessContext` |

---

## 16. 测试计划（摘要）

| 类型 | 用例 |
| --- | --- |
| 单元 | `PolicyService.apply_search_policy` 交集/空集/越权 |
| 集成 | 用户 A 无法 `GET /sources/{id}` 用户 B 的资源 |
| 集成 | `POST /search` body 指定他人 `source_id` 返回空或 403 |
| 集成 | viewer 无法 `POST /tasks`；editor 可以 |
| 集成 | `/media?path=` 跨 project 路径 403 |
| 迁移 | 旧数据回填后检索结果与迁移前一致（default project） |

---

## 17. 文档与代码变更跟踪

实现阶段 8 时需同步更新：

- [ ] `docs/tech-stack.md` — 认证库（如 PyJWT、passlib）、新路由、新表
- [ ] `docs/architecture.md` — 服务图增加 Auth / Policy 层
- [ ] `README.md` — 登录说明、`AUTH_ENABLED` 配置
- [ ] `.env.example` — 阶段 8 配置项
- [ ] `local-multimodal-knowledge-base-project.md` — 阶段 8 任务状态

---

## 18. 开放问题（实现前确认）

1. **单 Workspace 是否足够**：MVP 是否固定 `workspace_id=1`，UI 不暴露 Workspace 切换？
2. **注册策略**：内网是否关闭公开注册，仅 admin 邀请？
3. **报告默认可见性**：`private` 还是 `project`？
4. **Workspace admin 是否默认可见所有 Project 内容**：建议默认是，便于运维。
5. **Refresh Token 存 PG 还是 Redis**：小团队 PG 足够；高并发可选 Redis。

---

*本文档为阶段 8 设计基线；实现过程中若 API 路径或表名有调整，以 Alembic 迁移与 OpenAPI 为准，并回写本节。*
