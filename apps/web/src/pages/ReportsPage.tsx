import {
  DeleteOutlined,
  FileTextOutlined,
  PlusOutlined,
  ReloadOutlined,
  StopOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Empty,
  Input,
  Popconfirm,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import { useCallback, useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  deleteAdviceReport,
  fetchAdviceReports,
  generateAdvice,
  type AdviceReportListItem,
} from "../api/client";
import { useAbortableTask } from "../hooks/useAbortableTask";
import { formatDateTime } from "../utils/format";

const { Title, Text, Paragraph } = Typography;

export default function ReportsPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const initialQuery = (location.state as { query?: string } | null)?.query ?? "";
  const [query, setQuery] = useState(initialQuery);
  const [useRerank, setUseRerank] = useState(true);
  const { running: generating, run, cancel } = useAbortableTask();
  const [loading, setLoading] = useState(false);
  const [reports, setReports] = useState<AdviceReportListItem[]>([]);
  const [total, setTotal] = useState(0);

  const loadReports = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchAdviceReports();
      setReports(data.items);
      setTotal(data.total);
    } catch (err) {
      message.error(err instanceof Error ? err.message : "加载报告失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadReports();
  }, [loadReports]);

  const handleGenerate = async () => {
    const trimmed = query.trim();
    if (!trimmed) {
      message.warning("请输入问题或需求描述");
      return;
    }
    try {
      const report = await run((signal) =>
        generateAdvice(
          {
            query: trimmed,
            use_rerank: useRerank,
            save: true,
          },
          signal,
        ),
      );
      if (!report) {
        message.info("已停止生成");
        return;
      }
      message.success("建议报告已生成");
      if (report.id) {
        navigate(`/reports/${report.id}`);
      } else {
        void loadReports();
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : "生成失败，请检查 LLM 服务");
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await deleteAdviceReport(id);
      message.success("已删除");
      void loadReports();
    } catch (err) {
      message.error(err instanceof Error ? err.message : "删除失败");
    }
  };

  const columns = [
    {
      title: "问题",
      dataIndex: "query",
      key: "query",
      render: (value: string, row: AdviceReportListItem) => (
        <Link to={`/reports/${row.id}`} style={{ color: "#22d3ee" }}>
          {value}
        </Link>
      ),
    },
    {
      title: "摘要",
      dataIndex: "summary",
      key: "summary",
      ellipsis: true,
      render: (value: string) => <Text type="secondary">{value}</Text>,
    },
    {
      title: "证据",
      dataIndex: "evidence_count",
      key: "evidence_count",
      width: 80,
      render: (value: number) => <Tag color="cyan">{value}</Tag>,
    },
    {
      title: "模型",
      key: "model",
      width: 160,
      render: (_: unknown, row: AdviceReportListItem) => (
        <Text type="secondary">
          {row.llm_provider}/{row.llm_model}
        </Text>
      ),
    },
    {
      title: "状态",
      key: "status",
      width: 100,
      render: (_: unknown, row: AdviceReportListItem) =>
        row.degraded ? <Tag color="warning">降级</Tag> : <Tag color="success">正常</Tag>,
    },
    {
      title: "时间",
      dataIndex: "created_at",
      key: "created_at",
      width: 180,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 80,
      render: (_: unknown, row: AdviceReportListItem) => (
        <Popconfirm title="确认删除此报告？" onConfirm={() => void handleDelete(row.id)}>
          <Button type="text" danger icon={<DeleteOutlined />} />
        </Popconfirm>
      ),
    },
  ];

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Space style={{ width: "100%", justifyContent: "space-between" }}>
        <Title level={3} style={{ margin: 0, color: "#e2e8f0" }}>
          建议报告
        </Title>
        <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void loadReports()}>
          刷新列表
        </Button>
      </Space>

      <Card
        title={
          <Space>
            <PlusOutlined />
            生成新报告
          </Space>
        }
        bordered={false}
        style={cardStyle}
      >
        <Space direction="vertical" size="middle" style={{ width: "100%" }}>
          <Paragraph type="secondary" style={{ marginBottom: 0 }}>
            系统会先检索知识库证据，再经重排后交给 LLM 生成带引用的结构化建议（结论、依据、行动项、风险）。
          </Paragraph>
          <Input.TextArea
            rows={4}
            placeholder="描述你的问题或决策需求，例如：根据已导入的架构文档，如何优化检索模块？"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            disabled={generating}
          />
          <Space wrap>
            <Space>
              <Text type="secondary">启用 Rerank</Text>
              <Switch checked={useRerank} onChange={setUseRerank} disabled={generating} />
            </Space>
            {generating ? (
              <Button danger icon={<StopOutlined />} onClick={cancel}>
                停止生成
              </Button>
            ) : (
              <Button
                type="primary"
                icon={<FileTextOutlined />}
                onClick={() => void handleGenerate()}
              >
                生成建议报告
              </Button>
            )}
          </Space>
          {generating && (
            <Alert
              type="info"
              showIcon
              message="正在生成建议报告…"
              description="包含检索、重排和 LLM 推理，可能需要数分钟。可随时点击「停止生成」取消本次请求（服务端可能仍在处理，但页面不再等待）。"
            />
          )}
        </Space>
      </Card>

      <Card title={`历史报告 (${total})`} bordered={false} style={cardStyle}>
        {reports.length ? (
          <Table
            rowKey="id"
            columns={columns}
            dataSource={reports}
            loading={loading}
            pagination={{ pageSize: 10, showSizeChanger: false }}
            scroll={{ x: 900 }}
          />
        ) : (
          <Empty description="暂无报告，请在上方输入问题生成" />
        )}
      </Card>
    </Space>
  );
}

const cardStyle = {
  background: "rgba(15, 23, 42, 0.6)",
  border: "1px solid rgba(34, 211, 238, 0.12)",
};
