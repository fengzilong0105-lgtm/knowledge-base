import { AuditOutlined, ReloadOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  InputNumber,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useState } from "react";
import { fetchAuditLogs, type AuditLogItem } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { formatDateTime } from "../utils/format";

const { Title, Text, Paragraph } = Typography;

const PAGE_SIZE = 50;

const AUDIT_ACTION_OPTIONS = [
  { value: "auth.login", label: "登录" },
  { value: "auth.logout", label: "登出" },
  { value: "project.create", label: "创建项目" },
  { value: "project.delete", label: "删除项目" },
  { value: "project.member.add", label: "添加项目成员" },
  { value: "project.member.remove", label: "移除项目成员" },
  { value: "source.create", label: "创建知识源" },
  { value: "source.delete", label: "删除知识源" },
  { value: "task.create", label: "创建导入任务" },
  { value: "report.create", label: "创建报告" },
  { value: "report.delete", label: "删除报告" },
  { value: "settings.llm.update", label: "更新 LLM 设置" },
  { value: "settings.vision.update", label: "更新 Vision 设置" },
];

const AUDIT_ACTION_LABELS = Object.fromEntries(
  AUDIT_ACTION_OPTIONS.map((item) => [item.value, item.label]),
);

const AUDIT_RESOURCE_TYPE_OPTIONS = [
  { value: "auth", label: "认证" },
  { value: "project", label: "项目" },
  { value: "source", label: "知识源" },
  { value: "task", label: "任务" },
  { value: "report", label: "报告" },
  { value: "settings", label: "系统设置" },
];

const AUDIT_RESOURCE_TYPE_LABELS = Object.fromEntries(
  AUDIT_RESOURCE_TYPE_OPTIONS.map((item) => [item.value, item.label]),
);

const RESOURCE_TYPE_COLORS: Record<string, string> = {
  auth: "blue",
  project: "purple",
  source: "cyan",
  task: "orange",
  report: "green",
  settings: "gold",
};

function formatDetail(detail: Record<string, unknown>): string {
  if (!detail || Object.keys(detail).length === 0) return "-";
  try {
    return JSON.stringify(detail, null, 2);
  } catch {
    return String(detail);
  }
}

export default function AuditLogsPage() {
  const { isWorkspaceAdmin, loading: authLoading } = useAuth();
  const [items, setItems] = useState<AuditLogItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [actionFilter, setActionFilter] = useState<string | undefined>();
  const [resourceTypeFilter, setResourceTypeFilter] = useState<string | undefined>();
  const [actorUserIdFilter, setActorUserIdFilter] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchAuditLogs({
        skip: (page - 1) * PAGE_SIZE,
        limit: PAGE_SIZE,
        action: actionFilter,
        resource_type: resourceTypeFilter,
        actor_user_id: actorUserIdFilter ?? undefined,
      });
      setItems(data.items);
      setTotal(data.total);
    } catch (err) {
      message.error(err instanceof Error ? err.message : "加载审计日志失败");
    } finally {
      setLoading(false);
    }
  }, [actionFilter, actorUserIdFilter, page, resourceTypeFilter]);

  useEffect(() => {
    if (!isWorkspaceAdmin) return;
    void load();
  }, [isWorkspaceAdmin, load]);

  const handleFilterChange = () => {
    setPage(1);
  };

  if (authLoading) {
    return null;
  }

  if (!isWorkspaceAdmin) {
    return (
      <Alert
        type="warning"
        showIcon
        message="需要 Workspace 管理员权限"
        description="审计日志仅对 Workspace Owner / Admin 开放。"
      />
    );
  }

  const columns: ColumnsType<AuditLogItem> = [
    {
      title: "时间",
      dataIndex: "created_at",
      width: 180,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "操作人",
      key: "actor",
      width: 160,
      render: (_, row) => (
        <Space direction="vertical" size={0}>
          <Text style={{ color: "#e2e8f0" }}>{row.actor_display_name ?? "系统"}</Text>
          {row.actor_user_id != null && (
            <Text type="secondary" style={{ fontSize: 12 }}>
              ID {row.actor_user_id}
            </Text>
          )}
        </Space>
      ),
    },
    {
      title: "操作",
      dataIndex: "action",
      width: 160,
      render: (value: string) => (
        <Tag>{AUDIT_ACTION_LABELS[value] ?? value}</Tag>
      ),
    },
    {
      title: "资源类型",
      dataIndex: "resource_type",
      width: 110,
      render: (value: string) => (
        <Tag color={RESOURCE_TYPE_COLORS[value] ?? "default"}>
          {AUDIT_RESOURCE_TYPE_LABELS[value] ?? value}
        </Tag>
      ),
    },
    {
      title: "资源 ID",
      dataIndex: "resource_id",
      width: 100,
      render: (value: string | null) => value ?? "-",
    },
    {
      title: "IP",
      dataIndex: "ip_address",
      width: 130,
      render: (value: string | null) => value ?? "-",
    },
  ];

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Space style={{ width: "100%", justifyContent: "space-between" }} wrap>
        <div>
          <Title level={3} style={{ margin: 0, color: "#e2e8f0" }}>
            <AuditOutlined /> 审计日志
          </Title>
          <Paragraph type="secondary" style={{ marginBottom: 0, marginTop: 8 }}>
            记录登录、项目、知识源、任务、报告与系统设置等关键操作，便于追溯与排查。
          </Paragraph>
        </div>
        <Button icon={<ReloadOutlined />} onClick={() => void load()}>
          刷新
        </Button>
      </Space>

      <Card size="small" styles={{ body: { padding: 16 } }}>
        <Space wrap>
          <Select
            allowClear
            placeholder="操作类型"
            style={{ minWidth: 180 }}
            options={AUDIT_ACTION_OPTIONS}
            value={actionFilter}
            onChange={(value) => {
              setActionFilter(value);
              handleFilterChange();
            }}
          />
          <Select
            allowClear
            placeholder="资源类型"
            style={{ minWidth: 140 }}
            options={AUDIT_RESOURCE_TYPE_OPTIONS}
            value={resourceTypeFilter}
            onChange={(value) => {
              setResourceTypeFilter(value);
              handleFilterChange();
            }}
          />
          <InputNumber
            placeholder="操作人用户 ID"
            min={1}
            style={{ width: 160 }}
            value={actorUserIdFilter ?? undefined}
            onChange={(value) => {
              setActorUserIdFilter(typeof value === "number" ? value : null);
              handleFilterChange();
            }}
          />
          <Button
            onClick={() => {
              setActionFilter(undefined);
              setResourceTypeFilter(undefined);
              setActorUserIdFilter(null);
              setPage(1);
            }}
          >
            重置筛选
          </Button>
        </Space>
      </Card>

      <Table
        rowKey="id"
        loading={loading}
        columns={columns}
        dataSource={items}
        expandable={{
          expandedRowRender: (row) => (
            <pre
              style={{
                margin: 0,
                padding: 12,
                background: "rgba(15, 23, 42, 0.6)",
                borderRadius: 6,
                color: "#cbd5e1",
                fontSize: 12,
                overflow: "auto",
                maxHeight: 240,
              }}
            >
              {formatDetail(row.detail)}
            </pre>
          ),
          rowExpandable: (row) => Object.keys(row.detail ?? {}).length > 0,
        }}
        pagination={{
          current: page,
          pageSize: PAGE_SIZE,
          total,
          showSizeChanger: false,
          showTotal: (count) => `共 ${count} 条`,
          onChange: (nextPage) => setPage(nextPage),
        }}
        scroll={{ x: 960 }}
      />
    </Space>
  );
}
