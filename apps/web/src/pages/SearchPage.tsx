import { FileTextOutlined, FilterOutlined, SearchOutlined, StopOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Col,
  Collapse,
  Empty,
  Input,
  List,
  Row,
  Select,
  Space,
  Spin,
  Switch,
  Tag,
  Typography,
  message,
} from "antd";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  fetchSearchOptions,
  searchKnowledge,
  type SearchFilters,
  type SearchHit,
  type SearchOptions,
} from "../api/client";
import { useAbortableTask } from "../hooks/useAbortableTask";
import ImagePreview, { isImageHit } from "../components/ImagePreview";

const { Title, Text, Paragraph } = Typography;

export default function SearchPage() {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [searchMeta, setSearchMeta] = useState<{
    hybrid_applied: boolean;
    rerank_applied: boolean;
    dedup_applied: boolean;
    total_candidates: number;
    dedup_removed: number;
  } | null>(null);
  const [options, setOptions] = useState<SearchOptions | null>(null);
  const [filters, setFilters] = useState<SearchFilters>({});
  const [useHybrid, setUseHybrid] = useState(true);
  const [useRerank, setUseRerank] = useState(true);
  const [useDedup, setUseDedup] = useState(true);
  const { running, run, cancel } = useAbortableTask();

  const loadOptions = useCallback(async () => {
    try {
      setOptions(await fetchSearchOptions());
    } catch {
      setOptions(null);
    }
  }, []);

  useEffect(() => {
    void loadOptions();
  }, [loadOptions]);

  const handleSearch = async () => {
    const trimmed = query.trim();
    if (!trimmed) {
      message.warning("请输入检索内容");
      return;
    }
    try {
      const result = await run((signal) =>
        searchKnowledge(trimmed, {
          limit: 10,
          filters,
          useHybrid,
          useRerank,
          useDedup,
          signal,
        }),
      );
      if (!result) {
        message.info("已停止检索");
        return;
      }
      setHits(result.hits);
      setSearchMeta({
        hybrid_applied: result.hybrid_applied,
        rerank_applied: result.rerank_applied,
        dedup_applied: result.dedup_applied,
        total_candidates: result.total_candidates,
        dedup_removed: result.dedup_removed,
      });
      if (!result.hits.length) {
        message.info("没有找到相关内容，请先导入并索引知识源");
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : "检索失败");
    }
  };

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Title level={3} style={{ margin: 0, color: "#e2e8f0" }}>
        知识检索
      </Title>

      <Card bordered={false} style={cardStyle}>
        <Space direction="vertical" size="middle" style={{ width: "100%" }}>
          <Space.Compact style={{ width: "100%" }}>
            <Input
              size="large"
              placeholder="输入问题或关键词，检索已导入的知识片段"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onPressEnter={() => {
                if (!running) void handleSearch();
              }}
              disabled={running}
            />
            {running ? (
              <Button danger size="large" icon={<StopOutlined />} onClick={cancel}>
                停止
              </Button>
            ) : (
              <Button type="primary" size="large" icon={<SearchOutlined />} onClick={() => void handleSearch()}>
                检索
              </Button>
            )}
          </Space.Compact>

          <Collapse
            ghost
            items={[
              {
                key: "filters",
                label: (
                  <Space>
                    <FilterOutlined />
                    <Text style={{ color: "#94a3b8" }}>检索过滤与策略</Text>
                  </Space>
                ),
                children: (
                  <Row gutter={[12, 12]}>
                    <Col xs={24} md={8}>
                      <Text type="secondary">知识源</Text>
                      <Select
                        allowClear
                        placeholder="全部来源"
                        style={{ width: "100%", marginTop: 4 }}
                        value={filters.source_id}
                        options={(options?.sources ?? []).map((item) => ({
                          value: item.id,
                          label: `#${item.id} ${item.title}`,
                        }))}
                        onChange={(value) =>
                          setFilters((prev) => ({ ...prev, source_id: value ?? undefined }))
                        }
                      />
                    </Col>
                    <Col xs={24} md={8}>
                      <Text type="secondary">来源类型</Text>
                      <Select
                        allowClear
                        placeholder="全部类型"
                        style={{ width: "100%", marginTop: 4 }}
                        value={filters.source_type}
                        options={(options?.source_types ?? []).map((value) => ({
                          value,
                          label: value,
                        }))}
                        onChange={(value) =>
                          setFilters((prev) => ({ ...prev, source_type: value ?? undefined }))
                        }
                      />
                    </Col>
                    <Col xs={24} md={8}>
                      <Text type="secondary">切片类型</Text>
                      <Select
                        allowClear
                        placeholder="全部 modality"
                        style={{ width: "100%", marginTop: 4 }}
                        value={filters.modality}
                        options={(options?.modalities ?? []).map((value) => ({
                          value,
                          label: value,
                        }))}
                        onChange={(value) =>
                          setFilters((prev) => ({ ...prev, modality: value ?? undefined }))
                        }
                      />
                    </Col>
                    <Col xs={24} md={8}>
                      <Text type="secondary">项目 / 来源标题</Text>
                      <Select
                        allowClear
                        placeholder="全部项目"
                        style={{ width: "100%", marginTop: 4 }}
                        value={filters.project}
                        options={(options?.projects ?? []).map((value) => ({
                          value,
                          label: value,
                        }))}
                        onChange={(value) =>
                          setFilters((prev) => ({ ...prev, project: value ?? undefined }))
                        }
                      />
                    </Col>
                    <Col xs={24} md={16}>
                      <Space wrap size="large" style={{ marginTop: 24 }}>
                        <Space>
                          <Text type="secondary">混合检索</Text>
                          <Switch checked={useHybrid} onChange={setUseHybrid} />
                        </Space>
                        <Space>
                          <Text type="secondary">Rerank</Text>
                          <Switch checked={useRerank} onChange={setUseRerank} />
                        </Space>
                        <Space>
                          <Text type="secondary">去重聚合</Text>
                          <Switch checked={useDedup} onChange={setUseDedup} />
                        </Space>
                      </Space>
                    </Col>
                  </Row>
                ),
              },
            ]}
          />

          <div>
            <Button
              icon={<FileTextOutlined />}
              disabled={!query.trim() || running}
              onClick={() => navigate("/reports", { state: { query: query.trim() } })}
            >
              基于此问题生成建议报告
            </Button>
          </div>

          {running && (
            <Alert
              type="info"
              showIcon
              message="正在检索知识库…"
              description="首次检索可能较慢（加载向量 / 重排模型）。可随时点击「停止」取消本次请求。"
            />
          )}
        </Space>
      </Card>

      <Card
        title={`结果 (${hits.length})`}
        bordered={false}
        style={cardStyle}
        extra={
          searchMeta ? (
            <Space wrap size={[4, 4]}>
              {searchMeta.hybrid_applied && <Tag color="purple">混合检索</Tag>}
              {searchMeta.rerank_applied && <Tag color="blue">Rerank</Tag>}
              {searchMeta.dedup_applied && <Tag color="gold">去重</Tag>}
              <Text type="secondary">候选 {searchMeta.total_candidates}</Text>
              {searchMeta.dedup_removed > 0 && (
                <Text type="secondary">去重 -{searchMeta.dedup_removed}</Text>
              )}
            </Space>
          ) : null
        }
      >
        <Spin spinning={running} tip="检索中…">
          {hits.length ? (
            <List
              dataSource={hits}
              renderItem={(item) => (
                <List.Item>
                  <Space direction="vertical" style={{ width: "100%" }}>
                    <Space wrap>
                      <Tag color="cyan">score {item.score.toFixed(4)}</Tag>
                      {item.match_reason ? <Tag color="geekblue">{item.match_reason}</Tag> : null}
                      {item.vector_score != null && (
                        <Tag color="blue">向量 {item.vector_score.toFixed(4)}</Tag>
                      )}
                      {item.keyword_score != null && item.keyword_score > 0 && (
                        <Tag color="green">关键词 {item.keyword_score.toFixed(4)}</Tag>
                      )}
                      {item.rerank_score != null && (
                        <Tag color="volcano">Rerank {item.rerank_score.toFixed(4)}</Tag>
                      )}
                      {item.chunk_metadata.symbol_name ? (
                        <Tag color="purple">{String(item.chunk_metadata.symbol_name)}</Tag>
                      ) : null}
                      {item.chunk_metadata.modality ? (
                        <Tag color="gold">{String(item.chunk_metadata.modality)}</Tag>
                      ) : null}
                      <Tag>{item.source_type}</Tag>
                      <Text type="secondary">{item.title}</Text>
                    </Space>
                    <Paragraph style={{ marginBottom: 0, whiteSpace: "pre-wrap", color: "#e2e8f0" }}>
                      {item.content}
                    </Paragraph>
                    {isImageHit(item.chunk_metadata, item.source_type) ? (
                      <ImagePreview
                        filePath={item.file_path}
                        metadata={item.chunk_metadata}
                        sourceType={item.source_type}
                        alt={item.title}
                      />
                    ) : null}
                    <Text type="secondary">
                      来源:{" "}
                      {item.file_path ||
                        (item.chunk_metadata.url != null
                          ? String(item.chunk_metadata.url)
                          : `source #${item.source_id}`)}
                    </Text>
                  </Space>
                </List.Item>
              )}
            />
          ) : (
            <Empty description={running ? "检索进行中…" : "输入关键词开始检索"} />
          )}
        </Spin>
      </Card>
    </Space>
  );
}

const cardStyle = {
  background: "rgba(15, 23, 42, 0.6)",
  border: "1px solid rgba(34, 211, 238, 0.12)",
};
