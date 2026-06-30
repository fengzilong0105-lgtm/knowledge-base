import { DeleteOutlined, PlusOutlined, ReloadOutlined, TeamOutlined } from "@ant-design/icons";
import {
  Button,
  Card,
  Form,
  Input,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import {
  addProjectMember,
  ApiError,
  fetchProject,
  fetchProjectMembers,
  removeProjectMember,
  type Project,
  type ProjectMember,
} from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { MEMBER_ROLE_OPTIONS, PROJECT_ROLE_LABELS, canManageProjectMembers } from "../auth/roles";

const { Title, Text } = Typography;

export default function ProjectMembersPage() {
  const { id } = useParams<{ id: string }>();
  const projectId = Number(id);
  const { user, setCurrentProjectId } = useAuth();
  const [project, setProject] = useState<Project | null>(null);
  const [members, setMembers] = useState<ProjectMember[]>([]);
  const [loading, setLoading] = useState(false);
  const [form] = Form.useForm();

  const projectRole = user?.projects.find((p) => p.id === projectId)?.role ?? project?.role;
  const allowed = canManageProjectMembers(projectRole);

  const load = useCallback(async () => {
    if (!Number.isFinite(projectId)) return;
    setLoading(true);
    try {
      const [projectData, memberData] = await Promise.all([
        fetchProject(projectId),
        fetchProjectMembers(projectId),
      ]);
      setProject(projectData);
      setMembers(memberData.items);
      setCurrentProjectId(projectId);
    } catch (err) {
      message.error(err instanceof Error ? err.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, [projectId, setCurrentProjectId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!Number.isFinite(projectId)) {
    return <Navigate to="/sources" replace />;
  }

  if (!allowed && project && user) {
    return (
      <Card>
        <Text type="danger">需要项目 Owner / Admin 权限才能管理成员。</Text>
        <div style={{ marginTop: 12 }}>
          <Link to="/sources">返回知识源</Link>
        </div>
      </Card>
    );
  }

  const columns: ColumnsType<ProjectMember> = [
    { title: "用户", dataIndex: "display_name" },
    { title: "邮箱", dataIndex: "email" },
    {
      title: "角色",
      dataIndex: "role",
      render: (role: string) => <Tag>{PROJECT_ROLE_LABELS[role] ?? role}</Tag>,
    },
    {
      title: "操作",
      key: "actions",
      render: (_, row) => (
        <Popconfirm
          title="确认移除该成员？"
          onConfirm={async () => {
            try {
              await removeProjectMember(projectId, row.user_id);
              message.success("成员已移除");
              void load();
            } catch (err) {
              message.error(err instanceof ApiError ? err.message : "移除失败");
            }
          }}
        >
          <Button size="small" danger icon={<DeleteOutlined />} disabled={row.role === "project_owner"} />
        </Popconfirm>
      ),
    },
  ];

  const handleAdd = async () => {
    const values = await form.validateFields();
    try {
      await addProjectMember(projectId, values);
      message.success("成员已添加");
      form.resetFields();
      void load();
    } catch (err) {
      message.error(err instanceof ApiError ? err.message : "添加失败");
    }
  };

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Space style={{ width: "100%", justifyContent: "space-between" }}>
        <div>
          <Title level={3} style={{ margin: 0, color: "#e2e8f0" }}>
            <TeamOutlined /> {project?.name ?? "项目"} · 成员管理
          </Title>
          <Text type="secondary">Project ID: {projectId}</Text>
        </div>
        <Button icon={<ReloadOutlined />} onClick={() => void load()}>
          刷新
        </Button>
      </Space>

      {allowed && (
        <Card title="添加成员" style={{ background: "rgba(15,23,42,0.6)", border: "1px solid rgba(34,211,238,0.12)" }}>
          <Form form={form} layout="inline" onFinish={() => void handleAdd()}>
            <Form.Item name="email" rules={[{ required: true, type: "email" }]}>
              <Input placeholder="成员邮箱" style={{ width: 240 }} />
            </Form.Item>
            <Form.Item name="role" initialValue="viewer" rules={[{ required: true }]}>
              <Select options={MEMBER_ROLE_OPTIONS} style={{ width: 160 }} />
            </Form.Item>
            <Form.Item>
              <Button type="primary" htmlType="submit" icon={<PlusOutlined />}>
                添加
              </Button>
            </Form.Item>
          </Form>
        </Card>
      )}

      <Card style={{ background: "rgba(15,23,42,0.6)", border: "1px solid rgba(34,211,238,0.12)" }}>
        <Table rowKey="user_id" loading={loading} columns={columns} dataSource={members} pagination={false} />
      </Card>
    </Space>
  );
}
