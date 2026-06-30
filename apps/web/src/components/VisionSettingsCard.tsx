import {
  ApiOutlined,
  PictureOutlined,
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
  Select,
  Space,
  Switch,
  Tag,
  Typography,
  message,
} from "antd";
import { useCallback, useEffect, useState } from "react";
import {
  fetchOllamaModels,
  fetchVisionSettings,
  resetVisionSettings,
  testVisionSettings,
  updateVisionSettings,
  type VisionSettings,
} from "../api/client";
import { useAbortableTask } from "../hooks/useAbortableTask";

const { Text, Paragraph } = Typography;

type VisionFormValues = {
  enabled: boolean;
  provider: "ollama" | "openai" | "none";
  model: string;
  temperature: number;
  max_tokens: number;
  ollama_base_url: string;
  openai_base_url: string;
  openai_api_key: string;
  ocr_provider: "paddleocr" | "tesseract" | "none";
  ocr_lang: string;
};

export default function VisionSettingsCard() {
  const [form] = Form.useForm<VisionFormValues>();
  const [settings, setSettings] = useState<VisionSettings | null>(null);
  const [ollamaModels, setOllamaModels] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const { running: testing, run: runTest, cancel: cancelTest } = useAbortableTask();
  const [loadingModels, setLoadingModels] = useState(false);
  const [testResult, setTestResult] = useState<{ status: string; detail?: string | null } | null>(
    null,
  );

  const provider = Form.useWatch("provider", form);
  const enabled = Form.useWatch("enabled", form);

  const applySettings = useCallback(
    (data: VisionSettings) => {
      setSettings(data);
      form.setFieldsValue({
        enabled: data.enabled,
        provider: data.provider,
        model: data.model,
        temperature: data.temperature,
        max_tokens: data.max_tokens,
        ollama_base_url: data.ollama_base_url,
        openai_base_url: data.openai_base_url,
        openai_api_key: "",
        ocr_provider: data.ocr_provider,
        ocr_lang: data.ocr_lang,
      });
    },
    [form],
  );

  const load = useCallback(async () => {
    setLoading(true);
    try {
      applySettings(await fetchVisionSettings());
    } catch (err) {
      message.error(err instanceof Error ? err.message : "加载视觉配置失败");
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
    } catch (err) {
      setOllamaModels([]);
      message.error(err instanceof Error ? err.message : "获取 Ollama 模型列表失败");
    } finally {
      setLoadingModels(false);
    }
  };

  const buildPayload = (values: VisionFormValues) => {
    const payload: Record<string, unknown> = {
      enabled: values.enabled,
      provider: values.provider,
      model: values.model,
      temperature: values.temperature,
      max_tokens: values.max_tokens,
      ollama_base_url: values.ollama_base_url,
      openai_base_url: values.openai_base_url,
      ocr_provider: values.ocr_provider,
      ocr_lang: values.ocr_lang,
    };
    if (values.openai_api_key?.trim()) {
      payload.openai_api_key = values.openai_api_key.trim();
    }
    return payload;
  };

  const handleSave = async () => {
    const values = await form.validateFields();
    setSaving(true);
    try {
      applySettings(await updateVisionSettings(buildPayload(values)));
      setTestResult(null);
      message.success("图片 OCR / 视觉描述配置已保存");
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
      const result = await runTest((signal) => testVisionSettings(buildPayload(values), signal));
      if (!result) {
        message.info("已停止测试");
        return;
      }
      setTestResult({ status: result.status, detail: result.detail });
      if (result.status === "ok") {
        message.success("视觉配置检查通过");
      } else {
        message.warning(result.detail || "视觉配置不可用");
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : "测试失败");
    }
  };

  const handleReset = async () => {
    setSaving(true);
    try {
      applySettings(await resetVisionSettings());
      setTestResult(null);
      message.success("已恢复视觉配置默认值");
    } catch (err) {
      message.error(err instanceof Error ? err.message : "重置失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card title="图片 OCR / 视觉描述" bordered={false} loading={loading} style={cardStyle}>
      {settings && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message={
            <Space wrap>
              <Text>当前来源：</Text>
              <Tag color={settings.source === "runtime" ? "cyan" : "default"}>
                {settings.source === "runtime" ? "页面配置" : ".env 默认"}
              </Tag>
              <Text type="secondary">
                OCR: {settings.ocr_provider} / Vision: {settings.provider} / {settings.model}
              </Text>
            </Space>
          }
        />
      )}

      {testResult && (
        <Alert
          type={testResult.status === "ok" ? "success" : "warning"}
          showIcon
          style={{ marginBottom: 16 }}
          message={testResult.status === "ok" ? "视觉配置可用" : "视觉配置不可用"}
          description={testResult.detail}
        />
      )}

      <Form form={form} layout="vertical" initialValues={{ enabled: true, provider: "ollama" }}>
        <Form.Item label="启用视觉描述" name="enabled" valuePropName="checked">
          <Switch checkedChildren="开" unCheckedChildren="关" />
        </Form.Item>

        <Form.Item label="OCR 引擎" name="ocr_provider" rules={[{ required: true }]}>
          <Select
            options={[
              { value: "tesseract", label: "Tesseract（轻量，需本机安装 tesseract）" },
              { value: "paddleocr", label: "PaddleOCR（中文效果更好，依赖较重）" },
              { value: "none", label: "关闭 OCR" },
            ]}
          />
        </Form.Item>
        <Form.Item label="OCR 语言" name="ocr_lang" rules={[{ required: true }]}>
          <Input placeholder="chi_sim+eng" />
        </Form.Item>

        <Form.Item label="视觉描述供应商" name="provider" rules={[{ required: true }]}>
          <Radio.Group disabled={!enabled}>
            <Radio.Button value="ollama">Ollama 视觉模型</Radio.Button>
            <Radio.Button value="openai">OpenAI 多模态</Radio.Button>
            <Radio.Button value="none">关闭</Radio.Button>
          </Radio.Group>
        </Form.Item>

        {enabled && provider === "ollama" ? (
          <>
            <Form.Item label="Ollama 地址" name="ollama_base_url" rules={[{ required: true }]}>
              <Input placeholder="http://localhost:11434" />
            </Form.Item>
            <Form.Item label="视觉模型" required>
              <Space.Compact style={{ width: "100%" }}>
                <Form.Item name="model" noStyle rules={[{ required: true }]}>
                  <AutoComplete
                    style={{ width: "100%" }}
                    options={ollamaModels.map((name) => ({ value: name }))}
                    placeholder="如 llava、llava:13b、minicpm-v"
                  />
                </Form.Item>
                <Button loading={loadingModels} onClick={() => void loadOllamaModels()}>
                  拉取模型
                </Button>
              </Space.Compact>
            </Form.Item>
          </>
        ) : null}

        {enabled && provider === "openai" ? (
          <>
            <Form.Item label="多模态模型" name="model" rules={[{ required: true }]}>
              <Input placeholder="gpt-4o-mini" />
            </Form.Item>
            <Form.Item label="API Base URL（可选）" name="openai_base_url">
              <Input />
            </Form.Item>
            <Form.Item label="API Key" name="openai_api_key">
              <Input.Password
                placeholder={
                  settings?.openai_api_key_configured
                    ? `已配置 ${settings.openai_api_key_masked}`
                    : "sk-..."
                }
              />
            </Form.Item>
          </>
        ) : null}

        <Form.Item label="Temperature" name="temperature" rules={[{ required: true }]}>
          <InputNumber min={0} max={2} step={0.1} style={{ width: 160 }} disabled={!enabled} />
        </Form.Item>
        <Form.Item label="最大输出 Token" name="max_tokens" rules={[{ required: true }]}>
          <InputNumber min={256} max={8000} step={256} style={{ width: 160 }} disabled={!enabled} />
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
              检查配置
            </Button>
          )}
          <Button danger loading={saving} onClick={() => void handleReset()}>
            恢复默认
          </Button>
        </Space>
      </Form>

      <Paragraph type="secondary" style={{ marginTop: 16, marginBottom: 0 }}>
        <PictureOutlined style={{ marginRight: 8 }} />
        导入图片时会执行 OCR + 视觉描述，并分别写入可检索切片。Ollama 视觉模型示例：{" "}
        <Text code>ollama pull llava</Text>
      </Paragraph>
    </Card>
  );
}

const cardStyle = {
  background: "rgba(15, 23, 42, 0.6)",
  border: "1px solid rgba(34, 211, 238, 0.12)",
};
