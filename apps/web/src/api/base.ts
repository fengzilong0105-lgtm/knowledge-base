/**
 * API 根路径。开发环境默认走 Vite HTTPS 同源代理 `/api`，避免登录密码经 HTTP 明文传输。
 * 生产或直连 API 时在 `.env` 设置 `VITE_API_BASE_URL=https://your-api-host`。
 */
export function resolveApiBase(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim();
  if (configured) {
    return configured.replace(/\/$/, "");
  }
  if (import.meta.env.DEV) {
    return "/api";
  }
  return window.location.origin;
}
