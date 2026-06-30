import { ArrowLeftOutlined, DownloadOutlined } from "@ant-design/icons";
import {
  Button,
  Card,
  Col,
  Empty,
  Row,
  Space,
  Tag,
  Typography,
  message,
} from "antd";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import {
  exportAdviceReport,
  fetchAdviceReport,
  type AdviceEvidenceItem,
  type AdviceReport,
} from "../api/client";
import { formatDateTime } from "../utils/format";
import ImagePreview, { isImageHit } from "../components/ImagePreview";

const { Title, Text, Paragraph } = Typography;

export default function ReportDetailPage() {
  const { id } = useParams<{ id: string }>();
  const reportId = Number(id);
  const [report, setReport] = useState<AdviceReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [activeEvidence, setActiveEvidence] = useState<number | null>(null);

  const load = useCallback(async () => {
    if (!reportId || Number.isNaN(reportId)) return;
    setLoading(true);
    try {
      setReport(await fetchAdviceReport(reportId));
    } catch (err) {
      message.error(err instanceof Error ? err.message : "加载报告失败");
      setReport(null);
    } finally {
      setLoading(false);
    }
  }, [reportId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleExport = async () => {
    if (!reportId) return;
    setExporting(true);
    try {
      await exportAdviceReport(reportId);
      message.success("报告已下载");
    } catch (err) {
      message.error(err instanceof Error ? err.message : "导出失败");
    } finally {
      setExporting(false);
    }
  };

  const citedEvidence = report?.evidence.filter((item) => item.cited) ?? [];
  const otherEvidence = report?.evidence.filter((item) => !item.cited) ?? [];

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Space style={{ width: "100%", justifyContent: "space-between" }} wrap>
        <Space>
          <Link to="/reports">
            <Button icon={<ArrowLeftOutlined />}>返回列表</Button>
          </Link>
          <Title level={3} style={{ margin: 0, color: "#e2e8f0" }}>
            报告详情
          </Title>
        </Space>
        {report && (
          <Button
            type="primary"
            icon={<DownloadOutlined />}
            loading={exporting}
            onClick={() => void handleExport()}
          >
            导出 Markdown
          </Button>
        )}
      </Space>

      {!report && !loading ? (
        <Empty description="报告不存在或已删除" />
      ) : (
        <Row gutter={[16, 16]}>
          <Col xs={24} lg={16}>
            <Card
              title="报告内容"
              bordered={false}
              loading={loading}
              style={cardStyle}
              extra={
                report ? (
                  <Space wrap>
                    {report.report_metadata.degraded && <Tag color="warning">降级输出</Tag>}
                    {report.report_metadata.rerank_applied && <Tag color="blue">Rerank</Tag>}
                    <Text type="secondary">{formatDateTime(report.created_at)}</Text>
                  </Space>
                ) : null
              }
            >
              {report && (
                <div className="markdown-body">
                  <ReactMarkdown>{report.content}</ReactMarkdown>
                </div>
              )}
            </Card>
          </Col>
          <Col xs={24} lg={8}>
            <Card title="证据侧栏" bordered={false} loading={loading} style={cardStyle}>
              {report ? (
                <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                  <div>
                    <Text type="secondary">问题</Text>
                    <Paragraph style={{ color: "#e2e8f0", marginBottom: 0 }}>
                      {report.query}
                    </Paragraph>
                  </div>
                  <div>
                    <Text type="secondary">模型</Text>
                    <div>
                      <Tag color="cyan">
                        {report.report_metadata.llm_provider}/{report.report_metadata.llm_model}
                      </Tag>
                    </div>
                  </div>

                  <EvidenceSection
                    title={`引用证据 (${citedEvidence.length})`}
                    items={citedEvidence}
                    activeIndex={activeEvidence}
                    onSelect={setActiveEvidence}
                  />
                  {otherEvidence.length > 0 && (
                    <EvidenceSection
                      title={`其他检索结果 (${otherEvidence.length})`}
                      items={otherEvidence}
                      activeIndex={activeEvidence}
                      onSelect={setActiveEvidence}
                    />
                  )}
                </Space>
              ) : null}
            </Card>
          </Col>
        </Row>
      )}
    </Space>
  );
}

function EvidenceSection({
  title,
  items,
  activeIndex,
  onSelect,
}: {
  title: string;
  items: AdviceEvidenceItem[];
  activeIndex: number | null;
  onSelect: (index: number | null) => void;
}) {
  if (!items.length) {
    return (
      <div>
        <Text strong style={{ color: "#94a3b8" }}>
          {title}
        </Text>
        <Paragraph type="secondary" style={{ marginTop: 8 }}>
          无
        </Paragraph>
      </div>
    );
  }

  return (
    <div>
      <Text strong style={{ color: "#94a3b8" }}>
        {title}
      </Text>
      <Space direction="vertical" size="small" style={{ width: "100%", marginTop: 8 }}>
        {items.map((item) => {
          const active = activeIndex === item.citation_index;
          return (
            <Card
              key={item.citation_index}
              size="small"
              hoverable
              onClick={() => onSelect(active ? null : item.citation_index)}
              style={{
                background: active ? "rgba(34, 211, 238, 0.12)" : "rgba(15, 23, 42, 0.4)",
                border: active
                  ? "1px solid rgba(34, 211, 238, 0.5)"
                  : "1px solid rgba(34, 211, 238, 0.12)",
                cursor: "pointer",
              }}
            >
              <Space direction="vertical" size={4} style={{ width: "100%" }}>
                <Space wrap>
                  <Tag color={item.cited ? "cyan" : "default"}>E{item.citation_index}</Tag>
                  <Tag>{item.source_type}</Tag>
                  <Text type="secondary">{item.score.toFixed(4)}</Text>
                </Space>
                <Text strong style={{ color: "#e2e8f0" }}>
                  {item.title}
                </Text>
                {isImageHit(item.chunk_metadata, item.source_type) ? (
                  <ImagePreview
                    filePath={item.file_path}
                    metadata={item.chunk_metadata}
                    sourceType={item.source_type}
                    alt={item.title}
                    maxHeight={180}
                  />
                ) : null}
                {(active || items.length <= 3) && (
                  <Paragraph
                    ellipsis={active ? false : { rows: 3 }}
                    style={{ marginBottom: 0, color: "#cbd5e1", whiteSpace: "pre-wrap" }}
                  >
                    {item.content}
                  </Paragraph>
                )}
                <Text type="secondary" style={{ fontSize: 12 }}>
                  {item.file_path || String(item.chunk_metadata.url || `source #${item.source_id}`)}
                </Text>
              </Space>
            </Card>
          );
        })}
      </Space>
    </div>
  );
}

const cardStyle = {
  background: "rgba(15, 23, 42, 0.6)",
  border: "1px solid rgba(34, 211, 238, 0.12)",
};
