import { CheckCircleOutlined, CloseCircleOutlined, ReloadOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Col, Row, Space, Tag, Typography } from "antd";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { fetchAdviceReports, fetchHealth, type HealthResponse } from "../api/client";

const { Title, Text } = Typography;

function StatusTag({ status }: { status: string }) {
  const ok = status === "ok";
  return (
    <Tag icon={ok ? <CheckCircleOutlined /> : <CloseCircleOutlined />} color={ok ? "success" : "error"}>
      {status}
    </Tag>
  );
}

export default function DashboardPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [reportTotal, setReportTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [healthData, reportsData] = await Promise.all([
        fetchHealth(),
        fetchAdviceReports(0, 1).catch(() => ({ items: [], total: 0 })),
      ]);
      setHealth(healthData);
      setReportTotal(reportsData.total);
    } catch (err) {
      setHealth(null);
      setError(err instanceof Error ? err.message : "无法连接 API");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Space style={{ width: "100%", justifyContent: "space-between" }}>
        <Title level={3} style={{ margin: 0, color: "#e2e8f0" }}>
          系统概览
        </Title>
        <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
          刷新
        </Button>
      </Space>

      {error && <Alert type="error" message="API 连接失败" description={error} showIcon />}

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card title="API 服务" bordered={false} style={cardStyle}>
            {health ? (
              <Space direction="vertical">
                <Text type="secondary">状态</Text>
                <StatusTag status={health.status} />
                <Text type="secondary">环境</Text>
                <Tag color="cyan">{health.env}</Tag>
              </Space>
            ) : (
              <Text type="secondary">加载中...</Text>
            )}
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="依赖服务" bordered={false} style={cardStyle}>
            {health ? (
              <Space direction="vertical">
                <div>
                  <Text type="secondary">Redis</Text>
                  <div>
                    <StatusTag status={health.dependencies.redis.status} />
                  </div>
                </div>
                <div>
                  <Text type="secondary">Qdrant</Text>
                  <div>
                    <StatusTag status={health.dependencies.qdrant.status} />
                  </div>
                </div>
                <div>
                  <Text type="secondary">LLM</Text>
                  <div>
                    <StatusTag status={health.dependencies.llm.status} />
                    {health.dependencies.llm.model && (
                      <Tag color="cyan" style={{ marginLeft: 8 }}>
                        {health.dependencies.llm.provider}/{health.dependencies.llm.model}
                      </Tag>
                    )}
                  </div>
                </div>
              </Space>
            ) : (
              <Text type="secondary">加载中...</Text>
            )}
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="建议报告" bordered={false} style={cardStyle}>
            <Space direction="vertical">
              <Text type="secondary">历史报告数量</Text>
              <Title level={2} style={{ margin: 0, color: "#22d3ee" }}>
                {reportTotal}
              </Title>
              <Link to="/reports">
                <Button type="primary">生成 / 查看报告</Button>
              </Link>
            </Space>
          </Card>
        </Col>
      </Row>
    </Space>
  );
}

const cardStyle = {
  background: "rgba(15, 23, 42, 0.6)",
  border: "1px solid rgba(34, 211, 238, 0.12)",
};
