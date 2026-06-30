export interface AuthTokens {
  access_token: string;
  refresh_token: string;
}

const TOKENS_KEY = "kb_auth_tokens";
const PROJECT_KEY = "kb_current_project_id";
const WORKSPACE_KEY = "kb_current_workspace_id";

export function getStoredTokens(): AuthTokens | null {
  const raw = localStorage.getItem(TOKENS_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthTokens;
  } catch {
    return null;
  }
}

export function setStoredTokens(tokens: AuthTokens | null): void {
  if (!tokens) {
    localStorage.removeItem(TOKENS_KEY);
    return;
  }
  localStorage.setItem(TOKENS_KEY, JSON.stringify(tokens));
}

export function getStoredProjectId(): number | null {
  const raw = localStorage.getItem(PROJECT_KEY);
  if (!raw) return null;
  const parsed = Number(raw);
  return Number.isFinite(parsed) ? parsed : null;
}

export function setStoredProjectId(projectId: number | null): void {
  if (projectId == null) {
    localStorage.removeItem(PROJECT_KEY);
    return;
  }
  localStorage.setItem(PROJECT_KEY, String(projectId));
}

export function getStoredWorkspaceId(): number | null {
  const raw = localStorage.getItem(WORKSPACE_KEY);
  if (!raw) return null;
  const parsed = Number(raw);
  return Number.isFinite(parsed) ? parsed : null;
}

export function setStoredWorkspaceId(workspaceId: number | null): void {
  if (workspaceId == null) {
    localStorage.removeItem(WORKSPACE_KEY);
    return;
  }
  localStorage.setItem(WORKSPACE_KEY, String(workspaceId));
}
