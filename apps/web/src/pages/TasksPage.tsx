import { ReloadOutlined } from "@ant-design/icons";
import { Button, Card, Space, Table, Tag, Typography, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useRef, useState } from "react";
import { fetchTasks, type IngestionTask } from "../api/client";
import { formatDateTime, formatDurationSeconds } from "../utils/format";

const { Title } = Typography;

const STATUS_COLORS: Record<string, string> = {
  pending: "default",
  running: "processing",
  completed: "success",
  failed: "error",
  cancelled: "warning",
};

function tasksEqual(a: IngestionTask[], b: IngestionTask[]): boolean {
  if (a.length !== b.length) return false;
  return a.every((item, index) => {
    const other = b[index];
    return (
      item.id === other.id &&
      item.status === other.status &&
      item.progress_message === other.progress_message &&
      item.error_message === other.error_message &&
      item.completed_at === other.completed_at &&
      item.updated_at === other.updated_at
    );
  });
}

export default function TasksPage() {
  const [items, setItems] = useState<IngestionTask[]>([]);
  const [initialLoading, setInitialLoading] = useState(true);
  const hasLoadedRef = useRef(false);

  const load = useCallback(async (options?: { silent?: boolean }) => {
    const silent = options?.silent ?? false;
    if (!silent) setInitialLoading(true);
    try {
      const data = await fetchTasks();
      setItems((prev) => (tasksEqual(prev, data.items) ? prev : data.items));
      hasLoadedRef.current = true;
    } catch (err) {
      if (!silent || !hasLoadedRef.current) {
        message.error(err instanceof Error ? err.message : "加载失败");
      }
    } finally {
      if (!silent) setInitialLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = setInterval(() => void load({ silent: true }), 5000);
    return () => clearInterval(timer);
  }, [load]);

  const columns: ColumnsType<IngestionTask> = [
    { title: "ID", dataIndex: "id", width: 70 },
    { title: "知识源 ID", dataIndex: "source_id", width: 100 },
    {
      title: "状态",
      dataIndex: "status",
      width: 110,
      render: (v: string) => <Tag color={STATUS_COLORS[v] ?? "default"}>{v}</Tag>,
    },
    { title: "进度", dataIndex: "progress_message", ellipsis: true },
    { title: "错误", dataIndex: "error_message", ellipsis: true },
    {
      title: "创建时间",
      dataIndex: "created_at",
      width: 180,
      render: (v: string) => formatDateTime(v),
    },
    {
      title: "完成时间",
      dataIndex: "completed_at",
      width: 180,
      render: (v: string | null) => formatDateTime(v),
    },
    {
      title: "耗时",
      dataIndex: "duration_seconds",
      width: 110,
      render: (v: number | null | undefined) => formatDurationSeconds(v),
    },
  ];

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Space style={{ width: "100%", justifyContent: "space-between" }}>
        <Title level={3} style={{ margin: 0, color: "#e2e8f0" }}>
          导入任务
        </Title>
        <Button icon={<ReloadOutlined />} onClick={() => void load()}>
          刷新
        </Button>
      </Space>

      <Card bordered={false} style={{ background: "rgba(15,23,42,0.6)", border: "1px solid rgba(34,211,238,0.12)" }}>
        <Table
          rowKey="id"
          loading={initialLoading}
          columns={columns}
          dataSource={items}
          pagination={{ pageSize: 10 }}
        />
      </Card>
    </Space>
  );
}
