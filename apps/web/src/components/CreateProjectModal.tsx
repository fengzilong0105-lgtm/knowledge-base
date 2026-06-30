import { Form, Input, Modal, message } from "antd";
import { useEffect, useState } from "react";
import { createProject } from "../api/client";

interface CreateProjectModalProps {
  open: boolean;
  onClose: () => void;
  onCreated: (projectId: number) => void | Promise<void>;
}

export default function CreateProjectModal({ open, onClose, onCreated }: CreateProjectModalProps) {
  const [form] = Form.useForm<{ name: string; slug?: string; description?: string }>();
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (open) {
      form.resetFields();
    }
  }, [open, form]);

  const handleSubmit = async () => {
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      const slug = values.slug?.trim();
      const description = values.description?.trim();
      const project = await createProject({
        name: values.name.trim(),
        ...(slug ? { slug } : {}),
        ...(description ? { description } : {}),
      });
      message.success(`项目「${project.name}」已创建`);
      await onCreated(project.id);
      onClose();
    } catch (err) {
      message.error(err instanceof Error ? err.message : "创建失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      title="新建项目"
      open={open}
      onCancel={onClose}
      onOk={() => void handleSubmit()}
      confirmLoading={submitting}
      okText="创建"
      cancelText="取消"
      destroyOnClose
    >
      <Form form={form} layout="vertical" style={{ marginTop: 8 }}>
        <Form.Item
          name="name"
          label="项目名称"
          rules={[
            { required: true, message: "请输入项目名称" },
            { max: 128, message: "名称最多 128 个字符" },
          ]}
        >
          <Input placeholder="例如：产品文档库" maxLength={128} />
        </Form.Item>
        <Form.Item
          name="slug"
          label="URL 标识（可选）"
          extra="留空则根据名称自动生成；仅支持字母、数字、连字符"
          rules={[{ max: 64, message: "标识最多 64 个字符" }]}
        >
          <Input placeholder="例如：product-docs" maxLength={64} />
        </Form.Item>
        <Form.Item name="description" label="描述（可选）">
          <Input.TextArea placeholder="项目用途说明" rows={3} maxLength={500} showCount />
        </Form.Item>
      </Form>
    </Modal>
  );
}
