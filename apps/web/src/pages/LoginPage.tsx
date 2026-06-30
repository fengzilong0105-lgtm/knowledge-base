import { DatabaseOutlined, LockOutlined, MailOutlined, UserOutlined } from "@ant-design/icons";
import { Button, Card, Form, Input, Space, Tabs, Typography, message } from "antd";
import { useState } from "react";
import { Navigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { getStoredTokens } from "../auth/storage";
import { useAuth } from "../auth/AuthContext";
import "./LoginPage.css";

const { Title, Text } = Typography;

export default function LoginPage() {
  const { user, loading, login, register } = useAuth();
  const [submitting, setSubmitting] = useState(false);
  const [loginForm] = Form.useForm();
  const [registerForm] = Form.useForm();

  if (!loading && user) {
    const sessionOk = !user.auth_enabled || user.auth_bypass || Boolean(getStoredTokens()?.access_token);
    if (sessionOk) {
      return <Navigate to="/" replace />;
    }
  }

  const handleLogin = async () => {
    const values = await loginForm.validateFields();
    setSubmitting(true);
    try {
      await login(values.email, values.password);
      message.success("登录成功");
    } catch (err) {
      message.error(err instanceof ApiError ? err.message : "登录失败");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRegister = async () => {
    const values = await registerForm.validateFields();
    setSubmitting(true);
    try {
      await register(values.email, values.password, values.display_name);
      message.success("注册成功");
    } catch (err) {
      message.error(err instanceof ApiError ? err.message : "注册失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-page__bg" aria-hidden>
        <div className="login-page__grid" />
        <div className="login-page__scanline" />
        <div className="login-page__glow login-page__glow--1" />
        <div className="login-page__glow login-page__glow--2" />
        <div className="login-page__glow login-page__glow--3" />
      </div>

      <Card className="login-page__card">
        <Space direction="vertical" size="large" style={{ width: "100%" }}>
          <div className="login-page__brand">
            <div className="login-page__logo">
              <DatabaseOutlined />
            </div>
            <div>
              <Title level={3} style={{ margin: 0, color: "#e2e8f0" }}>
                本地知识库
              </Title>
              <Text className="login-page__subtitle">登录以访问 Workspace 与 Project</Text>
            </div>
          </div>

          <Tabs
            items={[
              {
                key: "login",
                label: "登录",
                children: (
                  <Form form={loginForm} layout="vertical" onFinish={() => void handleLogin()}>
                    <Form.Item
                      name="email"
                      label="邮箱"
                      rules={[{ required: true, type: "email", message: "请输入有效邮箱" }]}
                    >
                      <Input prefix={<MailOutlined />} placeholder="user@example.com" />
                    </Form.Item>
                    <Form.Item name="password" label="密码" rules={[{ required: true, min: 8 }]}>
                      <Input.Password prefix={<LockOutlined />} placeholder="至少 8 位" />
                    </Form.Item>
                    <Button type="primary" htmlType="submit" block loading={submitting}>
                      登录
                    </Button>
                  </Form>
                ),
              },
              {
                key: "register",
                label: "注册",
                children: (
                  <Form form={registerForm} layout="vertical" onFinish={() => void handleRegister()}>
                    <Form.Item name="display_name" label="显示名称" rules={[{ required: true }]}>
                      <Input prefix={<UserOutlined />} />
                    </Form.Item>
                    <Form.Item
                      name="email"
                      label="邮箱"
                      rules={[{ required: true, type: "email" }]}
                    >
                      <Input prefix={<MailOutlined />} />
                    </Form.Item>
                    <Form.Item name="password" label="密码" rules={[{ required: true, min: 8 }]}>
                      <Input.Password prefix={<LockOutlined />} />
                    </Form.Item>
                    <Button type="primary" htmlType="submit" block loading={submitting}>
                      注册
                    </Button>
                  </Form>
                ),
              },
            ]}
          />
        </Space>
      </Card>
    </div>
  );
}
