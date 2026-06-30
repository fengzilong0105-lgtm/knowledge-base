import {
  ApiOutlined,
  AuditOutlined,
  DatabaseOutlined,
  FileSearchOutlined,
  FileTextOutlined,
  HomeOutlined,
  LogoutOutlined,
  PlusOutlined,
  SearchOutlined,
  SettingOutlined,
  TeamOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { Avatar, Button, Dropdown, Layout, Menu, Select, Space, Tag, Typography } from "antd";
import { useMemo, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import CreateProjectModal from "../components/CreateProjectModal";
import { useAuth } from "../auth/AuthContext";
import { PROJECT_ROLE_LABELS, WORKSPACE_ROLE_LABELS } from "../auth/roles";

const { Header, Sider, Content } = Layout;
const { Title, Text } = Typography;

export default function AppLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const {
    user,
    currentProjectId,
    currentProject,
    setCurrentProjectId,
    isWorkspaceAdmin,
    canManageMembers,
    switchingWorkspace,
    switchWorkspace,
    logout,
    refreshUser,
  } = useAuth();
  const [createProjectOpen, setCreateProjectOpen] = useState(false);

  const menuItems = useMemo(() => {
    const items = [
      { key: "/", icon: <HomeOutlined />, label: <Link to="/">概览</Link> },
      { key: "/sources", icon: <DatabaseOutlined />, label: <Link to="/sources">知识源</Link> },
      { key: "/tasks", icon: <FileSearchOutlined />, label: <Link to="/tasks">导入任务</Link> },
      { key: "/search", icon: <SearchOutlined />, label: <Link to="/search">知识检索</Link> },
      { key: "/reports", icon: <FileTextOutlined />, label: <Link to="/reports">建议报告</Link> },
    ];
    if (isWorkspaceAdmin) {
      items.push({
        key: "/audit-logs",
        icon: <AuditOutlined />,
        label: <Link to="/audit-logs">审计日志</Link>,
      });
      items.push({
        key: "/settings",
        icon: <SettingOutlined />,
        label: <Link to="/settings">系统设置</Link>,
      });
    }
    return items;
  }, [isWorkspaceAdmin]);

  const selected =
    menuItems.find((item) =>
      item.key === "/"
        ? location.pathname === "/"
        : location.pathname === item.key || location.pathname.startsWith(`${item.key}/`),
    )?.key ?? "/";

  const projectOptions = (user?.projects ?? []).map((project) => ({
    value: project.id,
    label: `${project.name} (${PROJECT_ROLE_LABELS[project.role ?? ""] ?? project.role ?? "-"})`,
  }));

  const workspaceOptions = (user?.workspaces ?? []).map((workspace) => ({
    value: workspace.id,
    label: `${workspace.name} (${WORKSPACE_ROLE_LABELS[workspace.role] ?? workspace.role})`,
  }));

  const showWorkspaceSwitcher =
    user?.auth_enabled && !user.auth_bypass && (user.workspaces?.length ?? 0) > 1;

  return (
    <Layout style={{ minHeight: "100vh", background: "#0a0e1a" }}>
      <Sider
        width={220}
        style={{
          background: "rgba(15, 23, 42, 0.95)",
          borderRight: "1px solid rgba(34, 211, 238, 0.12)",
        }}
      >
        <div style={{ padding: "20px 16px", display: "flex", alignItems: "center", gap: 10 }}>
          <ApiOutlined style={{ fontSize: 22, color: "#22d3ee" }} />
          <Title level={5} style={{ margin: 0, color: "#e2e8f0" }}>
            本地知识库
          </Title>
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[selected]}
          items={menuItems}
          style={{ background: "transparent", borderInlineEnd: "none" }}
        />
      </Sider>
      <Layout>
        <Header
          style={{
            background: "rgba(15, 23, 42, 0.75)",
            borderBottom: "1px solid rgba(34, 211, 238, 0.1)",
            padding: "0 24px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <Space size="middle">
            {showWorkspaceSwitcher && (
              <>
                <Text style={{ color: "#94a3b8" }}>工作空间</Text>
                <Select
                  style={{ minWidth: 200 }}
                  placeholder="选择工作空间"
                  value={user?.workspace_id ?? undefined}
                  options={workspaceOptions}
                  loading={switchingWorkspace}
                  onChange={(value) => void switchWorkspace(value)}
                />
              </>
            )}
            <Text style={{ color: "#94a3b8" }}>当前项目</Text>
            <Select
              style={{ minWidth: 220 }}
              placeholder="选择项目"
              value={currentProjectId ?? undefined}
              options={projectOptions}
              onChange={(value) => setCurrentProjectId(value)}
            />
            {isWorkspaceAdmin && (
              <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateProjectOpen(true)}>
                新建项目
              </Button>
            )}
            {canManageMembers && currentProjectId != null && (
              <Button
                type="link"
                icon={<TeamOutlined />}
                onClick={() => navigate(`/projects/${currentProjectId}/members`)}
              >
                成员
              </Button>
            )}
            {user?.auth_bypass && <Tag color="gold">开发模式</Tag>}
          </Space>

          <Dropdown
            menu={{
              items: [
                {
                  key: "profile",
                  icon: <UserOutlined />,
                  label: (
                    <div>
                      <div>{user?.display_name}</div>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {user?.email}
                      </Text>
                    </div>
                  ),
                  disabled: true,
                },
                { type: "divider" },
                {
                  key: "logout",
                  icon: <LogoutOutlined />,
                  label: user?.auth_enabled && !user.auth_bypass ? "退出登录" : "退出（开发模式）",
                  onClick: () => void logout(),
                },
              ],
            }}
            trigger={["click"]}
          >
            <Space style={{ cursor: "pointer" }}>
              <Avatar size="small" icon={<UserOutlined />} />
              <Text style={{ color: "#e2e8f0" }}>{user?.display_name ?? "用户"}</Text>
              {currentProject && (
                <Tag color="cyan">{PROJECT_ROLE_LABELS[currentProject.role ?? ""] ?? currentProject.role}</Tag>
              )}
            </Space>
          </Dropdown>
        </Header>
        <Content style={{ padding: 24 }}>
          <Outlet />
        </Content>
      </Layout>
      <CreateProjectModal
        open={createProjectOpen}
        onClose={() => setCreateProjectOpen(false)}
        onCreated={async (projectId) => {
          setCurrentProjectId(projectId);
          await refreshUser();
        }}
      />
    </Layout>
  );
}
