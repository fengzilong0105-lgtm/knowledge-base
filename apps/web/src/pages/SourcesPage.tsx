import { DeleteOutlined, PictureOutlined, PlusOutlined, ReloadOutlined, UploadOutlined } from "@ant-design/icons";
import {
  Button,
  Card,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  Upload,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import type { UploadFile } from "antd/es/upload";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  createSource,
  createTask,
  deleteSource,
  fetchSources,
  uploadSource,
  uploadImageSource,
  type KnowledgeSource,
} from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { PROJECT_ROLE_LABELS } from "../auth/roles";
import { AuthenticatedMediaLink } from "../components/ImagePreview";
import { formatDateTime, formatFileSize } from "../utils/format";

const { Title } = Typography;

function titleFromFilename(filename: string): string {
  const base = filename.replace(/\\/g, "/").split("/").pop() ?? filename;
  const dot = base.lastIndexOf(".");
  return dot > 0 ? base.slice(0, dot) : base;
}

async function uploadFilesSequentially(
  fileList: UploadFile[],
  buildFormData: (file: File, title: string) => FormData,
  upload: (form: FormData) => Promise<unknown>,
): Promise<{ succeeded: number; failed: string[] }> {
  const failed: string[] = [];
  let succeeded = 0;
  for (const item of fileList) {
    const file = item.originFileObj;
    if (!file) {
      failed.push(item.name || "未知文件");
      continue;
    }
    const title = titleFromFilename(item.name || file.name);
    try {
      await upload(buildFormData(file, title));
      succeeded += 1;
    } catch (err) {
      failed.push(`${item.name}: ${err instanceof Error ? err.message : "上传失败"}`);
    }
  }
  return { succeeded, failed };
}

const SOURCE_TYPES = [
  { value: "file", label: "文件" },
  { value: "url", label: "网页链接" },
  { value: "code_dir", label: "代码目录" },
  { value: "git_repo", label: "Git 仓库" },
  { value: "image", label: "图片" },
];

export default function SourcesPage() {
  const { currentProjectId, writableProjects, currentProject } = useAuth();
  const [items, setItems] = useState<KnowledgeSource[]>([]);
  const [loading, setLoading] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [imageUploadOpen, setImageUploadOpen] = useState(false);
  const [uploadSubmitting, setUploadSubmitting] = useState(false);
  const [imageUploadSubmitting, setImageUploadSubmitting] = useState(false);
  const [form] = Form.useForm();
  const [uploadForm] = Form.useForm();
  const [imageUploadForm] = Form.useForm();

  const projectOptions = useMemo(
    () =>
      writableProjects.map((project) => ({
        value: project.id,
        label: `${project.name} (${PROJECT_ROLE_LABELS[project.role ?? ""] ?? project.role})`,
      })),
    [writableProjects],
  );

  const defaultProjectId = currentProjectId ?? writableProjects[0]?.id;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchSources(currentProjectId ?? undefined);
      setItems(data.items);
    } catch (err) {
      message.error(err instanceof Error ? err.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, [currentProjectId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (defaultProjectId != null) {
      form.setFieldValue("project_id", defaultProjectId);
      uploadForm.setFieldValue("project_id", defaultProjectId);
      imageUploadForm.setFieldValue("project_id", defaultProjectId);
    }
  }, [defaultProjectId, form, uploadForm, imageUploadForm]);

  const handleCreate = async () => {
    const values = await form.validateFields();
    await createSource({
      title: values.title,
      source_type: values.source_type,
      project_id: values.project_id,
      description: values.description,
      config: {
        url: values.url,
        local_path: values.local_path,
        git_url: values.git_url,
      },
    });
    message.success("知识源已创建");
    setModalOpen(false);
    form.resetFields();
    void load();
  };

  const handleUpload = async () => {
    const values = await uploadForm.validateFields();
    const fileList = (values.fileList ?? []) as UploadFile[];
    if (fileList.length === 0) {
      message.error("请至少选择一个文件");
      return;
    }

    setUploadSubmitting(true);
    try {
      const { succeeded, failed } = await uploadFilesSequentially(
        fileList,
        (file, defaultTitle) => {
          const formData = new FormData();
          formData.append("title", fileList.length === 1 ? values.title || defaultTitle : defaultTitle);
          if (values.description) formData.append("description", values.description);
          if (values.project_id != null) formData.append("project_id", String(values.project_id));
          formData.append("file", file);
          return formData;
        },
        uploadSource,
      );

      if (succeeded > 0) {
        message.success(
          succeeded === 1 ? "文件已上传并登记" : `已成功上传 ${succeeded} 个文件`,
        );
      }
      if (failed.length > 0) {
        message.error(`有 ${failed.length} 个文件上传失败：${failed.join("；")}`);
      }
      if (succeeded > 0) {
        setUploadOpen(false);
        uploadForm.resetFields();
        void load();
      }
    } finally {
      setUploadSubmitting(false);
    }
  };

  const handleImageUpload = async () => {
    const values = await imageUploadForm.validateFields();
    const fileList = (values.fileList ?? []) as UploadFile[];
    if (fileList.length === 0) {
      message.error("请至少选择一张图片");
      return;
    }

    setImageUploadSubmitting(true);
    try {
      const { succeeded, failed } = await uploadFilesSequentially(
        fileList,
        (file, defaultTitle) => {
          const formData = new FormData();
          formData.append("title", fileList.length === 1 ? values.title || defaultTitle : defaultTitle);
          if (values.description) formData.append("description", values.description);
          if (values.project_id != null) formData.append("project_id", String(values.project_id));
          formData.append("file", file);
          return formData;
        },
        uploadImageSource,
      );

      if (succeeded > 0) {
        message.success(
          succeeded === 1
            ? "图片已上传并登记，请点击「导入」开始 OCR 与视觉描述"
            : `已成功上传 ${succeeded} 张图片，请在列表中分别点击「导入」`,
        );
      }
      if (failed.length > 0) {
        message.error(`有 ${failed.length} 张图片上传失败：${failed.join("；")}`);
      }
      if (succeeded > 0) {
        setImageUploadOpen(false);
        imageUploadForm.resetFields();
        void load();
      }
    } finally {
      setImageUploadSubmitting(false);
    }
  };

  const columns: ColumnsType<KnowledgeSource> = [
    { title: "ID", dataIndex: "id", width: 70 },
    { title: "标题", dataIndex: "title", ellipsis: true },
    {
      title: "类型",
      dataIndex: "source_type",
      width: 110,
      render: (v: string) => <Tag color="cyan">{v}</Tag>,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (v: string) => <Tag color={v === "active" ? "success" : "default"}>{v}</Tag>,
    },
    {
      title: "配置摘要",
      key: "config",
      ellipsis: true,
      render: (_, row) => {
        const c = row.config;
        return c.url || c.local_path || c.git_url || c.original_filename || "-";
      },
    },
    {
      title: "预览",
      key: "preview",
      width: 90,
      render: (_, row) => {
        if (row.source_type !== "image") return "-";
        const filePath = typeof row.config.file_path === "string" ? row.config.file_path : null;
        return filePath ? <AuthenticatedMediaLink path={filePath}>查看</AuthenticatedMediaLink> : "-";
      },
    },
    {
      title: "大小",
      dataIndex: "size_bytes",
      width: 100,
      render: (v: number | null) => formatFileSize(v),
    },
    {
      title: "登记时间",
      dataIndex: "created_at",
      width: 180,
      render: (v: string) => formatDateTime(v),
    },
    {
      title: "最近导入",
      dataIndex: "last_imported_at",
      width: 180,
      render: (v: string | null) => formatDateTime(v),
    },
    {
      title: "操作",
      key: "actions",
      width: 200,
      render: (_, row) => (
        <Space>
          <Button
            size="small"
            onClick={async () => {
              await createTask(row.id);
              message.success("导入任务已创建");
            }}
          >
            导入
          </Button>
          <Popconfirm title="确认删除？" onConfirm={() => void deleteSource(row.id).then(load)}>
            <Button size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Space style={{ width: "100%", justifyContent: "space-between" }}>
        <div>
          <Title level={3} style={{ margin: 0, color: "#e2e8f0" }}>
            知识源
          </Title>
          {currentProject && (
            <Typography.Text type="secondary">
              当前项目：{currentProject.name}
            </Typography.Text>
          )}
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>
            刷新
          </Button>
          <Button icon={<UploadOutlined />} onClick={() => setUploadOpen(true)}>
            上传文件
          </Button>
          <Button icon={<PictureOutlined />} onClick={() => setImageUploadOpen(true)}>
            上传图片
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
            登记来源
          </Button>
        </Space>
      </Space>

      <Card bordered={false} style={{ background: "rgba(15,23,42,0.6)", border: "1px solid rgba(34,211,238,0.12)" }}>
        <Table rowKey="id" loading={loading} columns={columns} dataSource={items} pagination={{ pageSize: 10 }} />
      </Card>

      <Modal title="登记知识源" open={modalOpen} onOk={() => void handleCreate()} onCancel={() => setModalOpen(false)}>
        <Form form={form} layout="vertical">
          <Form.Item name="title" label="标题" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="source_type" label="类型" rules={[{ required: true }]}>
            <Select options={SOURCE_TYPES} />
          </Form.Item>
          <Form.Item name="project_id" label="所属项目" rules={[{ required: true }]}>
            <Select options={projectOptions} disabled={projectOptions.length === 0} />
          </Form.Item>
          <Form.Item name="description" label="描述">
            <Input.TextArea rows={2} />
          </Form.Item>
          <Form.Item name="url" label="URL">
            <Input placeholder="https://..." />
          </Form.Item>
          <Form.Item name="local_path" label="本地路径">
            <Input placeholder="E:\projects\my-app" />
          </Form.Item>
          <Form.Item name="git_url" label="Git 地址">
            <Input placeholder="https://github.com/..." />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="上传文件"
        open={uploadOpen}
        confirmLoading={uploadSubmitting}
        onOk={() => void handleUpload()}
        onCancel={() => setUploadOpen(false)}
      >
        <Form form={uploadForm} layout="vertical">
          <Form.Item noStyle shouldUpdate={(prev, cur) => prev.fileList?.length !== cur.fileList?.length}>
            {({ getFieldValue }) => {
              const count = (getFieldValue("fileList") as UploadFile[] | undefined)?.length ?? 0;
              return (
                <Form.Item
                  name="title"
                  label="标题"
                  rules={[{ required: count <= 1, message: "请填写标题" }]}
                  extra={count > 1 ? "已选多个文件时，将分别使用各文件名作为标题" : undefined}
                >
                  <Input disabled={count > 1} placeholder={count > 1 ? "多文件上传时自动使用文件名" : undefined} />
                </Form.Item>
              );
            }}
          </Form.Item>
          <Form.Item name="description" label="描述" extra="批量上传时，描述将应用于全部文件">
            <Input.TextArea rows={2} />
          </Form.Item>
          <Form.Item name="project_id" label="所属项目" rules={[{ required: true }]}>
            <Select options={projectOptions} disabled={projectOptions.length === 0} />
          </Form.Item>
          <Form.Item
            name="fileList"
            label="文件"
            rules={[{ required: true, type: "array", min: 1, message: "请至少选择一个文件" }]}
            valuePropName="fileList"
            getValueFromEvent={(e) => e?.fileList}
            extra="支持批量选择。格式：Markdown、TXT、HTML、JSON、YAML、CSV、PDF、Word、PPT、Excel"
          >
            <Upload
              beforeUpload={() => false}
              multiple
              accept=".md,.txt,.html,.htm,.json,.yaml,.yml,.csv,.pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx"
            >
              <Button icon={<UploadOutlined />}>选择文件（可多选）</Button>
            </Upload>
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="上传图片"
        open={imageUploadOpen}
        confirmLoading={imageUploadSubmitting}
        onOk={() => void handleImageUpload()}
        onCancel={() => setImageUploadOpen(false)}
      >
        <Form form={imageUploadForm} layout="vertical">
          <Form.Item noStyle shouldUpdate={(prev, cur) => prev.fileList?.length !== cur.fileList?.length}>
            {({ getFieldValue }) => {
              const count = (getFieldValue("fileList") as UploadFile[] | undefined)?.length ?? 0;
              return (
                <Form.Item
                  name="title"
                  label="标题"
                  rules={[{ required: count <= 1, message: "请填写标题" }]}
                  extra={count > 1 ? "已选多张图片时，将分别使用各文件名作为标题" : undefined}
                >
                  <Input disabled={count > 1} placeholder={count > 1 ? "多图上传时自动使用文件名" : undefined} />
                </Form.Item>
              );
            }}
          </Form.Item>
          <Form.Item name="description" label="描述" extra="批量上传时，描述将应用于全部图片">
            <Input.TextArea rows={2} />
          </Form.Item>
          <Form.Item name="project_id" label="所属项目" rules={[{ required: true }]}>
            <Select options={projectOptions} disabled={projectOptions.length === 0} />
          </Form.Item>
          <Form.Item
            name="fileList"
            label="图片"
            rules={[{ required: true, type: "array", min: 1, message: "请至少选择一张图片" }]}
            valuePropName="fileList"
            getValueFromEvent={(e) => e?.fileList}
            extra="支持批量选择。格式：PNG / JPG / WebP / GIF / BMP / TIFF。导入时将执行 OCR 与视觉描述。"
          >
            <Upload
              beforeUpload={() => false}
              multiple
              accept=".png,.jpg,.jpeg,.webp,.gif,.bmp,.tif,.tiff"
            >
              <Button icon={<PictureOutlined />}>选择图片（可多选）</Button>
            </Upload>
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
