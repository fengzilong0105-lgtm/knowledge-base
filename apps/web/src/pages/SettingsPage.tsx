import {
  ApiOutlined,
  CheckCircleOutlined,
  ReloadOutlined,
  SaveOutlined,
  StopOutlined,
} from "@ant-design/icons";
import {
  Alert,
  AutoComplete,
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Radio,
  Space,
  Tag,
  Typography,
  message,
} from "antd";
import { useCallback, useEffect, useState } from "react";
import {
  fetchLlmSettings,
  fetchOllamaModels,
  resetLlmSettings,
  testLlmSettings,
  updateLlmSettings,
  type LlmSettings,
} from "../api/client";
import { useAuth } from "../auth/AuthContext";
import VisionSettingsCard from "../components/VisionSettingsCard";
import { useAbortableTask } from "../hooks/useAbortableTask";

const { Title, Text, Paragraph } = Typography;

type FormValues = {
  provider: "ollama" | "openai";
  model: string;
  temperature: number;
  max_tokens: number;
  ollama_base_url: string;
  openai_base_url: string;
  openai_api_key: string;
};

export default function SettingsPage() {
  const { isWorkspaceAdmin, loading: authLoading } = useAuth();
  const [form] = Form.useForm<FormValues>();
  const [settings, setSettings] = useState<LlmSettings | null>(null);
  const [ollamaModels, setOllamaModels] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const { running: testing, run: runTest, cancel: cancelTest } = useAbortableTask();
  const [loadingModels, setLoadingModels] = useState(false);
  const [testResult, setTestResult] = useState<{
    status: string;
    detail?: string | null;
  } | null>(null);

  const provider = Form.useWatch("provider", form);

  const applySettings = useCallback(
    (data: LlmSettings) => {
      setSettings(data);
      form.setFieldsValue({
        provider: data.provider,
        model: data.model,
        temperature: data.temperature,
        max_tokens: data.max_tokens,
        ollama_base_url: data.ollama_base_url,
        openai_base_url: data.openai_base_url,
        openai_api_key: "",
      });
    },
    [form]
  );

  const load = useCallback(async () => {
    setLoading(true);
    try {
      applySettings(await fetchLlmSettings());
    } catch (err) {
      message.error(err instanceof Error ? err.message : "加载配置失败");
    } finally {
      setLoading(false);
    }
  }, [applySettings]);

  useEffect(() => {
    void load();
  }, [load]);

  const loadOllamaModels = async () => {
    const baseUrl = form.getFieldValue("ollama_base_url");
    setLoadingModels(true);
    try {
      const result = await fetchOllamaModels(baseUrl);
      setOllamaModels(result.models);
      if (!result.models.length) {
        message.info("Ollama 已连接，但当前没有已下载的模型");
      }
    } catch (err) {
      setOllamaModels([]);
      message.error(err instanceof Error ? err.message : "获取 Ollama 模型列表失败");
    } finally {
      setLoadingModels(false);
    }
  };

  const handleSave = async () => {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        provider: values.provider,
        model: values.model,
        temperature: values.temperature,
        max_tokens: values.max_tokens,
        ollama_base_url: values.ollama_base_url,
        openai_base_url: values.openai_base_url,
      };
      if (values.openai_api_key?.trim()) {
        payload.openai_api_key = values.openai_api_key.trim();
      }
      const updated = await updateLlmSettings(payload);
      applySettings(updated);
      setTestResult(null);
      message.success("LLM 配置已保存，后续建议报告将使用新配置");
    } catch (err) {
      message.error(err instanceof Error ? err.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTestResult(null);
    try {
      const values = await form.validateFields();
      const payload: Record<string, unknown> = {
        provider: values.provider,
        model: values.model,
        temperature: values.temperature,
        max_tokens: values.max_tokens,
        ollama_base_url: values.ollama_base_url,
        openai_base_url: values.openai_base_url,
      };
      if (values.openai_api_key?.trim()) {
        payload.openai_api_key = values.openai_api_key.trim();
      }
      const result = await runTest((signal) => testLlmSettings(payload, signal));
      if (!result) {
        message.info("已停止测试");
        return;
      }
      setTestResult({ status: result.status, detail: result.detail });
      if (result.status === "ok") {
        message.success("连接测试成功");
      } else {
        message.warning(result.detail || "连接测试失败");
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : "测试失败");
    }
  };

  const handleReset = async () => {
    setSaving(true);
    try {
      const data = await resetLlmSettings();
      applySettings(data);
      setTestResult(null);
      message.success("已恢复为 .env 默认配置");
    } catch (err) {
      message.error(err instanceof Error ? err.message : "重置失败");
    } finally {
      setSaving(false);
    }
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
        description="系统设置（LLM / Vision）仅对 Workspace Owner / Admin 开放。"
      />
    );
  }

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Space style={{ width: "100%", justifyContent: "space-between" }} wrap>
        <div>
          <Title level={3} style={{ margin: 0, color: "#e2e8f0" }}>
            系统设置
          </Title>
          <Paragraph type="secondary" style={{ marginBottom: 0, marginTop: 8 }}>
            在页面切换大模型供应商与参数，保存后立即生效。配置写入{" "}
            <Text code>data/runtime-config.json</Text>，优先级高于 <Text code>.env</Text>。
          </Paragraph>
        </div>
        <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
          重新加载
        </Button>
      </Space>

      {settings && (
        <Alert
          type="info"
          showIcon
          message={
            <Space wrap>
              <Text>当前生效来源：</Text>
              <Tag color={settings.source === "runtime" ? "cyan" : "default"}>
                {settings.source === "runtime" ? "页面配置" : ".env 默认"}
              </Tag>
              <Text type="secondary">
                {settings.provider} / {settings.model}
              </Text>
              {settings.openai_api_key_configured && settings.openai_api_key_masked && (
                <Text type="secondary">Key: {settings.openai_api_key_masked}</Text>
              )}
            </Space>
          }
        />
      )}

      {testResult && (
        <Alert
          type={testResult.status === "ok" ? "success" : "warning"}
          showIcon
          message={testResult.status === "ok" ? "LLM 连通正常" : "LLM 连通失败"}
          description={testResult.detail}
        />
      )}

      <Card title="大模型 (LLM)" bordered={false} loading={loading} style={cardStyle}>
        <Form form={form} layout="vertical" initialValues={{ provider: "ollama", temperature: 0.3 }}>
          <Form.Item label="供应商" name="provider" rules={[{ required: true }]}>
            <Radio.Group>
              <Radio.Button value="ollama">Ollama（本地）</Radio.Button>
              <Radio.Button value="openai">OpenAI / 兼容 API（云端）</Radio.Button>
            </Radio.Group>
          </Form.Item>

          {provider === "ollama" ? (
            <>
              <Form.Item
                label="Ollama 地址"
                name="ollama_base_url"
                rules={[{ required: true, message: "请输入 Ollama 地址" }]}
              >
                <Input placeholder="http://localhost:11434" />
              </Form.Item>
              <Form.Item label="模型名称" required>
                <Space.Compact style={{ width: "100%" }}>
                  <Form.Item name="model" noStyle rules={[{ required: true, message: "请选择或输入模型" }]}>
                    <AutoComplete
                      style={{ width: "100%" }}
                      options={ollamaModels.map((name) => ({ value: name }))}
                      placeholder="如 qwen2.5"
                      filterOption={(input, option) =>
                        (option?.value ?? "").toLowerCase().includes(input.toLowerCase())
                      }
                    />
                  </Form.Item>
                  <Button loading={loadingModels} onClick={() => void loadOllamaModels()}>
                    拉取模型
                  </Button>
                </Space.Compact>
              </Form.Item>
              <Paragraph type="secondary" style={{ marginTop: -12 }}>
                地址填 <Text code>http://localhost:11434</Text>，<Text strong>不要加</Text>{" "}
                <Text code>/v1</Text>。云模型如 <Text code>minimax-m3:cloud</Text> 也需先{" "}
                <Text code>ollama signin</Text> 并 <Text code>ollama pull</Text>。
              </Paragraph>
            </>
          ) : (
            <>
              <Form.Item
                label="模型名称"
                name="model"
                rules={[{ required: true, message: "请输入模型名称" }]}
              >
                <Input placeholder="gpt-4o-mini" />
              </Form.Item>
              <Form.Item label="API Base URL（可选）" name="openai_base_url">
                <Input placeholder="留空使用 OpenAI 官方地址，或填兼容 API 地址" />
              </Form.Item>
              <Form.Item label="API Key" name="openai_api_key">
                <Input.Password
                  placeholder={
                    settings?.openai_api_key_configured
                      ? `已配置 ${settings.openai_api_key_masked}，留空则保持不变`
                      : "sk-..."
                  }
                />
              </Form.Item>
              <Paragraph type="secondary" style={{ marginTop: -12 }}>
                仅用于 OpenAI 或第三方兼容 API。Ollama 云模型请选左侧「Ollama」供应商，不要填{" "}
                <Text code>/v1</Text> 地址。
              </Paragraph>
            </>
          )}

          <Form.Item label="Temperature" name="temperature" rules={[{ required: true }]}>
            <InputNumber min={0} max={2} step={0.1} style={{ width: 160 }} />
          </Form.Item>
          <Form.Item label="最大输出 Token" name="max_tokens" rules={[{ required: true }]}>
            <InputNumber min={256} max={32000} step={256} style={{ width: 160 }} />
          </Form.Item>

          <Space wrap>
            <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={() => void handleSave()}>
              保存配置
            </Button>
            {testing ? (
              <Button danger icon={<StopOutlined />} onClick={cancelTest}>
                停止测试
              </Button>
            ) : (
              <Button icon={<ApiOutlined />} onClick={() => void handleTest()}>
                测试连接
              </Button>
            )}
            <Button danger loading={saving} onClick={() => void handleReset()}>
              恢复 .env 默认
            </Button>
          </Space>
        </Form>
      </Card>

      <VisionSettingsCard />

      <Card title="说明" bordered={false} style={cardStyle}>
        <Space direction="vertical">
          <Text type="secondary">
            <CheckCircleOutlined style={{ color: "#22d3ee", marginRight: 8 }} />
            Ollama：数据在本地处理，不调用外部商业 API，适合内网与隐私场景。
          </Text>
          <Text type="secondary">
            <CheckCircleOutlined style={{ color: "#22d3ee", marginRight: 8 }} />
            OpenAI：调用云端大模型，效果通常更好，但需要网络和 API 费用。
          </Text>
          <Text type="secondary">
            保存后无需重启 API；生成建议报告时会自动读取最新配置。
          </Text>
        </Space>
      </Card>
    </Space>
  );
}

const cardStyle = {
  background: "rgba(15, 23, 42, 0.6)",
  border: "1px solid rgba(34, 211, 238, 0.12)",
};
